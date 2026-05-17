"""Map 단계: 각 문서를 Groq(70b)로 병렬 요약.

사용자 질의 + 파일명 + 본문을 보고 Groq가 직접 판단:
- "양식/템플릿"으로 활용하려는 의도면 → 원본 그대로 통과 (요약하지 않음)
- 그 외 참고/근거 자료면 → 핵심 요약 생성

실패한 문서는 원본으로 fallback (전체 파이프라인 중단 안 시킴).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import Any

from groq import AsyncGroq

logger = logging.getLogger(__name__)

_GROQ_MODEL = "llama-3.3-70b-versatile"
# 70b 무료 tier TPM=12K 한도. 시스템(~500tok) + user 오버헤드(~200tok) 빼고 입력 본문은
# 최대 ~10K tokens(한국어 ≈ 25K chars)로 자른다. 그 이상은 머리/꼬리 발췌로 압축.
_MAX_TEXT_CHARS = 25_000
_GROQ_TIMEOUT_SEC = 45.0
_GROQ_MAX_RETRIES = 1  # rate_limit_exceeded 발생 시 backoff 후 1회 재시도
# 무료 tier TPM 보호를 위해 동시 호출 1개로 제한. 5문서 ≈ 10-15초 (acceptable)
_GROQ_CONCURRENCY = 1

_SYSTEM_PROMPT = """당신은 문서 분석 보조자입니다. 주어진 문서를 두 종류 중 하나로 분류하고 처리합니다.

== is_template: true 조건 (엄격하게 적용) ==
**모두 충족해야 함**:
(a) 문서가 "빈 칸/플레이스홀더/괄호" 위주의 형식 양식임 (예: "제목: ___", "○○○ 귀하", "(작성자명)", "{날짜}")
(b) 실제 데이터/사실/내용이 거의 없고 골격/포맷만 있음
(c) 사용자 질의가 명시적으로 이 양식/포맷을 그대로 따라 결과물을 만들고자 함

== is_template: false 조건 (기본값) ==
- 실제 내용/데이터/사실/주장/숫자가 채워진 문서 — 무조건 false
- 사용자가 "참고", "근거", "토대로", "기반으로" 등으로 표현했다면 false
- 애매하면 false (요약하는 게 안전 — 양식 오인하면 토큰 낭비 + 최종 품질 저하)

== false일 때 summary 작성 원칙 ==
- 사용자 질의와 관련된 핵심 정보를 우선 추출
- 숫자, 고유명사, 인용은 원문 그대로 보존
- 원문의 논리 구조(원인-결과, 비교, 시계열) 유지
- 분량은 원본의 1/5 ~ 1/10 수준으로 압축
- 원문에 없는 사실 절대 만들어내지 않음

== 출력 형식 — 엄수 ==
- 반드시 다음 JSON **하나만** 출력. 다른 텍스트(원문 인용, 설명, 코드펜스, 주석)는 절대 금지.
- 첫 문자는 `{`, 마지막 문자는 `}` 이어야 함.

