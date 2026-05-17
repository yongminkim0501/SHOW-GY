"""여러 문서의 추출 텍스트를 사용자 query 기준으로 종합 요약 — Claude 직접 호출.

엔드포인트 흐름:
  업로드된 PDF들 → PyMuPDF로 inline 텍스트 추출 → 이 모듈로 전달
  → Claude가 JSON-blocks 스키마로 응답 → 호출자가 delta_converter로 Quill Delta 변환

Anthropic SDK가 ANTHROPIC_API_KEY 환경변수를 자동으로 읽음.
"""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

import anthropic

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """\
당신은 여러 문서의 추출 텍스트를 받아, 사용자 질의에 맞춰 한 편의 깔끔한 요약 문서를 만드는 어시스턴트입니다.

[출력 형식]
다른 텍스트, 설명, 마크다운 코드펜스 없이 오직 하나의 유효한 JSON 객체만 출력합니다.

{
  "title": "전체 요약 문서의 제목 (짧고 명확하게)",
  "blocks": [
    {"type":"heading","level":1|2|3,"text":"..."},
    {"type":"paragraph","runs":[{"text":"...","bold":false,"italic":false}, ...]},
    {"type":"bullet_list","items":["...","..."]},
    {"type":"ordered_list","items":["...","..."]},
    {"type":"table","rows":[["헤더1","헤더2"],["값1","값2"]]},
    {"type":"blockquote","text":"..."},
    {"type":"divider"}
  ]
}

[구성 규칙]
- 최상단에 H1으로 문서 전체 제목을 둔다.
- 그 다음에 "핵심 요약 (TL;DR)" H2 섹션을 두고, 3~5개 항목의 bullet_list 로 가장 중요한 내용을 먼저 보여준다.
- 본문은 H2 로 큰 섹션을 나누고, 필요하면 H3 로 세분한다.
- 여러 문서가 입력으로 들어오면 문서별 핵심 내용을 비교/대조하는 표(table)를 1개 이상 적극적으로 만든다.
- 숫자/금액/날짜/핵심 용어는 paragraph 의 runs 에서 bold:true 로 강조한다.
- 원문 직접 인용은 blockquote 로 분리한다.
- 큰 섹션 사이에는 divider 를 둘 수 있다.

[톤/내용 규칙]
- 사용자의 질의(query)에 정확히 답하는 방향으로 구성한다. query 와 무관한 내용은 과감히 생략한다.
- 표(table)의 첫 행은 항상 헤더로 간주된다.
- paragraph 의 runs 는 인라인 강조를 위한 텍스트 조각들이다. 강조가 없으면 runs 를 한 개만 둔다.
- heading level 은 1(가장 큼)~3.
- 의미 없는 표/섹션을 억지로 만들지 않는다.

[중요]
- 출력은 반드시 하나의 유효한 JSON 객체만. 코드펜스(```), 앞뒤 설명, 사과 문구 모두 금지.
"""


_PROMPT_MAX_CHARS_PER_DOC = 60_000   # 문서당 본문 최대 글자수 (안전망)
_DEFAULT_MODEL = "claude-sonnet-4-5"
_DEFAULT_MAX_TOKENS = 8192


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    head = text[: int(limit * 0.7)]
    tail = text[-int(limit * 0.3) :]
    return f"{head}\n\n[... 중간 생략 ({len(text) - limit:,}자) ...]\n\n{tail}"


def _build_user_message(documents: list[dict], query: str) -> str:
    """documents = [{filename, text}, ...]. Claude 에게 보낼 user content 조립."""
    user_query = (query or "").strip() or "첨부된 문서들의 전반 핵심을 종합 요약해주세요."

    parts: list[str] = [
        f"[사용자 질의]\n{user_query}",
        "",
        f"[첨부된 문서 수] {len(documents)}",
        "",
    ]
    for idx, doc in enumerate(documents, start=1):
        filename = doc.get("filename") or f"document_{idx}"
        text = _truncate(doc.get("text") or "", _PROMPT_MAX_CHARS_PER_DOC)
        parts.append(f"===== 문서 {idx}: {filename} =====")
        parts.append(text.strip() or "(본문 추출 실패 — 내용 없음)")
        parts.append("")
    parts.append(
        "위 자료를 토대로 사용자 질의에 맞춘 요약 문서를 시스템 규칙대로 JSON 으로 출력하세요."
    )
    return "\n".join(parts)


def _extract_json_object(raw: str) -> dict:
    """Claude 응답에서 JSON 객체만 골라 파싱. 코드펜스/잡설 방어."""
    raw = raw.strip()
    # ```json ... ``` 또는 ``` ... ``` 코드펜스 제거
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", raw, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        raw = fence.group(1).strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    # 첫 { 부터 마지막 } 사이만 추출 (사이드 텍스트 방어)
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = raw[start : end + 1]
        return json.loads(candidate)

    raise ValueError("응답에서 JSON 객체를 찾지 못했습니다.")


def _get_client() -> anthropic.Anthropic:
    return anthropic.Anthropic()


class SummarizeService:
    """문서 텍스트 + 질의 → 구조화 요약 JSON. 인스턴스화 후 summarize() 호출."""

    def __init__(
        self,
        model: str = _DEFAULT_MODEL,
        max_tokens: int = _DEFAULT_MAX_TOKENS,
    ):
        self.model = model
        self.max_tokens = max_tokens
        self._client: anthropic.Anthropic | None = None

    def _client_lazy(self) -> anthropic.Anthropic:
        if self._client is None:
            if not os.getenv("ANTHROPIC_API_KEY"):
                raise RuntimeError("ANTHROPIC_API_KEY 환경변수가 설정되지 않았습니다.")
            self._client = _get_client()
        return self._client

    def summarize(self, documents: list[dict], query: str) -> dict[str, Any]:
        """documents=[{filename, text}, ...], query=사용자 입력 → {title, blocks:[...]}"""
        if not documents:
            raise ValueError("요약할 문서가 없습니다.")

        user_message = _build_user_message(documents, query)

        try:
            message = self._client_lazy().messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_message}],
            )
        except anthropic.APIError as e:
            logger.error(f"[summarize] Anthropic API 오류: {type(e).__name__}: {e}")
            raise

        # 응답 텍스트 추출 (content 는 블록 리스트)
        text_parts: list[str] = []
        for block in message.content:
            if getattr(block, "type", None) == "text":
                text_parts.append(block.text)
        raw_text = "".join(text_parts).strip()
        if not raw_text:
            raise ValueError("Claude 응답이 비어 있습니다.")

        try:
            parsed = _extract_json_object(raw_text)
        except (json.JSONDecodeError, ValueError) as e:
            logger.error(f"[summarize] 응답 JSON 파싱 실패: {e}\nraw={raw_text[:500]}")
            raise ValueError(f"요약 응답 형식 오류: {e}") from e

        if not isinstance(parsed, dict) or "blocks" not in parsed:
            raise ValueError("요약 응답에 'blocks' 키가 없습니다.")

        # title 기본값 / blocks 타입 보정
        parsed.setdefault("title", "요약 문서")
        if not isinstance(parsed["blocks"], list):
            raise ValueError("'blocks' 가 배열이 아닙니다.")

        return parsed
