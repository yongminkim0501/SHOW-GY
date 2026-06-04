"""dispatcher_agent 의 bind_tools 에 넘길 도구 카탈로그.

chat-first 정책: dispatcher LLM 이 자유 발화를 직접 응답하고, 도구는 *명시적 액션*에만 사용.
- 직접 응답: 요약/평가/약점/보완점/QA/일반 대화/안 맞는 문장 분석 (도구 없음)
- 도구 호출: 적용/팀장 정책 재작성/도메인 거절

2026-05-30: 룰베이스 LangGraph 흐름 (주제문→부정문→편집) 도구는 deprecated 로 분리.
이유: dispatcher 자유 대화가 동일 분석을 더 빠르고 자연스럽게 처리. 복귀하려면 deprecated/*.py
를 다시 옮기고 아래 TOOLS 리스트에 추가.
"""
from chatbot.agents.tools.reject_out_of_scope_tool import reject_out_of_scope_tool
from chatbot.agents.tools.apply_last_suggestion_tool import apply_last_suggestion_tool
from chatbot.agents.tools.apply_leader_style_tool import apply_leader_style_tool
from chatbot.agents.tools.apply_input_docs_tool import apply_input_docs_tool
from chatbot.agents.tools.diff_summary_tool import diff_summary_tool
from chatbot.agents.tools.qa_tool import qa_tool
from chatbot.agents.tools.restore_markdown_format_tool import restore_markdown_format_tool
from chatbot.agents.tools.external_search_tool import external_search_tool
from chatbot.agents.tools.undo_apply_tool import undo_apply_tool
from chatbot.agents.tools.evaluate_document_tool import evaluate_document_tool


TOOLS = [
    apply_last_suggestion_tool,
    apply_leader_style_tool,
    apply_input_docs_tool,
    diff_summary_tool,
    qa_tool,
    restore_markdown_format_tool,
    external_search_tool,
    undo_apply_tool,
    evaluate_document_tool,
    reject_out_of_scope_tool,
]


# 미사용 도구들도 모듈 로드는 유지 (회귀 시 빠른 복귀용). dispatcher 에는 안 넘김.
from chatbot.agents.tools.flex_document_tool import flex_document_tool  # noqa: F401
from chatbot.agents.tools.summary_tool import summary_tool  # noqa: F401

# Deprecated: 룰베이스 LangGraph 진입 도구 (주제문/부정문/편집)
from chatbot.agents.tools.deprecated.generate_topics_tool import generate_topics_tool  # noqa: F401
from chatbot.agents.tools.deprecated.find_negatives_tool import find_negatives_tool  # noqa: F401
from chatbot.agents.tools.deprecated.edit_negatives_tool import edit_negatives_tool  # noqa: F401
