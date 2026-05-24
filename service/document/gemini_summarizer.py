"""Map 단계: 사용자가 지정한 doc_type에 맞춰 각 문서를 Gemini로 병렬 추출.

doc_type 별 추출 스키마:
  - template          : 양식 — section_headers만 (사용자가 채울 골격)
  - paper             : 논문 — 자연 섹션(Abstract/Method/Results/Conclusion 등) 자유 분해
  - meeting           : 회의록 — 고정 5개 헤더(일시·참석자/안건/논의/결정/향후)
  - official_report   : 공문·보고서 — 고정 4개 헤더(제목·발신/개요/본문/결론·요청)
  - general           : 일반 — 자유 요약(단일 섹션)

모든 타입 통일 출력 dict:
  {
    "filename": str,
    "doc_type": str,
    "sections": [{"heading": str, "content": str}, ...],
    "is_template": bool,     # template인 경우만 True
  }

→ summarize_service._build_user_message는 sections 만 보고 동작.

실패한 문서는 doc_type='general' + sections=[{heading:"본문", content:raw_text}] 로 fallback.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import Any

import google.generativeai as genai

logger = logging.getLogger(__name__)

_GEMINI_MODEL = "gemini-2.5-flash"
_MAX_TEXT_CHARS = 25_000
_GEMINI_TIMEOUT_SEC = 60.0
_GEMINI_MAX_RETRIES = 1
_GEMINI_CONCURRENCY = 3

SUPPORTED_DOC_TYPES = ("template", "paper", "meeting", "official_report", "general")
DEFAULT_DOC_TYPE = "general"


# 타입별 system prompt — 출력 JSON 스키마가 다 다르므로 라우팅 시 함께 사용한다.
_PROMPTS: dict[str, str] = {
    "template": """당신은 양식/템플릿 문서에서 **구조 골격만** 추출하는 보조자입니다.
사용자는 이 양식의 형식을 따라 다른 문서들의 내용을 채워 결과물을 만들려고 합니다.

== 추출 규칙 ==
- 양식의 각 섹션/단계/표/목록의 **헤더(제목)만 순서대로** 뽑습니다.
- 빈 칸/플레이스홀더("___", "(   )", "{날짜}", "○○○" 등)는 결과에 포함하지 않습니다.
- 예시 콘텐츠/예시 도메인(예: "ML/DL/GPT 비교"가 예시로 박혀있어도)은 포함하지 않습니다.
- 평가 기준/배점/작성 가이드 같은 부가 섹션이 있으면 그것도 헤더에 포함합니다.
- 양식 안에 여러 하위 양식이 있으면 가장 메인으로 보이는 하나만 선택합니다.

== 출력 형식 (엄수) ==
유효한 JSON 객체 **하나만** 출력. 코드펜스/설명/주석 금지. 첫 문자 `{`, 마지막 문자 `}`.

{"doc_type": "template", "section_headers": ["1. 제목", "2. 개요", "3. 본론", "4. 결론"]}
""",
    "paper": """당신은 학술 논문에서 자연 섹션을 추출하는 보조자입니다.

== 추출 규칙 ==
- 논문의 실제 섹션 구조를 따라 분해합니다 (Abstract / Introduction / Related Work / Method / Results / Conclusion 등 — 논문에 실제로 있는 것만).
- 각 섹션의 핵심 내용을 3~7문장으로 압축합니다.
- 숫자/모델명/데이터셋 이름/저자명/벤치마크 명은 원문 그대로 보존합니다.
- 원문에 없는 사실은 절대 만들지 않습니다.
- 5~8개 섹션이 일반적입니다. 너무 잘게 쪼개거나 1~2개로 뭉치지 않습니다.

== 출력 형식 (엄수) ==
{"doc_type": "paper", "sections": [
  {"heading": "Abstract", "content": "..."},
  {"heading": "Method", "content": "..."}
]}
""",
    "meeting": """당신은 회의록에서 고정 항목을 추출하는 보조자입니다.

== 추출 규칙 ==
- 아래 5개 헤더로 **고정** 추출합니다.
- 각 항목 content는 원문 기반 3~6문장.
- 원문에 해당 정보가 없으면 content를 "(원문에 명시되지 않음)" 으로 둡니다. 만들어내지 않습니다.

