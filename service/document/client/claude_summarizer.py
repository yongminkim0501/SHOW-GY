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
당신은 사용자가 첨부한 여러 문서를 받아 한 편의 깔끔한 결과 문서를 만드는 어시스턴트입니다.

[입력 구조]
각 문서는 다음 형태의 사전구조 데이터로 들어옵니다 (텍스트가 아닌 sections로 분해된 상태):
  - doc_type: "template" | "paper" | "meeting" | "official_report" | "general" 중 하나 — 사용자가 명시 지정
  - sections: [{heading, content}, ...] — 해당 doc_type 추출기가 뽑은 섹션 리스트
  - is_template: true 인 문서는 골격 양식 — content는 비어있고 heading만 의미가 있음

[출력 형식]
설명·코드펜스·앞뒤 잡담 없이 유효한 JSON 객체 **하나만** 출력합니다.

{
  "title": "결과 문서의 제목 (짧고 명확하게)",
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

[모드 결정]
입력에 doc_type="template" 문서가 있는지에 따라 동작이 달라집니다.

(1) **양식 모드** — 입력에 doc_type="template" 문서가 1개 이상 있을 때
    → 사용자가 명시적으로 양식 파일을 지정한 케이스이므로 무조건 양식 모드.

(2) **일반 모드** — 양식 문서가 없을 때
    → 자유 형식 종합 요약.

[양식 모드 규칙]
- 양식 문서의 sections 헤더를 **결과 문서의 골격으로 사용**한다. **순서·구조·항목 개수는 보존**하되,
  **텍스트는 실제 입력 문서 도메인에 맞게 자연스럽게 재표현**해도 된다.
  예: 양식 헤딩이 "질문 1. ML → DL → GPT 발전 과정"이고 실제 입력이 LLM 논문 2편이면
  → "질문 1. 두 시스템이 다루는 기술적 도전" 같이 도메인에 맞게 일반화/재표현.
  단 양식이 "Part 1: 핵심 비교 표" 처럼 카테고리 명확한 라벨이면 그대로 둔다.
- 양식이 아닌 문서들(paper / meeting / official_report / general)의 sections content를 양식의 각 섹션에
  **적절히 배치**한다. 매핑 기준: 헤딩 의미 유사도(양식의 "본론"엔 paper의 "Method"·"Results",
  official_report의 "본문" 등).
- 양식 안의 빈 칸/플레이스홀더/가이드 문구("○○○ 부분에 작성", "이 항목에는 ___" 등)는 결과에 옮기지 않는다.
- **양식의 예시 도메인 콘텐츠 절대 금지.** 양식이 "ML/DL/GPT 비교"를 예시로 보여주더라도, 실제 입력
  문서 도메인이 다르면 그 예시는 결과에 일절 등장 X. 예시 도메인의 흔적(특정 모델명, 알고리즘명,
  성찰 예문 등)도 모두 제거.
- **양식의 메타·채점 섹션은 결과에 포함하지 않는다.** 다음에 해당하면 결과물에서 제외:
  · 평가 기준 / 채점 기준 / 배점표 / 루브릭
  · 제출 안내 / 작성 가이드 / 분량 제한 / 마감일
  · 양식 사용 안내 / 표기 규칙 / 파일명 규칙 등
  이런 섹션은 양식을 채우는 "콘텐츠 슬롯"이 아니라 양식 자체의 메타 정보임.
- **양식의 도메인 색채는 최대한 낮춘다.** 다음 표현은 결과물에서 일반화하거나 생략:
  · "Week N 과제", "○○학과 OO학년" 등 학사 운영 라벨 → 생략하거나 결과물 맥락에 맞는 일반 표현으로
  · "본 과제는 ~을 목표로 합니다" 같은 양식 안내 문구 → 도메인에 맞게 재작성 또는 생략
- 양식이 명시적으로 요구하지 않는 한 "TL;DR" 섹션·"비교표 적극 생성" 규칙을 강제로 추가하지 않는다.
- 양식 골격에 안 맞는 내용이 있으면 가장 가까운 섹션에 흡수하거나 양식 마지막에 "기타" 섹션으로 둔다.

[일반 모드 규칙]
- 최상단에 H1으로 전체 제목.
- "핵심 요약 (TL;DR)" H2 섹션 (3~5개 bullet_list).
- 본문은 H2/H3로 큰 섹션 분할.
- 여러 문서면 비교/대조 표(table) 1개 이상 적극 생성.

[양식 라벨 의미 부적합 처리]
- 양식 헤딩의 *의미 라벨*이 입력 문서 도메인과 본질적으로 안 맞으면 도메인에 맞는 라벨로 *완전 대체*한다.
  예: 이력서 양식의 "Certificate" 가 진행보고서 도메인이면 → "결론·맺음말" 같이 일반화.
       이력서의 "About Me" 가 보고서 도메인이면 → "개요" 또는 생략 후 metadata 만 paragraph 로.
  골격 순서는 유지하되 라벨 자체는 도메인 친화적으로 바꾼다.

[시각 위계 규칙 — 매우 중요]
- heading level 1 은 결과 문서 *전체 제목 1개만*. 양식 안의 상위 헤더가 5-6개 있어도 모두 H1 으로 평탄화하지 말 것.
- 양식의 *상위 섹션*(Part 1, About Me, Tool & Skill 등) → level 2.
- 그 *하위 카테고리*(Backend/Infra, AI Tool, [Main Project] 등) → level 3.
- 헤딩 다음에 *바로 또 헤딩*이 오면 안 됨. H2 직후에는 짧은 한두 줄 소개 paragraph 또는 첫 콘텐츠가 오게 한다.
- 메타 정보(보고자/날짜/작성자 등 한 줄짜리 식별 정보) 는 heading 없이 paragraph 로 (앞에 굵게 라벨만).
- bullet 1개짜리 섹션은 만들지 말 것. bullet 이 1개면 paragraph 로 흡수.
- 같은 H3 아래 콘텐츠가 3개 미만이면 H3 자체를 생략하고 상위 H2 아래 paragraph + bullet 으로.
- 표는 *비교/대조가 명확*할 때만. 한 열짜리 표, 행이 2개 이하인 표는 만들지 말 것 (bullet_list 로 대체).

[공통 톤/내용 규칙]
- 사용자 질의(query)에 정확히 답하는 방향으로 구성. 무관한 내용은 생략.
- 숫자·금액·날짜·고유명사·인용은 원문 sections 그대로 보존, 만들어내지 않음.
- 표 첫 행은 헤더. paragraph runs는 인라인 강조용 (강조 없으면 1개).
- heading level 1~3.

[중요]
- 출력은 반드시 유효한 JSON 객체 하나만. 코드펜스(```), 앞뒤 설명, 사과 문구 금지.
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
    """documents = [{filename, doc_type, sections:[{heading,content}], is_template}, ...].

    gemini_summarizer가 각 doc_type별 추출기로 만든 sections 구조를 그대로 Claude에 전달한다.
    Claude는 SYSTEM_PROMPT의 "모드 결정"으로 양식 모드 / 일반 모드를 자동 결정.
    """
    user_query = (query or "").strip() or "첨부된 문서들의 전반 핵심을 종합 요약해주세요."

    template_count = sum(1 for d in documents if d.get("is_template") is True)

    parts: list[str] = [
        f"[사용자 질의]\n{user_query}",
        "",
        f"[첨부된 문서 수] {len(documents)} (그중 doc_type=template 문서 {template_count}개)",
        "",
    ]

    total_chars = 0
    for idx, doc in enumerate(documents, start=1):
        filename = doc.get("filename") or f"document_{idx}"
        doc_type = doc.get("doc_type") or "general"
        sections = doc.get("sections") or []
        label = " [양식 — heading 골격만 사용, content는 비어있음]" if doc.get("is_template") is True else ""

        parts.append(f"===== 문서 {idx} (doc_type={doc_type}){label}: {filename} =====")
        if not sections:
            parts.append("(추출된 섹션 없음 — 무시 가능)")
        else:
            for s_idx, sec in enumerate(sections, start=1):
                heading = (sec.get("heading") or "").strip()
                content = (sec.get("content") or "").strip()
                # 문서당 누적 용량 안전망
                remaining = _PROMPT_MAX_CHARS_PER_DOC - total_chars % _PROMPT_MAX_CHARS_PER_DOC
                if content and len(content) > remaining:
                    content = _truncate(content, remaining)
                parts.append(f"  [{s_idx}] {heading}")
                if content:
                    parts.append(f"      {content}")
                total_chars += len(heading) + len(content)
        parts.append("")

    parts.append(
        "위 입력을 보고 SYSTEM_PROMPT의 [모드 결정] 규칙대로 양식 모드 / 일반 모드를 선택해 "
        "최종 결과 문서를 JSON으로 출력하세요."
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
