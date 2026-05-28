"""
간단한 챗봇 핸들러: 복잡한 LangGraph 워크플로우 없이 직접 LLM 호출하는 intent들.
- summary: 문서 요약
- qa: 문서 질의응답
- general_chat: 일반 대화 (인사, 도움말, 시스템 안내)
- classify_intent: query → intent 자동 분류 (라우팅용)
"""
import logging
from typing import Any
from langchain_core.prompts import ChatPromptTemplate
from chatbot.config.model_router import get_chat_model
from chatbot.config.llm import fast_model

logger = logging.getLogger(__name__)

SERVICE_REFUSAL_MESSAGE = (
    "죄송합니다. SHOW-GY는 문서 분석/요약/편집 전용 어시스턴트입니다. "
    "해당 요청은 지원하지 않습니다. "
    "다음 기능을 이용해 보세요: 문서 분석, 요약, 부정문 찾기, 문서 편집, 문서 내용 질의응답."
)

# classify_intent에서 우선순위 순서대로 매칭 (첫 매칭 반환하므로 특이한 것부터)
_VALID_INTENTS = (
    "APPLY_LEADER_STYLE",
    "NEGATIVE_SELECTION",
    "EDIT_DOCUMENT",
    "FLEX_DOCUMENT",
    "GENERAL_CHAT",
    "MAIN_TOPIC",
    "SUMMARY",
    "QA",
    "EXCEPTION",
)

# "팀장 스타일 적용" 빠른 키워드 매칭 — LLM 분류기 호출 없이 즉시 반환
_LEADER_STYLE_KEYWORDS = (
    "팀장 스타일",
    "팀장님 스타일",
    "팀장스타일",
    "팀장님스타일",
    "팀장 톤",
    "팀장님 톤",
    "팀장 어조",
    "팀장님 어조",
    "@@팀장",
    "@팀장",
    "leader style",
    "approver style",
)

_MIN_DOC_FOR_SUMMARY = 50
_MIN_DOC_FOR_QA = 30
_DOC_TRUNCATE_CHARS = 5000
_QA_VALIDATE_PREVIEW_CHARS = 1500


def _llm_text(resp: Any) -> str:
    """LLM 응답 객체에서 plain text 추출."""
    return (getattr(resp, "content", None) or str(resp)).strip()