== 출력 형식 (엄수) ==
{"doc_type": "meeting", "sections": [
  {"heading": "일시·참석자", "content": "..."},
  {"heading": "안건", "content": "..."},
  {"heading": "논의 내용", "content": "..."},
  {"heading": "결정 사항", "content": "..."},
  {"heading": "향후 일정", "content": "..."}
]}
""",
    "official_report": """당신은 공문 또는 보고서에서 핵심 항목을 추출하는 보조자입니다.

== 추출 규칙 ==
- 아래 4개 헤더로 **고정** 추출합니다.
- 각 항목 content는 3~7문장. 본문은 좀 더 길어도 됩니다.
- 원문에 정보가 없으면 "(원문에 명시되지 않음)" 으로 둡니다.

== 출력 형식 (엄수) ==
{"doc_type": "official_report", "sections": [
  {"heading": "제목·발신/수신", "content": "..."},
  {"heading": "개요·배경", "content": "..."},
  {"heading": "본문", "content": "..."},
  {"heading": "결론·요청사항", "content": "..."}
]}
""",
    "general": """당신은 임의 문서의 핵심을 압축 요약하는 보조자입니다.

== 추출 규칙 ==
- 사용자 질의와 관련된 내용을 우선해 압축합니다.
- 분량은 원본의 1/5 ~ 1/10 수준.
- 숫자/고유명사/인용은 원문 보존.
- 원문에 없는 사실 만들지 않음.

