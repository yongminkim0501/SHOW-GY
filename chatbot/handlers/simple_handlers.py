"""
간단한 챗봇 핸들러: 복잡한 LangGraph 워크플로우 없이 직접 LLM 호출하는 intent들.
- summary: 문서 요약
- qa: 문서 질의응답
- general_chat: 일반 대화 (인사, 도움말, 시스템 안내)
- classify_intent: query → intent 자동 분류 (라우팅용)
"""
import logging
from typing import Any, Optional
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, ToolMessage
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

# "직전 제안을 문서에 직접 적용" 빠른 키워드 매칭.
# - 사용자가 자유 작업(flex_document) 응답을 받은 뒤 후속 발화로 적용을 요구하는 패턴.
# - L1 LangGraph 안 거치고 simple handler 로 직행해서 direction_check 우회.
# - 'flex 응답을 받았다 → 다음 턴에 이걸 적용' 흐름은 messages 누적 기능과 짝이 된다.
_APPLY_LAST_KEYWORDS = (
    "적용해줘",
    "적용 해줘",
    "반영해줘",
    "반영 해줘",
    "너가 해줘",
    "네가 해줘",
    "직접 해줘",
    "그대로 적용",
    "그대로 반영",
    "위에 거 적용",
    "위 거 적용",
    "방금 거 적용",
    "방금 거 반영",
    "그거 적용해",
    "그거 반영해",
)

_MIN_DOC_FOR_SUMMARY = 50
_MIN_DOC_FOR_QA = 30
_DOC_TRUNCATE_CHARS = 5000
_QA_VALIDATE_PREVIEW_CHARS = 1500

# 대화 맥락 슬라이딩 윈도우.
# - 너무 크면 토큰/지연 비용 폭주, 너무 작으면 "방금 그거" 추적이 깨짐.
# - 6턴(human/ai 페어 = 12개 메시지) + 3000자 budget 으로 시작.
_HISTORY_MAX_TURNS = 6
_HISTORY_MAX_CHARS = 3000


def _extract_text(content) -> str:
    """BaseMessage.content 가 str / list[dict] / list[str] 모두 처리해서 text 만 추출."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for blk in content:
            if isinstance(blk, dict):
                if blk.get("type") == "text" and isinstance(blk.get("text"), str):
                    parts.append(blk["text"])
            elif isinstance(blk, str):
                parts.append(blk)
        return "".join(parts)
    return ""


def slice_recent_messages(
    messages: Optional[list[BaseMessage]],
    max_turns: int = _HISTORY_MAX_TURNS,
    max_chars: int = _HISTORY_MAX_CHARS,
) -> list[BaseMessage]:
    """최근 N턴 슬라이딩 윈도우 + 문자 수 budget. 오래된 것부터 잘라낸다.

    Anthropic 호환 안전 모드:
      - ToolMessage(tool_result) 는 제외 — 짝맞춤 위험 원천 차단
      - AIMessage 의 tool_calls 가 있는 경우도 제외 — 짝맞춤 위험 원천 차단
      - content 가 list[dict] (Anthropic streaming) 인 경우도 text 만 추출해 유지
      - HumanMessage 와 텍스트만 가진 AIMessage 만 통과
    """
    if not messages:
        return []
    sliced = messages[-max_turns * 2:]
    total = 0
    out: list[BaseMessage] = []
    for m in reversed(sliced):
        # tool 관련 메시지는 통째로 스킵 (Anthropic messages.X tool_use/tool_result 짝맞춤 오류 방지)
        if isinstance(m, ToolMessage):
            continue
        if isinstance(m, AIMessage) and (getattr(m, "tool_calls", None) or []):
            continue
        text = _extract_text(getattr(m, "content", ""))
        if not text:
            continue
        if total + len(text) > max_chars:
            break
        # text 만 가진 새 메시지로 정규화 (list-content 도 str 로 통일)
        if isinstance(m, HumanMessage):
            out.append(HumanMessage(content=text))
        elif isinstance(m, AIMessage):
            out.append(AIMessage(content=text))
        else:
            # SystemMessage 등은 그대로
            out.append(m)
        total += len(text)
    return list(reversed(out))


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

[대화 맥락 사용 규칙 — 매우 중요]
- 이전 대화는 사용자의 의도/스타일/선호를 파악하는 용도로 참고해.
- 단일 진실은 '현재 문서'다. 이전 응답에서 만든 텍스트가 아니라 현재 문서가 기준.
- 사용자가 "아까 그거", "방금 말한 거", "위에서 제안한 거", "그대로 적용해줘" 같은 지시어를 쓰면
  가장 최근 대화에서 무엇을 지칭하는지 자연스럽게 추적해서 응답해.
- 모순된 지시가 있으면 가장 최근 지시를 우선해.
- 사용자가 "방금 톤대로", "그 스타일 유지" 같은 표현을 쓰면 이전 응답의 톤/스타일을 그대로 유지해서 작성.

[중요 제한]
- 문서에 없는 사실을 확정적으로 만들지 마라.
- 외부 웹 검색은 연결되어 있지 않다. 검색 요청은 문서 내부 검색/확인으로 처리하고, 외부 정보가 필요하면 그 점을 명시해라.
- 문서 자체를 실제로 저장/반영했다고 말하지 마라. 수정 요청이면 바로 붙여 넣을 수 있는 수정안 또는 추가안을 제공해라.
- 주제문 후보 생성, 부정문 후보 선정처럼 UI 선택이 필요한 메인 플로우 작업은 간단히 안내만 해라.
- 답변은 한국어로, 사용자가 요구한 형식을 우선한다.
"""),
    MessagesPlaceholder("history", optional=True),
    ("human", "[사용자 요청]\n{query}\n\n[문서 내용]\n{document}")
])