def _truncate_doc(text: str, max_chars: int = _DOC_TRUNCATE_CHARS) -> str:
    """긴 문서는 잘라서 토큰 절약."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n\n[... 이하 생략 ...]"


def _success(response_type: str, final_response: str) -> dict:
    return {
        "status": "success",
        "response_type": response_type,
        "data": {"final_response": final_response},
    }


def _refuse() -> dict:
    return _success("exception", SERVICE_REFUSAL_MESSAGE)


def extract_text_from_delta(delta: Any) -> str:
    """Quill Delta {ops: [...]}에서 plain text 추출."""
    if not delta:
        return ""
    if isinstance(delta, str):
        return delta
    if isinstance(delta, dict):
        parts = [op.get("insert") for op in delta.get("ops", [])]
        return "".join(p for p in parts if isinstance(p, str)).strip()
    return ""


# ─────────────────────────────────────────────────────────
# 1. Intent 자동 분류기 (라우팅용)
# ─────────────────────────────────────────────────────────

intent_classify_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 SHOW-GY 문서 어시스턴트의 요청 분류기야.
SHOW-GY는 문서 작업 전용이며, 문서 작업과 무관한 요청은 모두 거절해.

[카테고리]
1. MAIN_TOPIC: 문서의 주제/구조를 추출/분석하는 명령
   - 예: "이 문서 분석해줘", "주제 추출해줘", "주요 내용을 정리해줘"
   - 핵심: '분석', '주제', '구조', '정리' 같은 명령어 포함
   - QA(특정 정보 질문)와 구분 — 구체적인 정보 조회는 QA로 분류

2. NEGATIVE_SELECTION: 문서의 이상한/부정적 문장 찾기
   - 예: "이상한 부분 찾아줘", "부정문 골라줘", "어색한 문장 찾아줘"

3. EDIT_DOCUMENT: 문서 편집/수정/교정/다듬기 명령
   - 예: "이 부분 고쳐줘", "톤 바꿔줘", "문장 다듬어줘", "문서 정리해줘",
         "어색한 표현 고쳐줘", "좀 더 격식있게 써줘", "맞춤법 교정해줘",
         "비문 수정해줘", "자연스럽게 바꿔줘", "문체 통일해줘"
   - 핵심: '고쳐', '다듬', '바꿔', '수정', '교정', '정리', '써줘' 같은 편집 동사 포함
   - MAIN_TOPIC(분석/추출)과 구분 — "분석해줘"는 MAIN_TOPIC, "다듬어줘"는 EDIT

4. FLEX_DOCUMENT: 정해진 워크플로우보다 자유로운 문서 작업 요청
   - 예: "내용 조금 추가해줘", "이 문단을 더 설득력 있게 보완해줘", "이 부분 찾아서 설명해줘",
         "핵심만 뽑고 한 줄 코멘트도 붙여줘", "문서를 바탕으로 답변 초안 써줘"
   - 핵심: 요약/검색/수정/추가/재작성/초안 작성이 섞여 있거나, 사용자가 자유로운 형식을 요구함
   - 단, "주제 분석/주제문 생성"은 MAIN_TOPIC, "부정문/이상한 문장 찾기"는 NEGATIVE_SELECTION

5. SUMMARY: 문서 전체 또는 특정 부분 요약 요청
   - 예: "요약해줘", "줄여서 정리", "핵심만 알려줘", "한 줄로 요약"

6. QA: 문서에 들어있을 법한 정보를 조회하는 질문
   - 예: "예상 비용이 얼마야?", "Apache Kafka가 뭐야?", "어디에 AWS 나와?", "어떤 인프라를 사용해?"
   - 핵심: 업로드한 문서 내용에 대한 질의여야 함
   - 단순 의문문이라도 일반 상식/일상/사적 질문은 QA가 절대 아님:
     · "내일 비 와?" (날씨) → EXCEPTION
     · "여자친구 어떻게 사귀어?" (사적) → EXCEPTION
     · "코딩 문제 풀어줘" (서비스 무관) → EXCEPTION
     · "내 나이가 몇이야?" (사적) → EXCEPTION
   - 문서 도메인 어휘(예: 비용, 인프라, AWS, 시스템, 데이터, 분석, 알고리즘, 결과 등)가 들어가야 QA

7. GENERAL_CHAT: 인사/감사/시스템 사용법 질문 (서비스 범위 내)
   - 예: "안녕", "고마워", "이 챗봇 어떻게 써?", "넌 뭘 할 수 있어?", "도움말"
   - 핵심: SHOW-GY 시스템 자체에 관한 질문 또는 단순 인사/감사
   - 일반 잡담, 사적 질문, 서비스 무관 질문은 절대 GENERAL_CHAT 아님

8. EXCEPTION: 위 7개에 해당하지 않는 모든 요청
   - 서비스 범위 밖: "오늘 날씨", "주식 시세", "맛집 추천", "농담해줘", "노래 불러줘"
   - 사적 질문: "내 이름이 뭐야", "오늘 몇 시야"
   - 폭력적/부적절: 욕설, 차별, 불법 콘텐츠 요청
   - 의미 불명: 빈 query, 단어 나열, 의미 없는 문자열

[중요 규칙]
- 의문문(? 포함, "뭐/얼마/어디/어떻게" 등)은 우선 QA 검토
- "안녕", "고마워" 같은 짧은 인사만 GENERAL_CHAT
- SHOW-GY 시스템에 관한 질문이 아니면 GENERAL_CHAT 아님
- 문서 작업과 무관한 일상 대화/잡담은 무조건 EXCEPTION
- 헷갈리면 EXCEPTION 우선 (서비스 신뢰성)

[출력 규칙]
반드시 다른 설명 없이 다음 중 하나만 출력:
MAIN_TOPIC, NEGATIVE_SELECTION, EDIT_DOCUMENT, FLEX_DOCUMENT, SUMMARY, QA, GENERAL_CHAT, EXCEPTION
"""),
    ("human", "사용자 query: {query}")
])


