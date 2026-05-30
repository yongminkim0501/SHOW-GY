"""dispatcher_agent 의 bind_tools 에 넘길 도구 카탈로그.

chat-first 정책: dispatcher LLM 이 자유 발화를 직접 응답하고, 도구는 *명시적 액션*에만 사용.
- 직접 응답: 요약/평가/약점/보완점/QA/일반 대화 (도구 없음)
- 도구 호출: 적용/주제문 추출/부정문/편집/팀장 스타일/도메인 거절
"""
from chatbot.agents.tools.reject_out_of_scope_tool import reject_out_of_scope_tool
from chatbot.agents.tools.apply_last_suggestion_tool import apply_last_suggestion_tool
from chatbot.agents.tools.apply_leader_style_tool import apply_leader_style_tool
from chatbot.agents.tools.generate_topics_tool import generate_topics_tool
from chatbot.agents.tools.find_negatives_tool import find_negatives_tool
from chatbot.agents.tools.edit_negatives_tool import edit_negatives_tool


TOOLS = [
    apply_last_suggestion_tool,
    apply_leader_style_tool,
    generate_topics_tool,
    find_negatives_tool,
    edit_negatives_tool,
    reject_out_of_scope_tool,
]


# 미사용 도구들도 모듈 로드는 유지 (회귀 시 빠른 복귀용). dispatcher 에는 안 넘김.
from chatbot.agents.tools.flex_document_tool import flex_document_tool  # noqa: F401
from chatbot.agents.tools.qa_tool import qa_tool  # noqa: F401
from chatbot.agents.tools.summary_tool import summary_tool  # noqa: F401