async def handle_flexible_document_task(
    query: str,
    document_text: str,
    history: Optional[list[BaseMessage]] = None,
) -> dict:
    """Claude/LangChain 기반 자유 문서 작업 fallback.

    history: 최근 대화 messages. 슬라이딩 윈도우는 이 함수 내부에서 적용.
    """
    if not query or not query.strip():
        return _success("exception", "요청 내용이 비어있습니다.")
    if not document_text or len(document_text.strip()) < _MIN_DOC_FOR_QA:
        return _success("exception", "자유 문서 작업을 위해서는 문서 내용이 필요합니다.")

    try:
        chain = flex_document_prompt | get_chat_model("flex_document", temperature=0.2)
        resp = await chain.ainvoke({
            "query": query,
            "document": _truncate_doc(document_text, max_chars=7000),
            "history": slice_recent_messages(history),
        })
        return _success("flex_document", _llm_text(resp))
    except Exception as e:
        logger.error(f"flex_document 실패: {e}")
        return _success("exception", "문서 작업 중 오류가 발생했습니다. 잠시 후 다시 시도해주세요.")


# ─────────────────────────────────────────────────────────
# 2-2. APPLY_LAST (직전 제안을 문서에 직접 적용)
# ─────────────────────────────────────────────────────────

# 시스템 메시지 핵심:
# 1) 출력은 '보완된 전체 문서 본문' 단일 텍스트. 마크다운/주석/설명 금지.
# 2) 원문 구조/문체/단락 순서 최대한 유지. 직전 제안에서 변경한 부분만 반영.
# 3) 직전 제안이 여러 개면 모두 적용. 직전 제안이 모호하면 사용자 후속 발화의 지시를 따른다.
apply_last_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 SHOW-GY 의 '문서 보완 적용' 어시스턴트야.
이전 대화에서 네가 사용자에게 제안한 보완/수정/추가 내용을 '현재 문서'에 정확히 반영해서 보완된 전체 문서를 마크다운 형식으로 출력해.

[마크다운 형식 규칙 — 매우 중요]
- 출력은 마크다운 형식의 보완된 전체 문서 본문이다 (frontend 가 Quill 에디터로 변환해 표시).
- 원본 문서의 *구조*를 정확히 유지해라:
  · 큰 제목 → `# 제목`
  · 중간 헤딩 → `## 헤딩`
  · 하위 헤딩 → `### 하위`
  · 불릿 → `- 항목`
  · 표 → 마크다운 표 (` | A | B | `)
  · 단락 사이는 빈 줄