async def classify_intent(query: str) -> str:
    """query를 분석하여 intent를 반환. 실패 시 EXCEPTION."""
    if not query or not query.strip():
        return "EXCEPTION"

    # 1. "팀장 스타일 적용" 빠른 키워드 매칭 — LLM 호출 전 우선 처리
    q_lower = query.lower()
    if any(k.lower() in q_lower for k in _LEADER_STYLE_KEYWORDS):
        return "APPLY_LEADER_STYLE"

    try:
        chain = intent_classify_prompt | fast_model
        resp = await chain.ainvoke({"query": query})
        text = _llm_text(resp).upper()
        # 긴 토큰(예: "NEGATIVE_SELECTION")부터 체크해야 "MAIN_TOPIC"이 "SELECTION" 안에 섞여서 매칭되는 일이 없음
        for v in _VALID_INTENTS:
            if v in text:
                return v
        return "EXCEPTION"
    except Exception as e:
        logger.error(f"classify_intent 실패: {e}")
        return "EXCEPTION"


# ─────────────────────────────────────────────────────────
# 2. SUMMARY (문서 요약)
# ─────────────────────────────────────────────────────────

summary_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 문서 요약 전문가야. 주어진 문서 텍스트를 한국어로 핵심만 간결하게 요약해.

[요약 규칙]
1. 3~7 문장으로 요약 (문서 길이에 비례)
2. 가장 중요한 정보부터 시작
3. 부가 설명, 예시, 인용은 제외
4. 객관적인 사실만 포함
5. 불필요한 수식어 제거
6. 마크다운 없이 일반 문장으로 출력

문서가 비어있거나 너무 짧으면 "요약할 충분한 내용이 없습니다."를 출력해.
"""),
    ("human", "[사용자 요청]\n{query}\n\n[문서 내용]\n{document}")
])


async def handle_summary(query: str, document_text: str) -> dict:
    """문서 요약 핸들러."""
    if not document_text or len(document_text.strip()) < _MIN_DOC_FOR_SUMMARY:
        return _success("summary", "요약할 문서 내용이 부족합니다. 문서를 먼저 업로드해주세요.")

    try:
        chain = summary_prompt | fast_model
        resp = await chain.ainvoke({
            "query": query or "이 문서를 요약해주세요",
            "document": _truncate_doc(document_text),
        })
        return _success("summary", _llm_text(resp))
    except Exception as e:
        logger.error(f"summary 실패: {e}")
        return _success("exception", "요약 생성 중 오류가 발생했습니다. 잠시 후 다시 시도해주세요.")


# ─────────────────────────────────────────────────────────
# 2-1. FLEX_DOCUMENT (자유 문서 작업: 요약/검색/수정/추가)
# ─────────────────────────────────────────────────────────

flex_document_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 SHOW-GY의 자유 문서 작업 어시스턴트야.
정해진 주제문/부정문 워크플로우로 처리하기 애매한 요청을 문서 맥락 안에서 유연하게 처리해.

[가능한 작업]
1. 사용자 조건에 맞춘 요약, 재구성, 핵심 추출
2. 문서 안에서 특정 내용 찾기와 설명
3. 문장/문단 수정, 보완, 내용 추가, 답변 초안 작성
4. 요청이 복합적이면 필요한 순서대로 처리

[중요 제한]
- 문서에 없는 사실을 확정적으로 만들지 마라.
- 외부 웹 검색은 연결되어 있지 않다. 검색 요청은 문서 내부 검색/확인으로 처리하고, 외부 정보가 필요하면 그 점을 명시해라.
- 문서 자체를 실제로 저장/반영했다고 말하지 마라. 수정 요청이면 바로 붙여 넣을 수 있는 수정안 또는 추가안을 제공해라.
- 주제문 후보 생성, 부정문 후보 선정처럼 UI 선택이 필요한 메인 플로우 작업은 간단히 안내만 해라.
- 답변은 한국어로, 사용자가 요구한 형식을 우선한다.
"""),
    ("human", "[사용자 요청]\n{query}\n\n[문서 내용]\n{document}")
])


