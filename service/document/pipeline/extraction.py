"""단일 문서 업로드 후 백그라운드 추출 파이프라인 진입점.

흐름:
  1. Document row 조회
  2. PDF 동기 처리 (pdf_text_extractor.process_pdf_sync) — asyncio.to_thread 로 별도 스레드
  3. RDB 갱신 (extracted_data, status=completed | ocr_process)
  4. Vector DB 저장 (실패 시 status=vector_failed)
  5. DocumentProfile 생성 (AI 서버 호출, 실패 시 status=profile_failed)

상태 라이프사이클: pending → completed | ocr_process | vector_failed | profile_failed | failed

리팩토링 이전(2026-05-28): 이 파일 안에 PDF 추출 helper 18개 + visual HTML 렌더러까지
878줄로 섞여 있었음. 책임 분리:
  - PDF 텍스트/표/수식 추출 → pdf_text_extractor.py
  - PDF visual HTML 렌더러 (DISABLED) → pdf_visual_renderer.py
"""
import asyncio
import logging

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from core.config import settings
from core.exceptions import InternalServerError
from models import Document, DocumentProfile

from ..client.embedding_provider import EmbeddingProvider, TextProcessor
from ..repo.vector_repo import VectorRepository
from .pdf_text_extractor import process_pdf_sync

logger = logging.getLogger(__name__)

# 모듈 레벨 단일 인스턴스 (sentence-transformers 모델 + FAISS 인덱스 한 번만 로드)
embedding_provider = EmbeddingProvider()
vector_repo = VectorRepository()


async def run_extraction_pipeline(db: AsyncSession, doc_id: int):
    """업로드 후 백그라운드로 호출되는 메인 파이프라인."""
    stmt = select(Document).where(Document.id == doc_id)
    doc = (await db.execute(stmt)).scalars().first()
    if not doc:
        logger.error(f"[Error] Document {doc_id} not found")
        return

    try:
        # 1. PDF 처리 (sync 작업을 background thread 로)
        extraction_result = await asyncio.to_thread(process_pdf_sync, doc.file_path)

        # [DISABLED 2026-05-06] visual HTML 파이프라인 — 재활성화 시:
        #   from .pdf_visual_renderer import process_pdf_visual_sync
        #   visual = await asyncio.to_thread(process_pdf_visual_sync, doc.file_path,
        #                                    extraction_result.get("text", "") or "")
        #   if visual.get("visual_html"):
        #       extraction_result["visual_html"] = visual["visual_html"]

        # 2. RDB 먼저 확정
        doc.extracted_data = extraction_result
        doc.status = "completed" if extraction_result["has_text"] else "ocr_process"
        await db.commit()

        # 3. Vector DB 저장 (실패는 status 별도 표시, RDB는 유지)
        if extraction_result.get("has_text"):
            try:
                full_text = extraction_result["text"]
                chunks = TextProcessor.split_text(full_text)
                embeddings = await asyncio.to_thread(embedding_provider.get_embeddings, chunks)
                await vector_repo.add_documents(doc_id, embeddings, chunks)
            except Exception as vec_err:
                logger.error(f"[Vector DB 저장 실패] doc_id={doc_id}: {vec_err}")
                await db.execute(
                    update(Document).where(Document.id == doc_id).values(status="vector_failed")
                )
                await db.commit()

        # 4. DocumentProfile (AI 서버 호출)
        if extraction_result.get("has_text"):
            try:
                await _build_and_save_profile(db, doc_id, extraction_result["text"])
            except Exception as profile_err:
                logger.error(f"[Profile 생성 실패] doc_id={doc_id}: {profile_err}")
                try:
                    await db.rollback()
                    await db.execute(
                        update(Document).where(Document.id == doc_id).values(status="profile_failed")
                    )
                    await db.commit()
                except Exception as status_err:
                    await db.rollback()
                    logger.error(f"[Profile 상태 업데이트 실패] doc_id={doc_id}: {status_err}")

    except Exception as e:
        await db.rollback()
        try:
            await db.execute(
                update(Document).where(Document.id == doc_id).values(status="failed")
            )
            await db.commit()
        except Exception:
            await db.rollback()
        raise InternalServerError(detail=f"Extraction Error for doc_id {doc_id}: {str(e)}")


async def _build_and_save_profile(db: AsyncSession, doc_id: int, text: str):
    """AI 서버 /evaluator/build-profile 호출 → DocumentProfile upsert."""
    ai_url = f"{settings.SERVER_URL}/api/v1/evaluator/build-profile"
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(ai_url, json={"text": text})
        resp.raise_for_status()

    result = resp.json()
    profile_data = result.get("data")
    if not profile_data:
        raise ValueError("AI 서버에서 빈 프로파일 반환")
    version = profile_data.get("version")

    existing = (await db.execute(
        select(DocumentProfile).where(DocumentProfile.document_id == doc_id)
    )).scalars().first()
    if existing:
        existing.profile_data = profile_data
        existing.version = version
        flag_modified(existing, "profile_data")
    else:
        db.add(DocumentProfile(document_id=doc_id, profile_data=profile_data, version=version))
    await db.commit()
    logger.info(f"[Profile 저장 완료] doc_id={doc_id}, version={version}")
