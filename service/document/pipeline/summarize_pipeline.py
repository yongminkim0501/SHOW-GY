"""멀티 파일 + 사용자 질의 → 요약 Document 생성까지의 오케스트레이션.

엔드포인트는 이 파이프라인만 호출하면 됨. 내부 단계:
  1. 업로드된 파일들을 디스크에 임시 저장
  2. 각 파일에서 텍스트 inline 추출 (PDF=PyMuPDF, TXT/MD=직독)
  2.5 Groq(70b) 병렬 map — 문서별로 요약하거나, 사용자가 양식으로 쓸 의도면 원본 유지
  3. summarize_service 로 Claude 호출 → 구조화 JSON (입력 토큰 대폭 감소)
  4. summary_delta_converter 로 Quill Delta 변환
  5. 새 Document row 생성 + 디스크에 delta JSON sidecar 저장
"""
from __future__ import annotations

import json
import logging
import os
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from core.document_path import get_user_draft_upload_path
from models import Document, DocumentRelation
from service.document.client.gemini_summarizer import map_summarize
from service.document.client.claude_summarizer import SummarizeService
from service.document.converter.summary_delta_converter import summary_json_to_delta

logger = logging.getLogger(__name__)

# 파일당 최대 용량 (요약 입력) — /upload 와 동일
_MAX_FILE_SIZE = 50 * 1024 * 1024
_ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
_PER_DOC_TEXT_LIMIT = 200_000  # 추출 텍스트 1개당 최대 글자수 (안전망)


def _extract_text_from_pdf(file_path: str) -> str:
    """PyMuPDF 로 빠르게 본문 텍스트만 추출 (디자인/레이아웃 무관)."""
    try:
        import fitz  # PyMuPDF
    except ImportError:
        logger.error("[summarize] PyMuPDF (fitz) 미설치 — 텍스트 추출 불가")
        return ""

    try:
        doc = fitz.open(file_path)
    except Exception as e:
        logger.warning(f"[summarize] PDF 열기 실패 path={file_path}: {e}")
        return ""

    pages: list[str] = []
    try:
        for page in doc:
            text = page.get_text("text") or ""
            text = text.strip()
            if text:
                pages.append(text)
    finally:
        doc.close()
    return "\n\n".join(pages)


def _extract_text_from_plain(file_path: str) -> str:
    """txt/md 파일은 그냥 읽기."""
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except Exception as e:
        logger.warning(f"[summarize] 텍스트 파일 읽기 실패 path={file_path}: {e}")
        return ""


def _extract_text(file_path: str, ext: str) -> str:
    ext = ext.lower()
    if ext == ".pdf":
        return _extract_text_from_pdf(file_path)
    if ext in (".txt", ".md"):
        return _extract_text_from_plain(file_path)
    # docx 등은 일단 빈 문자열 (향후 확장 여지)
    return ""


async def save_uploaded_files(
    files: list,  # list[UploadFile]
    team_id: str,
    user_id: str,
) -> list[dict]:
    """업로드된 파일들을 디스크에 저장하고 메타 정보 반환.
    반환: [{filename, ext, save_path}, ...]
    예외 시 부분 저장된 파일은 정리.
    """
    saved: list[dict] = []
    try:
        for upload in files:
            filename = upload.filename or "file"
            safe_filename = Path(filename).name
            ext = Path(safe_filename).suffix.lower()
            if ext not in _ALLOWED_EXTENSIONS:
                raise ValueError(
                    f"허용되지 않은 파일 형식: {safe_filename} (허용: {', '.join(sorted(_ALLOWED_EXTENSIONS))})"
                )

            save_path, _ = get_user_draft_upload_path(
                team_id=team_id, user_id=user_id, original_filename=safe_filename
            )
            partial = save_path.with_suffix(save_path.suffix + ".partial")
            save_path.parent.mkdir(parents=True, exist_ok=True)

            total = 0
            with open(partial, "wb") as f:
                while chunk := await upload.read(1024 * 1024):
                    total += len(chunk)
                    if total > _MAX_FILE_SIZE:
                        raise ValueError(
                            f"파일 크기 초과 ({_MAX_FILE_SIZE // (1024 * 1024)}MB): {safe_filename}"
                        )
                    f.write(chunk)
                f.flush()
                os.fsync(f.fileno())
            os.replace(str(partial), str(save_path))

            saved.append({"filename": safe_filename, "ext": ext, "save_path": str(save_path)})
    except Exception:
        # 부분 저장된 파일 정리
        for s in saved:
            try:
                Path(s["save_path"]).unlink(missing_ok=True)
            except Exception:
                pass
        raise

    return saved


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit]