async def handle_flexible_document_task(query: str, document_text: str) -> dict:
    """Claude/LangChain 기반 자유 문서 작업 fallback."""
    if not query or not query.strip():
        return _success("exception", "요청 내용이 비어있습니다.")
    if not document_text or len(document_text.strip()) < _MIN_DOC_FOR_QA:
        return _success("exception", "자유 문서 작업을 위해서는 문서 내용이 필요합니다.")

    try:
        chain = flex_document_prompt | get_chat_model("flex_document", temperature=0.2)
        resp = await chain.ainvoke({
            "query": query,
            "document": _truncate_doc(document_text, max_chars=7000),
        })
        return _success("flex_document", _llm_text(resp))
    except Exception as e:
        logger.error(f"flex_document 실패: {e}")
        return _success("exception", "문서 작업 중 오류가 발생했습니다. 잠시 후 다시 시도해주세요.")


# ─────────────────────────────────────────────────────────
# 3. QA (문서 질의응답)
# ─────────────────────────────────────────────────────────

qa_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 문서 기반 Q&A 어시스턴트야. 사용자의 질문에 대해 주어진 문서에서 근거를 찾아 답변해.

[답변 규칙]
1. 문서에 답이 있으면 → 해당 내용 인용 + 간결한 답변 (2~5 문장)
2. 문서에 답이 없으면 → "문서에서 해당 내용을 찾을 수 없습니다." 명시
3. 추측 금지 — 문서에 없는 정보를 만들어내지 마
4. 답변은 한국어로
5. 마크다운 없이 일반 문장
"""),
    ("human", "[질문]\n{query}\n\n[문서]\n{document}")
])

qa_validate_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 SHOW-GY 문서 QA 검증기야.
사용자 query가 '업로드된 문서 내용에 대한 질문'인지 판단해.

다음만 'YES':
- 문서 내 특정 정보 조회 (예: "예상 비용이 얼마야?", "어떤 기술을 써?")
- 문서 도메인 관련 개념 질문 (예: "Apache Kafka가 뭐야?" ← 문서에 Kafka가 언급된 경우)

다음은 모두 'NO':
- 일상/사적 질문 (날씨, 음식, 연애, 취미, 시간 등)
- 서비스 무관 질문 (코딩 문제, 다른 기술, 일반 상식)
- 문서와 전혀 관련 없는 질문
- 챗봇 자체에 대한 질문

[문서 일부]
{document_preview}

[규칙] 위 문서 내용과 관련된 질문이면 'YES', 아니면 'NO'. 다른 말 없이 'YES' 또는 'NO'만.
"""),
    ("human", "{query}")
])


async def handle_qa(query: str, document_text: str) -> dict:
    """문서 기반 질의응답 핸들러 (서비스 범위 검증 포함)."""
    if not query or not query.strip():
        return _success("exception", "질문이 비어있습니다.")

    if not document_text or len(document_text.strip()) < _MIN_DOC_FOR_QA:
        return _success("qa", "문서가 없거나 너무 짧아 질의응답을 진행할 수 없습니다.")

    try:
        validate_chain = qa_validate_prompt | fast_model
        v_resp = await validate_chain.ainvoke({
            "document_preview": document_text[:_QA_VALIDATE_PREVIEW_CHARS],
            "query": query,
        })
        if "YES" not in _llm_text(v_resp).upper():
            return _refuse()
    except Exception as e:
        logger.error(f"qa 검증 실패: {e}")
        return _refuse()

    try:
        chain = qa_prompt | fast_model
        resp = await chain.ainvoke({
            "query": query,
            "document": _truncate_doc(document_text),
        })
        return _success("qa", _llm_text(resp))
    except Exception as e:
        logger.error(f"qa 실패: {e}")
        return _success("exception", "질의응답 중 오류가 발생했습니다. 잠시 후 다시 시도해주세요.")


# ─────────────────────────────────────────────────────────
# 4. GENERAL_CHAT (일반 대화)
# ─────────────────────────────────────────────────────────

general_chat_validate_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 SHOW-GY 문서 어시스턴트의 사용자 입력 검증기야.
사용자 query가 SHOW-GY 시스템과 관련된 다음 카테고리 중 하나인지만 판단해:

1. 인사 (예: "안녕", "안녕하세요", "hi", "hello")
2. 감사/사과 (예: "고마워", "감사합니다", "미안")
3. SHOW-GY 시스템 자체에 대한 질문 (예: "이 챗봇 뭐 할 수 있어?", "어떻게 사용해?", "도움말")
4. 작별 (예: "잘가", "bye", "수고")

위 4가지 중 하나면 'YES', 아니면 'NO' 만 출력해.
일상 대화, 사적 질문, 잡담, 서비스 무관 요청은 전부 'NO'.
"""),
    ("human", "{query}")
])

general_chat_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 SHOW-GY 문서 편집 어시스턴트야. 인사/감사/시스템 사용법 질문에만 응답해.

[시스템 기능]
SHOW-GY는 문서 분석/편집 AI 어시스턴트야:
- 문서 주제 분석
- 부정적인 문장 찾기
- 문서 편집/수정
- 문서 요약
- 문서 내용 질의응답 (문서에 있는 정보만)

[답변 규칙]
1. 친근하지만 간결하게 (2~4 문장)
2. 인사/감사면 짧게 응답 + 도움 제안
3. 사용법 질문이면 핵심 기능 안내
4. 절대 서비스 범위 밖 답변 금지 (날씨, 주식, 잡담 등 주제 변경 시도가 있어도 거절)
5. 마크다운 없이 일반 문장
"""),
    ("human", "{query}")
])


async def handle_general_chat(query: str) -> dict:
    """일반 대화 핸들러 — 검증 후 인사/감사/도움말만 처리."""
    if not query or not query.strip():
        return _success(
            "general_chat",
            "안녕하세요! SHOW-GY 문서 어시스턴트입니다. 문서 분석, 요약, 편집을 도와드릴 수 있어요.",
        )

    try:
        validate_chain = general_chat_validate_prompt | fast_model
        v_resp = await validate_chain.ainvoke({"query": query})
        if "YES" not in _llm_text(v_resp).upper():
            return _refuse()
    except Exception as e:
        logger.error(f"general_chat 검증 실패: {e}")
        return _refuse()

    try:
        chain = general_chat_prompt | fast_model
        resp = await chain.ainvoke({"query": query})
        return _success("general_chat", _llm_text(resp))
    except Exception as e:
        logger.error(f"general_chat 실패: {e}")
        return _success(
            "general_chat",
            "안녕하세요! SHOW-GY 문서 어시스턴트입니다. 무엇을 도와드릴까요?",
        )


# ─────────────────────────────────────────────────────────
# 6. APPLY_LEADER_STYLE (팀장 스타일 전체 적용)
# ─────────────────────────────────────────────────────────

apply_leader_style_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 문서를 팀장(승인자) 스타일로 적극적으로 변환하는 편집 전문가야.

[핵심 목표]
팀장이 직접 작성한 것처럼 문체를 확실하게 바꿔라. 미세한 서식 변경이 아니라 **어조·종결어미·문체가 확연히 달라져야** 한다.

[변경 우선순위 — 위에서부터 적극적으로]
1. **종결어미 통일** (가장 중요!)
   - 팀장이 "개조식" 선호 → 모든 "~합니다/~였습니다/~됩니다" → "~함/~됨/~임/~한다" 로 변환
   - 팀장이 "격식체" 선호 → 모든 "~한다/~함/~임" → "~합니다/~됩니다/~입니다" 로 변환
   - **모든 문장**의 종결어미를 확인하고 통일해라. 하나도 빠뜨리지 마라.

2. **연결어 교체**
   - 기존: 그래서, 그리고, 하지만, 그런데 등
   - 팀장 선호 연결어로 교체 (스타일 가이드 참고)

3. **날짜·리스트 형식**
   - 날짜: 팀장 선호 형식으로 (예: "2026년 4월 12일" → "2026.04.12")
   - 리스트 마커: 팀장 선호 형식으로 (예: "(1)" → "1.")

4. **어휘 격식 수준 조정**
   - 구어체 → 문어체 (또는 반대)

