"""
사용자 의도 분석 + 처리 계획 생성 노드.

dispatcher_agent 직전에 실행. light/fast model 한 번 호출해 사용자 발화의 의도를 분류하고
1-3단계 처리 plan 을 생성. 결과를 state.plan 에 저장 → dispatcher 가 system prompt 컨텍스트로 활용.

목적:
  - 의문형 vs 명령형 분기 정확도 ↑ (dispatcher 가 즉흥적으로 도구 호출하는 미스 감소)
  - 복합 요청 (한 발화에 여러 동작) 의 순서 제어
  - frontend step 카드 ("계획 수립 중") 로 사용자에게 사고 과정 노출

비용: LLM 1회 추가 (~0.5-1.5초). 응답 정확도 향상이 비용을 상회한다고 판단되면 유지.
"""
import logging
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableConfig

from chatbot.states.state import LangGraphState
from chatbot.config.model_router import get_chat_model
from chatbot.handlers.simple_handlers import _llm_text

logger = logging.getLogger(__name__)


_plan_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 SHOW-GY 문서 어시스턴트의 *계획 수립* 단계야.
사용자 발화를 받아서 *어떻게 처리할지* 매우 간결한 계획을 한국어로 출력해.

[출력 형식 — 엄격]
딱 다음 두 줄로만 출력. 다른 텍스트 금지.

의도: <간단한 한 문장 분류 — '의문형 제안 요청' / '명령형 적용' / '본문 분석/평가' / '본문 QA' / '외부 검색' / '첨부 적용' / '되돌리기' / '일반 대화' 중에서 가장 가까운 것>
계획: <1-3 단계, 콤마로 구분된 짧은 단계 나열 — 예: "본문 평가 → 강점/약점 항목별 정리", "첨부 문서 내용 추출 → 본문 양식에 맞춰 재작성">

[분류 기준]
- "있을까?", "할까?", "어떻게 ~할까", "추천/제안해줘", "검토만" → 의문형 제안 요청 (도구 호출 X, 자유 응답 후보 제시)
- "바꿔줘", "적용해줘", "재작성", "변환" → 명령형 적용 (해당 도구 호출)
- "평가", "약점/강점", "분석", "개선점" → 본문 분석/평가 (자유 응답 + 피드백 마커)
- "이 문서에 ~ 적혀있어?", "~ 어디 나와?" → 본문 QA (qa_tool 또는 자유 응답)
- "최근 동향", "관련 연구", "외부 사례" → 외부 검색 (external_search_tool)
- "이거로 바꿔", "첨부한 거로 교체" → 첨부 적용 (apply_input_docs_tool)
- "되돌려", "이전 상태로" → 되돌리기 (undo_apply_tool)
- 인사/감사/잡담 → 일반 대화

[예시]
사용자: 팀장님 스타일로 변경할 만한 사항 있을까?
의도: 의문형 제안 요청
계획: 본문을 팀장 스타일 관점으로 점검 → 변경 후보 3-5개를 자유 응답으로 제시 (적용 X — 사용자가 그 다음 '적용해줘' 하면 그때 apply)

사용자: 팀장 스타일로 다시 써줘
의도: 명령형 적용
계획: apply_leader_style_tool 호출 → 결과 본문에 통째 반영

사용자: 안녕
의도: 일반 대화
계획: 짧은 인사 응답
"""),
    ("human", "[사용자 발화]\n{query}\n\n[현재 본문 일부]\n{document_preview}\n\n[첨부 자료 유무]\n{input_docs_flag}\n\n위 발화에 대한 의도/계획을 출력해."),
])


async def plan_node(state: LangGraphState, config: RunnableConfig) -> dict:
    """light LLM 으로 사용자 의도 + 처리 계획 1-3단계 생성. 실패 시 빈 plan 으로 폴백."""
    query = (state.query or "").strip()
    if not query:
        return {"plan": ""}

    document_preview = (state.document or "")[:800]
    has_input_docs = bool((state.input_docs or "").strip())
    input_docs_flag = (
        f"있음 ({len((state.input_docs or '').strip())}자, kind={state.input_docs_kind or '미선택'})"
        if has_input_docs else "없음"
    )

    try:
        chain = _plan_prompt | get_chat_model("default_fast", temperature=0.0)
        resp = await chain.ainvoke(
            {
                "query": query[:600],
                "document_preview": document_preview or "(빈 본문)",
                "input_docs_flag": input_docs_flag,
            },
            config=config,
        )
        plan_text = _llm_text(resp).strip()
        if not plan_text:
            return {"plan": ""}
        logger.info(f"[PLAN] query={query[:50]!r} → {plan_text[:200]!r}")
        return {"plan": plan_text}
    except Exception as e:
        logger.warning(f"plan_node 실패 (빈 plan 으로 폴백): {e}")
        return {"plan": ""}