{"is_template": false, "summary": "요약 본문..."}
"""


def _extract_json(raw: str) -> dict:
    """Groq response_format=json_object여도 가끔 코드펜스 섞여 옴 → 방어."""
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
    """원본보다 길면 머리/꼬리만 발췌. 결론/방법론을 보존하기 위해."""
    if len(text) <= limit:
        return text
    head = text[: int(limit * 0.7)]
    tail = text[-int(limit * 0.3) :]
    return f"{head}\n\n[... 중간 {len(text) - limit:,}자 생략 ...]\n\n{tail}"


async def _call_groq_once(client: AsyncGroq, system: str, user: str):
    return await asyncio.wait_for(
        client.chat.completions.create(
            model=_GROQ_MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            # response_format=json_object 미사용: 70b가 가끔 본문 echo 후 JSON 출력 →
            # 서버측 strict 검증에 걸려 400 반환. 클라이언트측 _extract_json 으로 lenient 파싱.
            temperature=0.2,
            max_tokens=4096,
        ),
        timeout=_GROQ_TIMEOUT_SEC,
    )


async def _process_one(client: AsyncGroq, query: str, doc: dict) -> dict:
    """문서 하나 처리. 실패 시 원본 dict 그대로 반환 (passthrough)."""
    filename = doc.get("filename") or "unknown"
    raw_text = (doc.get("text") or "").strip()
    if not raw_text:
        return {"filename": filename, "text": raw_text}

    text_for_llm = _smart_truncate(raw_text, _MAX_TEXT_CHARS)
    user_msg = (
        f"[사용자 질의]\n{(query or '').strip() or '(질의 없음 — 일반 요약)'}\n\n"
        f"[파일명]\n{filename}\n\n"
        f"[파일 내용]\n{text_for_llm}"
    )

    resp = None
    for attempt in range(_GROQ_MAX_RETRIES + 1):
        try:
            resp = await _call_groq_once(client, _SYSTEM_PROMPT, user_msg)
            break
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            # rate_limit_exceeded 인 경우만 backoff 후 재시도
            if "rate_limit" in err.lower() and attempt < _GROQ_MAX_RETRIES:
                wait = 8.0 * (attempt + 1)
                logger.warning(f"[groq] {filename} rate limit — {wait:.0f}초 후 재시도 ({attempt + 1}/{_GROQ_MAX_RETRIES})")
                await asyncio.sleep(wait)
                continue
            logger.warning(f"[groq] {filename} 호출 실패 — 원본 사용: {err}")
            return {"filename": filename, "text": raw_text}
    if resp is None:
        return {"filename": filename, "text": raw_text}

    try:
        raw_content = resp.choices[0].message.content or "{}"
        parsed = _extract_json(raw_content)
    except Exception as e:
        logger.warning(f"[groq] {filename} JSON 파싱 실패 — 원본 사용: {e}")
        return {"filename": filename, "text": raw_text}

    if parsed.get("is_template") is True:
        logger.info(f"[groq] {filename} → template 판정, 원본 유지 ({len(raw_text):,}자)")
        return {"filename": filename, "text": raw_text}

    summary = (parsed.get("summary") or "").strip()
    if not summary:
        logger.warning(f"[groq] {filename} summary 비어있음 — 원본 사용")
        return {"filename": filename, "text": raw_text}

    logger.info(
        f"[groq] {filename} → 요약 완료 ({len(raw_text):,}자 → {len(summary):,}자, "
        f"{len(summary) * 100 // max(len(raw_text), 1)}%)"
    )
    return {"filename": filename, "text": summary}


async def map_summarize(documents: list[dict], query: str) -> list[dict]:
    """각 문서를 Groq로 병렬 처리. 키 미설정 / 전체 실패 시 원본 그대로 반환.

    Args:
        documents: [{filename, text}, ...]
        query: 사용자 질의 (템플릿 의도 판정에 사용)
    Returns:
        같은 구조 list[dict]. 항목별로 요약본 또는 원본 텍스트.
    """
    if not documents:
        return documents
    if not os.getenv("GROQ_API_KEY"):
        logger.warning("[groq] GROQ_API_KEY 미설정 — map 단계 스킵, 원본 그대로 사용")
        return documents

    # 70b 무료 tier TPM 보호: Semaphore로 동시 호출 제한
    sem = asyncio.Semaphore(_GROQ_CONCURRENCY)

    async def _bounded(d: dict) -> dict:
        async with sem:
            return await _process_one(client, query, d)

    client = AsyncGroq()
    try:
        results: list[Any] = await asyncio.gather(
            *[_bounded(d) for d in documents],
            return_exceptions=True,
        )
    finally:
        await client.close()

    out: list[dict] = []
    for original, result in zip(documents, results):
        if isinstance(result, Exception):
            logger.warning(
                f"[groq] {original.get('filename')} 예외 — 원본 사용: "
                f"{type(result).__name__}: {result}"
            )
            out.append(original)
        else:
            out.append(result)
    return out