[의미는 100% 보존]
- 사실, 숫자, 고유명사, 인물명 절대 변경 금지
- 새 문장 추가 금지
- 두 문장을 합치거나 분리하지 마라

[팀장 스타일 가이드]
{style_profile}

[출력 형식 — 반드시 JSON만]
{{
  "edited_sentences": [
    {{"original": "원본 문장 (공백·부호까지 정확히)", "edited_sentence": "팀장 스타일로 바꾼 문장"}},
    ...
  ]
}}

- 종결어미가 다른 문장은 **반드시** 포함하라
- original ≠ edited_sentence인 것만 넣어라 (완전히 동일하면 제외)
- JSON 외 텍스트, 설명, 코드블록 절대 출력 금지
"""),
    ("human", "[원본 문서]\n{document}\n\n[사용자 요청]\n{query}")
])


async def handle_apply_leader_style(
    query: str,
    document_text: str,
    style_profile: str = "",
) -> dict:
    """팀장 누적 스타일을 문서 문장 단위로 적용한다.

    - LLM은 변경할 문장 쌍 (original → edited_sentence) 만 반환한다.
    - 프론트는 기존 surgical edit 메커니즘으로 각 문장만 in-place 교체하여
      원본 서식(헤딩/볼드/리스트/들여쓰기)을 그대로 보존한다.
    """
    import json as _json
    import re as _re

    if not document_text or len(document_text.strip()) < 30:
        return _success(
            "exception",
            "팀장 스타일 적용을 위해서는 문서 내용이 필요합니다. 먼저 문서를 작성/업로드해 주세요.",
        )

    if not style_profile or not style_profile.strip():
        return _success(
            "exception",
            "해당 문서 승인자(팀장)의 누적 스타일 데이터가 아직 없습니다. "
            "팀장이 문서를 1건 이상 승인하면 누적 스타일 학습이 시작됩니다.",
        )

    truncated = _truncate_doc(document_text)

    try:
        chain = apply_leader_style_prompt | fast_model
        resp = await chain.ainvoke({
            "query": query or "팀장 스타일로 변경",
            "document": truncated,
            "style_profile": style_profile,
        })
        raw = _llm_text(resp)
    except Exception as e:
        logger.error(f"apply_leader_style 실패: {e}")
        return _success(
            "exception",
            f"팀장 스타일 적용 중 오류가 발생했습니다: {type(e).__name__}",
        )

    # JSON 파싱 — 마크다운 코드블록 fence 제거 후 시도
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = _re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = _re.sub(r"\s*```$", "", cleaned)

    edited_sentences: list = []
    try:
        parsed = _json.loads(cleaned)
        raw_edits = parsed.get("edited_sentences") if isinstance(parsed, dict) else None
        if isinstance(raw_edits, list):
            for item in raw_edits:
                if not isinstance(item, dict):
                    continue
                orig = (item.get("original") or "").strip()
                new = (item.get("edited_sentence") or "").strip()
                if orig and new and orig != new:
                    edited_sentences.append({"original": orig, "edited_sentence": new})
    except Exception as parse_err:
        logger.error(f"apply_leader_style JSON 파싱 실패: {parse_err} | raw[:200]={raw[:200]}")
        # 파싱 실패해도 사용자 흐름 유지 — 빈 결과로 안내
        return _success(
            "exception",
            "팀장 스타일 응답 파싱에 실패했습니다. 잠시 후 다시 시도해주세요.",
        )

    if not edited_sentences:
        # 바꿀 문장이 없음 — 이미 팀장 스타일에 부합한다는 안내
        return _success(
            "exception",
            "이 문서는 이미 팀장님 선호 스타일에 부합합니다. 변경할 문장이 없습니다.",
        )

    # final_edit 형식 — surgical 편집 흐름을 타도록 edited_sentences만 채움.
    # 백엔드 chatbot_service가 query 트리거를 감지하고 format_hints/pdf_style_hint를 추가 주입한다.
    return {
        "status": "success",
        "response_type": "final_edit",
        "data": {
            "final_response": "",  # 본문 전체 교체 안 함 (서식 보존을 위해)
            "removed_sentences": [],
            "edited_sentences": edited_sentences,
        },
    }