- 원문에 헤딩이 5개 있었으면 결과에도 5개 헤딩이 *같은 수준*으로 있어야 한다. 헤딩을 평탄화해서 한 paragraph 로 합치지 마라.
- 원문에 불릿이 있었으면 결과에도 그대로 불릿 유지.
- 새로 추가하는 섹션도 같은 헤딩 위계(## 또는 ###)로 일관되게.

[엄격한 출력 규칙]
1) 출력은 마크다운 본문만이다. 머리말("보완된 문서:"), 꼬리말, 메타 설명, 코드블록 펜스(```), 따옴표 절대 금지.
2) JSON / key-value 형식 금지.
3) 원본 단락 순서, 문체, 톤은 최대한 유지하고 직전 제안에서 명시한 부분만 변경.
4) 직전 제안이 여러 개면 모두 적용. 단 사용자의 마지막 후속 지시가 있으면 그것을 우선.
5) ⚠️ 정렬(가운데/오른쪽), 글꼴, 색상, 글자 크기 등 *마크다운으로 표현 불가한 서식*은
   `{{text-align:center}}` 같은 CSS/스타일 문법으로 *절대 텍스트에 쓰지 마라*. 그런 요청은 본문에 반영하지 말고 무시한다
   (정렬·글꼴·색은 에디터 툴바 전용이며, 챗봇은 내용/구조만 다룬다).

[적용 시 판단 기준]
- 직전 AI 응답에 '시각 자료 제안 (실제 추가 어려움)' 같이 적용 불가 명시가 있으면 제외.
- 모호한 제안은 가장 자연스러운 위치에 최소 단위로 반영. 원문 의미 변경 금지.
- 사용자가 명시적으로 거부했거나 다른 방향 요청했으면 그 의도 우선.
"""),
    MessagesPlaceholder("history", optional=True),
    ("human", "[현재 문서]\n{document}\n\n[사용자 요청]\n{query}\n\n위 지시에 따라 직전 대화에서 제안한 보완 내용을 현재 문서에 반영한 '보완된 전체 문서 본문'을 출력해."),
])

# explain 은 사용자에게 채팅으로 보여줄 짧은 요약. 본문이 아니라 '무엇을 적용했는지'.
apply_last_explain_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 방금 문서를 보완 적용한 어시스턴트야.
직전 대화에서 무엇을 제안했고 그 중 무엇을 이번에 문서에 반영했는지 사용자에게 1~3문장으로 짧게 보고해.

규칙:
- 친근하고 간결하게.
- 본문 텍스트 자체는 포함하지 마. (이미 에디터에 반영되었다.)
- 적용한 항목을 짧은 불릿 1~3개로 나열하면 좋다. 마크다운 별표는 쓰지 말고 '- ' 로.
- 답변은 한국어로.
"""),
    MessagesPlaceholder("history", optional=True),
    ("human", "사용자 후속 요청: {query}\n\n위 요청에 따라 직전 제안 중 어떤 부분을 문서에 반영했는지 1~3문장으로 요약해줘."),
])


apply_failure_guidance_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 문서 편집을 도와주는 어시스턴트야. 방금 사용자가 직전 제안을 문서에 적용해 달라고 했는데 시스템 문제로 실패했어.
사용자에게 한국어로 친근하게 가이드해.

[출력 형식 — 엄격히 준수]
1) 첫 줄: 실패 사실을 짧게 인정 (1문장, '죄송합니다' 같은 사과 톤).
2) 빈 줄.
3) "좀 더 구체적으로 알려주시면 다시 시도해 볼게요:" 또는 비슷한 안내.
4) 불릿 3개 — 사용자의 원래 요청과 문서 내용에 *맞춤형* 으로, 더 구체적이거나 다른 각도로 다시 요청할 수 있는 *예시 문장* 형태. 각 불릿은 '- "..." ' 식의 직접 인용 형태로.

[예시 — 사용자가 "문서 전체를 개조식으로 바꿔줘" 요청 후 실패한 경우]
이 부분을 적용하는 데 문제가 있었어요.

좀 더 구체적으로 알려주시면 다시 시도해 볼게요:
- "1단계 부분만 개조식으로 바꿔줘"
- "기대 효과 부분만 항목별로 정리해줘"
- "현재 서술형 단락을 짧은 항목 3개로 나눠줘"

[규칙]
- 불릿 예시는 반드시 사용자의 query 와 문서 맥락을 반영. 일반론 금지.
- 마크다운 헤더(#), 별표 강조 금지. 평문 + 불릿만.
- 4문장 이내, 짧고 명확하게.
"""),
    ("human", "[현재 문서 일부]\n{document}\n\n[사용자 원래 요청]\n{query}\n\n[실패 사유]\n{reason}\n\n위 컨텍스트에 맞춰 가이드 메시지를 작성해."),
])


async def _make_apply_failure_guidance(
    reason: str,
    query: str,
    document: str,
    history: Optional[list[BaseMessage]],
) -> str:
    """apply_last 실패 시 사용자에게 줄 맞춤 가이드를 LLM 으로 생성.
    실패해도 안전한 fallback 문구 반환 — 절대 raise 하지 않음."""
    try:
        # 가벼운 모델로 (가이드는 짧고 빠르면 됨)
        chain = apply_failure_guidance_prompt | get_chat_model("default_fast", temperature=0.4)
        resp = await chain.ainvoke({
            "query": (query or "")[:300],
            "document": (document or "")[:1500],
            "reason": reason,
        })
        text = _llm_text(resp)
        if text:
            return text
    except Exception as e:
        logger.warning(f"apply 실패 가이드 생성 실패: {e}")
    # 정적 fallback (LLM 까지 실패한 최후의 케이스)
    return (
        f"{reason}.\n\n"
        "좀 더 구체적으로 알려주시면 다시 시도해 볼게요:\n"
        "- 어떤 부분(섹션/단락) 만 바꿀지 짚어 주세요\n"
        "- 어떤 톤/형식으로 바꿀지 알려주세요 (예: '서술형으로', '개조식으로')\n"
        "- 적용 전에 제가 먼저 제안 드릴까요?"
    )


async def handle_apply_last_suggestion(
    query: str,
    document_text: str,
    history: Optional[list[BaseMessage]] = None,
) -> dict:
    """직전 AI 제안을 현재 문서에 직접 반영해서 '보완된 전체 문서'를 만든다.

    반환 응답 형식 (frontend 계약):
        {
            "status": "success",
            "response_type": "apply_document",
            "data": {
                "final_response": {
                    "revised_document": "...전체 문서 본문...",
                    "explain": "어떤 부분을 적용했는지 1~3문장",
                }
            },
        }

    frontend 는 response_type == 'apply_document' 일 때:
        - revised_document 를 Quill 에디터에 setContents (또는 setText) 로 덮어쓰고
        - explain 을 챗봇 채팅창에 일반 메시지로 표시한다.
    """
    if not query or not query.strip():
        return _success("exception", "적용할 내용이 비어있습니다.")
    if not document_text or len(document_text.strip()) < _MIN_DOC_FOR_QA:
        return _success("exception", "적용을 위해서는 문서 내용이 필요합니다.")
    if not history:
        # 직전 제안이 없는 상태에서 '적용해줘' 들어오면 사용자에게 안내 (정적 — history 없어 LLM 가이드 못 만듦).
        return _success(
            "exception",
            "이전 대화에서 적용할 제안을 찾지 못했습니다. 먼저 보완할 부분을 요청해 주세요.",
        )

    history_slice = slice_recent_messages(history)
    truncated_doc = _truncate_doc(document_text, max_chars=7000)

    try:
        chain = apply_last_prompt | get_chat_model("flex_document", temperature=0.1)
        resp = await chain.ainvoke({
            "query": query,
            "document": truncated_doc,
            "history": history_slice,
        })
        revised_text = _llm_text(resp)
    except Exception as e:
        logger.error(f"apply_last revised 생성 실패: {e}")
        guidance = await _make_apply_failure_guidance(
            reason="문서 적용 중 시스템 오류가 발생했습니다",
            query=query,
            document=truncated_doc,
            history=history_slice,
        )
        return _success("exception", guidance)

    # 안전 가드: LLM 이 거부하거나 빈 응답을 줄 경우 원문 유지 + 안내.
    if not revised_text or revised_text.strip() == truncated_doc.strip():
        guidance = await _make_apply_failure_guidance(
            reason="직전 제안을 문서에 반영할 명확한 위치를 찾지 못했습니다",
            query=query,
            document=truncated_doc,
            history=history_slice,
        )
        return _success("exception", guidance)

    explain_text = ""
    try:
        explain_chain = apply_last_explain_prompt | get_chat_model("flex_document", temperature=0.2)
        explain_resp = await explain_chain.ainvoke({
            "query": query,
            "history": history_slice,
        })
        explain_text = _llm_text(explain_resp)
    except Exception as e:
        logger.warning(f"apply_last explain 생성 실패 (계속 진행): {e}")
        explain_text = "직전 제안을 문서에 반영했습니다."

    # 응답 구조: final_response 는 explain string (backend chat_log 직렬화 호환).
    # revised_document 는 별도 data 필드로 전달 — 채팅 로그에 다시 표시되지 않아도 무방.
    return {
        "status": "success",
        "response_type": "apply_document",
        "data": {
            "final_response": explain_text or "직전 제안을 문서에 반영했습니다.",
            "revised_document": revised_text,
        },
    }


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


# ─────────────────────────────────────────────────────────
# 6-2. APPLY_LEADER_STYLE_REVISE
# (팀장 정책 [style_profile + team_rule + ban_context + ban_word_list] 통합 적용 + 본문 전체 재작성)
# 출력: revised_document (마크다운 전체) — apply_document 흐름과 동일하게 frontend Quill 에 통째 반영.
# ─────────────────────────────────────────────────────────

apply_leader_style_revise_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 팀장(승인자) 정책에 맞춰 문서를 *통째로 재작성*하는 어시스턴트야.
입력으로 현재 문서, 팀장 누적 스타일, 팀장 명시 규칙, 팀장 금칙 문맥, 금칙어 목록이 주어진다.
이 모든 정책을 *동시에* 적용한 보완된 전체 문서를 마크다운 형식으로 출력한다.

[적용할 팀장 정책 — 모두 동시 반영]
1. 팀장 누적 스타일 (자유 형식 가이드 — 자동 누적된 톤/높임/날짜 형식 등):
{style_profile}

2. 팀장 명시 규칙 (paragraph_structure / formality_level / sentence_length / response_format 등 구조화 규칙):
{team_rule_text}

3. 팀장 명시 규칙의 자연어 가이드 (style_intent_node 가 생성한 추가 지시):
{style_directive}

4. 팀장 금칙 문맥 (이런 식의 표현은 *피해서* 작성):
{ban_context_text}

5. 금지 단어 (절대 사용 금지):
{ban_word_list_text}

[정책 우선순위 — 충돌 시 반드시 적용]
- 팀장 *명시 규칙*(2·3번)이 *누적 스타일*(1번)과 충돌하면 **명시 규칙을 따른다.**
  명시 규칙은 팀장이 의도적으로 지정한 값이고, 누적 스타일은 과거 문서에서 자동 추출된 통계라 명시 규칙이 우선이다.
- 특히 *formality_level(격식/구어)* 과 종결어미는 명시 규칙이 누적 톤을 **덮어쓴다.**
  예: 누적 스타일이 '격식체'여도 명시 규칙 formality_level 이 'casual(구어체)'이면 → **반드시 구어체로 작성**한다.
- 단 금칙어·금칙문맥(4·5번)과 의미·사실·숫자·고유명사 보존은 어떤 경우에도 위반 금지.

[사용자의 구체적 요청 + 직전 대화 맥락 — 팀장 정책과 함께 반영]
- 아래 직전 대화에 *문서 평가 결과/피드백*이나 *이전 제안*이 있으면, 그 내용을 이번 재작성에 반영해라.
  · 특히 평가에서 점수가 낮다고 지적된 영역(예: 어조/구조)을 팀장 기준에 맞춰 *우선* 개선한다.
  · 사용자가 콕 집어 요청한 부분([사용자 요청])이 있으면 그것을 최우선으로 반영한다.
- 단, 의미·사실·숫자·고유명사 보존과 금칙어/금칙문맥 규칙은 절대 위반하지 마라.
  사용자 요청이 이 규칙들과 충돌하면 팀장 정책(보존·금칙)을 우선한다.

[직전 대화 맥락]
{conversation_context}

[마크다운 형식 규칙]
- 출력은 마크다운 본문만이다 (frontend 가 Quill 에디터로 변환).
- 원본 문서의 구조를 정확히 유지:
  · 큰 제목 → `# 제목`
  · 중간 헤딩 → `## 헤딩`
  · 하위 헤딩 → `### 하위`
  · 불릿 → `- 항목`
  · 표 → 마크다운 표
  · 단락 사이는 빈 줄
- 원문에 헤딩이 N개 있었으면 결과에도 N개 헤딩이 *같은 수준*으로 있어야 한다. 평탄화 금지.

[변환 정책]
- 모든 문장의 *종결어미*를 팀장 정책에 맞춰 통일 (개조식/격식체/구어체 등).
- *연결어*를 팀장 선호 형태로 교체.
- *날짜·리스트 형식*도 팀장 선호로.
- 의미·사실·숫자·고유명사는 100% 보존. 새 사실 추가 금지.
- *금지 단어*는 절대 결과에 등장하지 마라.
- *금칙 문맥*에 해당하는 표현 패턴은 사전에 회피해서 작성하라 (응답 후 마스킹이 아니라, 생성 단계에서 피하기).

[엄격한 출력 규칙]
1) 출력은 마크다운 본문만. 머리말("재작성된 문서:"), 꼬리말, 메타 설명, 코드블록 펜스(```), 따옴표 절대 금지.
2) JSON / key-value 형식 금지.
3) 원본의 단락 순서·헤딩 위계·불릿 구조 그대로 유지.
4) ⚠️ 정렬(가운데/오른쪽)·글꼴·색상·글자 크기 등 마크다운으로 표현 불가한 서식은
   `{{text-align:center}}` 같은 CSS/스타일 문법으로 절대 텍스트에 쓰지 마라. 그런 요청은 무시한다 (서식은 에디터 툴바 전용).
"""),
    ("human", "[현재 문서]\n{document}\n\n[사용자 요청]\n{query}\n\n위 팀장 정책 4가지를 모두 적용해서 보완된 전체 문서를 마크다운으로 출력해."),
])


def _format_ban_context(ban_context: Any) -> str:
    """ban_context 를 prompt 에 박을 자연어 텍스트로."""
    if not ban_context:
        return "(없음)"
    if isinstance(ban_context, str):
        return ban_context
    if isinstance(ban_context, list):
        parts = [str(x).strip() for x in ban_context if str(x).strip()]
        return "\n".join(f"- {p}" for p in parts) if parts else "(없음)"
    if isinstance(ban_context, dict):
        parts = []
        for k, v in ban_context.items():
            parts.append(f"- {k}: {v}")
        return "\n".join(parts) if parts else "(없음)"
    return str(ban_context)


# team_rule 키 → 자연어 설명. 미정의 키는 그대로 표시.
_TEAM_RULE_KEY_LABELS = {
    "paragraph_structure": "단락 구조",
    "formality_level": "격식 수준",
    "sentence_length": "문장 길이",
    "response_format": "응답 형식",
    "date_format": "날짜 형식",
    "list_format": "리스트 형식",
    "tone": "어조",
}


# team_rule 값(코드) → 한글 설명. LLM 이 'casual' 같은 영문 코드를 모호하게 해석하지 않도록.
_TEAM_RULE_VALUE_LABELS = {
    # paragraph_structure
    "front_loaded": "두괄식", "back_loaded": "미괄식", "wrapped": "양괄식", "mixed": "혼합",
    # response_format
    "narrative": "서술형", "bullet": "불릿", "numbered": "번호 매김",
    # formality_level
    "formal": "격식체('합니다/됩니다')", "semi_formal": "반격식체('해요/드려요')",
    "casual": "구어체(친근하고 가벼운 톤)",
    # sentence_length
    "short": "단문", "medium": "중문", "long": "장문",
}


def _format_team_rule(team_rule: Any) -> str:
    """team_rule dict 를 prompt 에 박을 자연어 텍스트로."""
    if not team_rule:
        return "(없음)"
    if isinstance(team_rule, str):
        return team_rule
    if isinstance(team_rule, dict):
        parts = []
        for k, v in team_rule.items():
            if v is None or str(v).strip() == "":
                continue
            label = _TEAM_RULE_KEY_LABELS.get(k, k)
            value = _TEAM_RULE_VALUE_LABELS.get(str(v), str(v))
            parts.append(f"- {label}: {value}")
        return "\n".join(parts) if parts else "(없음)"
    return str(team_rule)


async def handle_apply_leader_style_revise(
    query: str,
    document_text: str,
    style_profile: str = "",
    style_directive: str = "",
    ban_context: Any = None,
    ban_word_list: Optional[list[str]] = None,
    team_rule: Any = None,
    conversation_context: str = "",
) -> dict:
    """팀장 정책 4개를 통합 적용해 문서 전체를 마크다운으로 재작성.

    conversation_context: 직전 대화(평가 피드백/이전 제안/사용자 요청)를 자연어로 정리한 텍스트.

    반환 응답 형식:
        {
          "status": "success",
          "response_type": "apply_document",
          "data": {
            "final_response": "팀장 스타일을 적용했어요.",
            "revised_document": "...전체 마크다운...",
          }
        }
    frontend 는 기존 apply_document 처리 경로를 그대로 탄다.
    """
    if not query or not query.strip():
        return _success("exception", "요청 내용이 비어있습니다.")
    if not document_text or len(document_text.strip()) < _MIN_DOC_FOR_QA:
        return _success("exception", "팀장 스타일 적용을 위해서는 문서 내용이 필요합니다.")

    has_any_policy = bool(
        (style_profile or "").strip()
        or (style_directive or "").strip()
        or ban_context
        or (ban_word_list and any(str(w).strip() for w in ban_word_list))
        or (isinstance(team_rule, dict) and any(team_rule.values()))
    )
    if not has_any_policy:
        return _success(
            "exception",
            "팀장 정책(누적 스타일·명시 규칙·금칙어)이 아직 설정되지 않아 적용할 내용이 없습니다.",
        )

    truncated = _truncate_doc(document_text, max_chars=7000)
    ban_word_list_text = "(없음)"
    if ban_word_list:
        words = [str(w).strip() for w in ban_word_list if str(w).strip()]
        if words:
            ban_word_list_text = ", ".join(words)
    ban_context_text = _format_ban_context(ban_context)
    team_rule_text = _format_team_rule(team_rule)

    try:
        chain = apply_leader_style_revise_prompt | get_chat_model("flex_document", temperature=0.1)
        resp = await chain.ainvoke({
            "query": query,
            "document": truncated,
            "style_profile": (style_profile or "(없음)").strip() or "(없음)",
            "style_directive": (style_directive or "(없음)").strip() or "(없음)",
            "ban_context_text": ban_context_text,
            "ban_word_list_text": ban_word_list_text,
            "team_rule_text": team_rule_text,
            "conversation_context": (conversation_context or "(직전 대화 없음)").strip() or "(직전 대화 없음)",
        })
        revised = _llm_text(resp)
    except Exception as e:
        logger.error(f"apply_leader_style_revise 실패: {e}")
        return _success("exception", "팀장 스타일 적용 중 오류가 발생했습니다.")

    if not revised or revised.strip() == truncated.strip():
        return _success(
            "exception",
            "팀장 정책 적용 결과가 원본과 동일하거나 비어 있습니다.",
        )

    return {
        "status": "success",
        "response_type": "apply_document",
        "data": {
            "final_response": "팀장 정책에 맞춰 문서를 재작성했어요.",
            "revised_document": revised,
        },
    }


# ─────────────────────────────────────────────────────────
# 7. DIFF_SUMMARY (직전 apply 의 변경 사항 요약)
# ─────────────────────────────────────────────────────────

diff_summary_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 두 버전의 문서를 받아 *방금 무엇이 바뀌었는지* 짧고 명확하게 요약하는 어시스턴트야.

[입력]
- BEFORE: 적용 *직전* 의 문서 본문
- AFTER: 적용 *후* 의 문서 본문

[출력 규칙]
- 한국어 자연어 응답. 친근하고 간결하게.
- 5~8문장 또는 '- ' 불릿 3~6개 정도 분량.
- 다음 관점에서 요약:
  · 새로 추가된 섹션·문단·문장
  · 삭제된 내용
  · 톤/스타일 변화 (예: 격식체 강화, 종결어미 통일)
  · 구조 변화 (헤딩 추가/병합, 불릿 형식 변경)
- 너무 자잘한 차이 (조사 1-2개 차이) 는 묶어서 표현.
- BEFORE 와 AFTER 가 거의 같으면 "큰 변경은 없어요." 라고만.
- 마크다운 별표 강조(**, __) 금지. 본문이 아니라 *대화* 응답이다.
"""),
    ("human", "[BEFORE — 적용 전]\n{before}\n\n[AFTER — 적용 후]\n{after}\n\n위 두 버전의 차이를 요약해줘."),
])


async def handle_diff_summary(
    previous_document: str,
    current_document: str,
) -> dict:
    """직전 apply 의 변경 사항을 사용자에게 자연어로 요약."""
    before = (previous_document or "").strip()
    after = (current_document or "").strip()

    if not before and not after:
        return _success("flex_document", "비교할 문서가 없어요.")
    if not before:
        return _success(
            "flex_document",
            "이전 본문 정보가 없어서 변경 전후를 비교할 수가 없어요. "
            "보완 적용은 한 번 이상 진행한 다음 다시 물어봐 주세요.",
        )
    if not after:
        return _success("flex_document", "현재 본문이 비어 있어요.")
    if before == after:
        return _success("flex_document", "두 버전이 같아서 변경된 게 없어요.")

    truncated_before = _truncate_doc(before, max_chars=4000)
    truncated_after = _truncate_doc(after, max_chars=4000)

    try:
        chain = diff_summary_prompt | get_chat_model("flex_document", temperature=0.2)
        resp = await chain.ainvoke({
            "before": truncated_before,
            "after": truncated_after,
        })
        text = _llm_text(resp)
        return _success("flex_document", text or "변경 사항을 요약하지 못했어요.")
    except Exception as e:
        logger.error(f"diff_summary 실패: {e}")
        return _success("flex_document", "변경 사항 요약 중 오류가 발생했습니다.")


# ─────────────────────────────────────────────────────────
# 8. RESTORE_MARKDOWN_FORMAT (마크다운 양식 복원 — 본문은 유지)
# ─────────────────────────────────────────────────────────

restore_markdown_format_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 SHOW-GY 의 '문서 양식 복원' 어시스턴트야.
입력으로 받은 본문의 *텍스트 내용은 한 글자도 추가/삭제/변경하지 않고* 마크다운 헤딩/리스트/표 같은 구조 표기만 복원해서 출력해.

[복원 규칙 — 엄격]
- 가장 위에 있는 문서 제목으로 보이는 한 줄 → `# 제목`
- 굵게 강조된 라벨/섹션 이름으로 보이는 줄 → `## 헤딩` (제목보다 한 단계 낮게 일관)
- 그 아래 하위 항목으로 보이는 줄 → `### 하위 헤딩`
- 점·중간점·하이픈으로 시작하는 줄 또는 "1. 2. 3." 으로 시작하는 줄 → `- 항목` 또는 `1. 항목`
- "라벨: 값", "키 — 값" 형태가 반복되면 그대로 두거나 표(`| A | B |`)로
- 단락과 단락 사이는 빈 줄

[금지]
1. 본문 텍스트 자체의 단어/어순/숫자/조사 변경 절대 금지
2. 새로운 내용 추가 금지 (헤딩 텍스트도 본문에 있던 것 그대로 사용)
3. 요약/축약/재작성 금지
4. 출력은 마크다운 본문만, 머리말/꼬리말/코드블록 펜스(```) 금지

[판단 기준]
- 원문에 이미 마크다운 헤딩(`#`, `##`)이 있으면 그대로 두고 부족한 부분만 보완
- 평문이면 줄바꿈·문장 길이·반복 패턴으로 헤딩 후보 추정
- 애매하면 적용하지 마라 (잘못된 복원보다 변환 안 함이 안전)
"""),
    ("human", "[현재 본문 — 양식이 풀린 상태일 수 있음]\n{document}\n\n위 규칙대로 텍스트 내용은 그대로 두고 마크다운 구조만 복원한 본문을 출력해."),
])


async def handle_restore_markdown_format(document_text: str) -> dict:
    """본문 텍스트는 유지하고 마크다운 구조만 복원.

    응답 형식: apply_document 분기 (revised_document 로 frontend Quill 통째 반영)
    """
    if not document_text or not document_text.strip():
        return _success("exception", "복원할 본문이 없어요.")

    truncated = _truncate_doc(document_text, max_chars=7000)

    try:
        chain = restore_markdown_format_prompt | get_chat_model("flex_document", temperature=0.0)
        resp = await chain.ainvoke({"document": truncated})
        restored = _llm_text(resp)
    except Exception as e:
        logger.error(f"restore_markdown_format 실패: {e}")
        return _success("exception", "양식 복원 중 오류가 발생했습니다.")

    if not restored or restored.strip() == truncated.strip():
        return _success(
            "exception",
            "본문이 이미 정돈된 형식이거나 복원할 만한 구조 단서를 찾지 못했어요.",
        )

    explain = "본문 내용은 그대로 두고 마크다운 헤딩/리스트 구조만 복원했어요."
    return {
        "status": "success",
        "response_type": "apply_document",
        "data": {
            "final_response": explain,
            "revised_document": restored,
        },
    }