def build_documents_payload(saved_files: list[dict]) -> list[dict]:
    """저장된 파일들에서 텍스트 추출 → summarize_service 입력 형태로 변환."""
    payload: list[dict] = []
    for s in saved_files:
        text = _extract_text(s["save_path"], s["ext"])
        text = _truncate(text.strip(), _PER_DOC_TEXT_LIMIT)
        payload.append({"filename": s["filename"], "text": text})
    return payload


def _save_delta_sidecar(team_id: str, user_id: str, delta: dict) -> tuple[Path, str]:
    """요약 결과 Delta 를 .json 파일로 디스크에 저장하고 Document.file_path 로 사용할 경로 반환."""
    sidecar_name = f"summary_{uuid.uuid4().hex}.json"
    save_path, path_for_db = get_user_draft_upload_path(
        team_id=team_id, user_id=user_id, original_filename=sidecar_name
    )
    save_path.parent.mkdir(parents=True, exist_ok=True)
    with open(save_path, "w", encoding="utf-8") as f:
        json.dump(delta, f, ensure_ascii=False, indent=2)
    return save_path, path_for_db


async def run_summarize_pipeline(
    db: AsyncSession,
    files: list,  # list[UploadFile]
    query: str,
    team_id: str,
    user_id: str,
    approver_id: str | None,
    summarize_service: SummarizeService | None = None,
    doc_types: list[str] | None = None,
) -> dict[str, Any]:
    """전체 파이프라인 실행. 성공 시 {document_id, title, delta_document} 반환.

    doc_types: 사용자가 프론트에서 각 파일에 지정한 유형 리스트
               (template/paper/meeting/official_report/general).
               files와 같은 길이/순서. None이면 전부 general 취급.
    """
    if not files:
        raise ValueError("업로드된 파일이 없습니다.")

    summarize_service = summarize_service or SummarizeService()

    # 1. 파일 디스크 저장
    saved = await save_uploaded_files(files, team_id=team_id, user_id=user_id)
    sidecar_path: Path | None = None

    try:
        # 2. 텍스트 추출 + payload 조립
        payload = build_documents_payload(saved)
        if not any((p.get("text") or "").strip() for p in payload):
            raise ValueError("업로드된 파일에서 본문 텍스트를 추출하지 못했습니다.")

        # 2.5 Gemini 병렬 map — 각 doc_type에 맞는 추출 프롬프트로 sections 구조 생성
        #     실패한 문서는 general/원본 단일 섹션으로 자동 fallback
        payload = await map_summarize(payload, query, doc_types=doc_types)

        # 3. Claude 호출 (동기 호출 — anthropic SDK 가 sync) → 별도 thread 로 미루지 않고 직접 호출
        summary_json = summarize_service.summarize(documents=payload, query=query)

        # 4. JSON → Delta 변환
        delta = summary_json_to_delta(summary_json)
        title = str(summary_json.get("title") or "요약 문서").strip() or "요약 문서"
        if len(title) > 200:
            title = title[:200]

        # 5. Delta sidecar 저장 + Document row 생성
        sidecar_save_path, sidecar_db_path = _save_delta_sidecar(team_id, user_id, delta)
        sidecar_path = sidecar_save_path

        new_doc = Document(
            title=title,
            file_path=sidecar_db_path,
            extension="json",
            status="completed",
            extracted_data={"delta_document": delta},
        )
        db.add(new_doc)
        await db.flush()

        relation = DocumentRelation(
            document_id=new_doc.id,
            team_id=team_id,
            creator_id=user_id,
            approver_id=approver_id,
        )
        db.add(relation)
        await db.commit()
        await db.refresh(new_doc)

        return {
            "document_id": new_doc.id,
            "title": new_doc.title,
            "delta_document": delta,
        }

    except Exception:
        # 실패 시 sidecar 파일 정리 (원본 업로드 파일은 사용자 자료라 유지)
        await db.rollback()
        if sidecar_path is not None:
            try:
                sidecar_path.unlink(missing_ok=True)
            except Exception:
                pass
        raise