== 출력 형식 (엄수) ==
{"doc_type": "general", "summary": "..."}
""",
}


_GENERATION_CONFIG = {
    "temperature": 0.2,
    "max_output_tokens": 8192,
    "response_mime_type": "application/json",
}


def _extract_json(raw: str) -> dict:
    raw = (raw or "").strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", raw, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        raw = fence.group(1).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start != -1 and end > start:
            return json.loads(raw[start : end + 1])
        raise


def _smart_truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    head = text[: int(limit * 0.7)]
    tail = text[-int(limit * 0.3) :]
    return f"{head}\n\n[... 중간 {len(text) - limit:,}자 생략 ...]\n\n{tail}"


def _fallback_general_sections(raw_text: str) -> list[dict]:
    """Gemini 호출 실패 / 파싱 실패 시 원본 텍스트를 단일 섹션으로 감싸 fallback."""
    return [{"heading": "본문", "content": _smart_truncate(raw_text, _MAX_TEXT_CHARS)}]


def _normalize_to_sections(parsed: dict, doc_type: str, raw_text: str) -> dict:
    """타입별 Gemini 응답을 통일 dict {doc_type, sections, is_template} 로 정규화."""
    if doc_type == "template":
        headers = parsed.get("section_headers") or []
        if not isinstance(headers, list) or not headers:
            return {"doc_type": "general", "sections": _fallback_general_sections(raw_text), "is_template": False}
        sections = [{"heading": str(h), "content": ""} for h in headers if str(h).strip()]
        return {"doc_type": "template", "sections": sections, "is_template": True}

    if doc_type == "general":
        summary = (parsed.get("summary") or "").strip()
        if not summary:
            return {"doc_type": "general", "sections": _fallback_general_sections(raw_text), "is_template": False}
        return {"doc_type": "general", "sections": [{"heading": "요약", "content": summary}], "is_template": False}

    # paper, meeting, official_report 는 모두 sections 리스트 직접 반환
    raw_sections = parsed.get("sections") or []
    if not isinstance(raw_sections, list) or not raw_sections:
        return {"doc_type": "general", "sections": _fallback_general_sections(raw_text), "is_template": False}
    sections: list[dict] = []
    for s in raw_sections:
        if not isinstance(s, dict):
            continue
        heading = str(s.get("heading") or "").strip()
        content = str(s.get("content") or "").strip()
        if heading and content:
            sections.append({"heading": heading, "content": content})
    if not sections:
        return {"doc_type": "general", "sections": _fallback_general_sections(raw_text), "is_template": False}
    return {"doc_type": doc_type, "sections": sections, "is_template": False}


async def _call_gemini_once(model: "genai.GenerativeModel", user: str):
    return await asyncio.wait_for(
        model.generate_content_async(
            user,
            generation_config=_GENERATION_CONFIG,
        ),
        timeout=_GEMINI_TIMEOUT_SEC,
    )


async def _process_one(api_key: str, query: str, doc: dict, doc_type: str) -> dict:
    """단일 문서 처리. 항상 {filename, doc_type, sections, is_template} 반환."""
    filename = doc.get("filename") or "unknown"
    raw_text = (doc.get("text") or "").strip()
    if not raw_text:
        return {"filename": filename, "doc_type": "general", "sections": [], "is_template": False}

    if doc_type not in SUPPORTED_DOC_TYPES:
        logger.warning(f"[gemini] {filename} 알 수 없는 doc_type={doc_type!r} → general로 fallback")
        doc_type = DEFAULT_DOC_TYPE

    system_prompt = _PROMPTS[doc_type]
    # 모델은 호출별로 새로 만들어 system_instruction을 doc_type별로 다르게 줌
    model = genai.GenerativeModel(_GEMINI_MODEL, system_instruction=system_prompt)

    text_for_llm = _smart_truncate(raw_text, _MAX_TEXT_CHARS)
    user_msg = (
        f"[사용자 질의]\n{(query or '').strip() or '(질의 없음)'}\n\n"
        f"[파일명]\n{filename}\n\n"
        f"[파일 내용]\n{text_for_llm}"
    )

    resp = None
    for attempt in range(_GEMINI_MAX_RETRIES + 1):
        try:
            resp = await _call_gemini_once(model, user_msg)
            break
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            if any(s in err for s in ("429", "ResourceExhausted", "503")) and attempt < _GEMINI_MAX_RETRIES:
                wait = 6.0 * (attempt + 1)
                logger.warning(f"[gemini] {filename}({doc_type}) rate/일시 오류 — {wait:.0f}초 후 재시도")
                await asyncio.sleep(wait)
                continue
            logger.warning(f"[gemini] {filename}({doc_type}) 호출 실패 — 원본 fallback: {err}")
            return {
                "filename": filename,
                "doc_type": "general",
                "sections": _fallback_general_sections(raw_text),
                "is_template": False,
            }
    if resp is None:
        return {
            "filename": filename,
            "doc_type": "general",
            "sections": _fallback_general_sections(raw_text),
            "is_template": False,
        }

    try:
        raw_content = (resp.text or "").strip()
        parsed = _extract_json(raw_content)
    except Exception as e:
        logger.warning(f"[gemini] {filename}({doc_type}) JSON 파싱 실패 — 원본 fallback: {e}")
        return {
            "filename": filename,
            "doc_type": "general",
            "sections": _fallback_general_sections(raw_text),
            "is_template": False,
        }

    normalized = _normalize_to_sections(parsed, doc_type, raw_text)
    normalized["filename"] = filename
    logger.info(
        f"[gemini] {filename}({doc_type}) → {normalized['doc_type']} sections={len(normalized['sections'])}"
    )
    return normalized


async def map_summarize(
    documents: list[dict],
    query: str,
    doc_types: list[str] | None = None,
) -> list[dict]:
    """각 문서를 doc_type 별 프롬프트로 병렬 추출.

    Args:
        documents: [{filename, text}, ...]
        query: 사용자 질의
        doc_types: documents와 길이 같은 list. None이면 전체 general.
    Returns:
        [{filename, doc_type, sections, is_template}, ...] — 입력 순서 유지.
    """
    if not documents:
        return documents

    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        logger.warning("[gemini] GEMINI_API_KEY 미설정 — map 단계 스킵, 원본 단일 섹션으로 통과")
        return [
            {
                "filename": d.get("filename") or "unknown",
                "doc_type": "general",
                "sections": _fallback_general_sections((d.get("text") or "").strip()),
                "is_template": False,
            }
            for d in documents
        ]

    genai.configure(api_key=api_key)

    # doc_types 정규화: None/짧음/긴 경우 모두 documents 길이에 맞춤
    types: list[str] = list(doc_types or [])
    while len(types) < len(documents):
        types.append(DEFAULT_DOC_TYPE)
    types = types[: len(documents)]

    sem = asyncio.Semaphore(_GEMINI_CONCURRENCY)

    async def _bounded(d: dict, t: str) -> dict:
        async with sem:
            return await _process_one(api_key, query, d, t)

    results: list[Any] = await asyncio.gather(
        *[_bounded(d, t) for d, t in zip(documents, types)],
        return_exceptions=True,
    )

    out: list[dict] = []
    for original, t, result in zip(documents, types, results):
        if isinstance(result, Exception):
            logger.warning(
                f"[gemini] {original.get('filename')}({t}) 예외 — 원본 fallback: "
                f"{type(result).__name__}: {result}"
            )
            out.append(
                {
                    "filename": original.get("filename") or "unknown",
                    "doc_type": "general",
                    "sections": _fallback_general_sections((original.get("text") or "").strip()),
                    "is_template": False,
                }
            )
        else:
            out.append(result)
    return out
