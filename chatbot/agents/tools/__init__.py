"""dispatcher_agent 의 bind_tools 에 넘길 도구 카탈로그."""
from chatbot.agents.tools.reject_out_of_scope_tool import reject_out_of_scope_tool
from chatbot.agents.tools.flex_document_tool import flex_document_tool
from chatbot.agents.tools.apply_last_suggestion_tool import apply_last_suggestion_tool
from chatbot.agents.tools.qa_tool import qa_tool
from chatbot.agents.tools.summary_tool import summary_tool
from chatbot.agents.tools.apply_leader_style_tool import apply_leader_style_tool
from chatbot.agents.tools.generate_topics_tool import generate_topics_tool
from chatbot.agents.tools.find_negatives_tool import find_negatives_tool
from chatbot.agents.tools.edit_negatives_tool import edit_negatives_tool


TOOLS = [
    flex_document_tool,
    apply_last_suggestion_tool,
    qa_tool,
    summary_tool,
    apply_leader_style_tool,
    generate_topics_tool,
    find_negatives_tool,
    edit_negatives_tool,
    reject_out_of_scope_tool,
]
