from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableConfig

from chatbot.config.model_router import get_chat_model
from chatbot.langchain_service.repos.redis_common_repo import (
    load_image_payload_map,
    restore_base64_images_in_html,
)
from chatbot.langchain_service.tools import first_start_call, summarize_query_to_title
from chatbot.prompts.prompt import decision_prompt, html_response_template
from chatbot.states.state import LangGraphState


async def dispatcher_node(state: LangGraphState):
    # 이미 응답이 만들어진 상태라면 추가 분기 없이 그대로 response 노드로 보낸다.
    response_type = (
        state.get("response_type", "")
        if isinstance(state, dict)
        else getattr(state, "response_type", "")
    )
    if response_type:
        return {}

    user_action = (
        state.get("action", "")
        if isinstance(state, dict)
        else getattr(state, "action", "")
    ) or ""
    user_query = (
        state.get("query", "")
        if isinstance(state, dict)
        else getattr(state, "query", "")
    ) or ""

    # 선택 후 재진입한 경우는 action 기준으로 그대로 라우팅한다.
    if user_action.strip() in ("negative_selection", "edit_document"):
        return {}

    # 첫 입력은 항상 주제문 생성부터 시작한다.
    if not user_action.strip():
        return {
            "classification": "MAIN_TOPIC",
            "action": "",
            "response_type": "",
        }

    chain = decision_prompt | get_chat_model("decision")
    response = await chain.ainvoke(
        {
            "current_action": user_action,
            "user_query": user_query,
        }
    )

    response_text = response.content if hasattr(response, "content") else str(response)
    return {
        "classification": response_text.strip().upper(),
        "action": "",
        "response_type": "",
    }


async def light_weight_llm_node(state: LangGraphState, config: RunnableConfig):
    redis_client = config["configurable"].get("redis_client")
    thread_id = config["configurable"].get("thread_id", "")

    last_hash, redis_key = await first_start_call(
        last_hash=state.last_hash or "",
        doc_id=thread_id,
        document=state.html_list,
        redis_client=redis_client,
    )

    return {
        "last_hash": last_hash,
        "redis_original_key": redis_key,
    }


def _extract_html_from_llm_response(content: str) -> str:
    content = (content or "").strip()
    if "```html" in content:
        start = content.find("```html") + len("```html")
        end = content.find("```", start)
        if end != -1:
            return content[start:end].strip()
    if "<html" in content:
        start = content.find("<html")
        end = content.rfind("</html>") + len("</html>") if "</html>" in content else len(content)
        return content[start:end].strip()
    return content


def _looks_like_html_document(content) -> bool:
    if not isinstance(content, str):
        return False

    lowered = content.strip().lower()
    if not lowered:
        return False

    html_markers = (
        "<html",
        "<body",
        "<div",
        "<p",
        "<span",
        "<ul",
        "<ol",
        "<li",
        "<br",
        "<h1",
        "<h2",
        "<h3",
    )
    return any(marker in lowered for marker in html_markers)


async def response_node(state: LangGraphState, config: RunnableConfig):
    """
    final_edit가 아닌 경우는 기존 state의 결과를 그대로 사용하고,
    final_edit인 경우에만 최종 HTML 문서를 재생성한다.
    """
    generated_title = ""
    is_session_init = (
        state.get("is_session_init", False)
        if isinstance(state, dict)
        else getattr(state, "is_session_init", False)
    )
    title_query = (
        state.get("query", "")
        if isinstance(state, dict)
        else getattr(state, "query", "")
    )
    action = (
        state.get("action", "")
        if isinstance(state, dict)
        else getattr(state, "action", "")
    )
    if not is_session_init and action != "exception":
        try:
            generated_title = await summarize_query_to_title(query=title_query)
        except Exception:
            generated_title = ""

    response_type = (
        state.get("response_type", "")
        if isinstance(state, dict)
        else getattr(state, "response_type", "")
    ) or ""

    if response_type != "final_edit":
        result_content = (
            state.get("final_response", "")
            if isinstance(state, dict)
            else getattr(state, "final_response", "")
        )
        return {
            "ai_generated_title": generated_title,
            "messages": [AIMessage(content=f"결과를 생성했습니다: {str(result_content)}")],
        }

    final_edit_data = (
        state.get("final_edit_response") or state.get("final_response")
        if isinstance(state, dict)
        else getattr(state, "final_edit_response", None) or getattr(state, "final_response", None)
    )
    user_query = (
        state.get("query", "")
        if isinstance(state, dict)
        else getattr(state, "query", "")
    ) or ""

    if _looks_like_html_document(final_edit_data):
        html = final_edit_data.strip()
        redis_client = config["configurable"].get("redis_client")
        redis_key = (
            state.get("redis_original_key")
            if isinstance(state, dict)
            else getattr(state, "redis_original_key", None)
        )
        if redis_client and redis_key:
            image_map = await load_image_payload_map(redis_key, redis_client)
            html = restore_base64_images_in_html(html, image_map)

        return {
            "ai_generated_title": generated_title,
            "final_response": html,
            "final_edit_response": html,
            "messages": [
                AIMessage(content="요청하신 수정을 반영한 HTML 문서를 반환했습니다.")
            ],
        }

    try:
        from chatbot.langchain_service.tools.response_tool import get_retrieved_elements

        docs = await get_retrieved_elements.ainvoke(user_query or "Quill HTML 문서 구조")
        retrieved_str = "\n".join(
            getattr(doc, "page_content", str(doc))
            for doc in (docs or [])
        ) if docs else ""

        system_msg = html_response_template.format(
            retrieved_elements=retrieved_str or "(검색된 태그 없음)",
            user_query=user_query or "수정된 문장을 반영한 HTML 문서 작성",
        )
        human_msg = (
            f"수정된 문장 목록:\n{final_edit_data}\n\n"
            "위 수정 사항을 반영하여 Quill 호환 HTML 문서를 작성해주세요."
        )

        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", system_msg),
                ("human", "{input}"),
            ]
        )
        llm = get_chat_model("html_render")
        chain = prompt | llm
        result = await chain.ainvoke({"input": human_msg})
        content = result.content if hasattr(result, "content") else str(result)
        html = _extract_html_from_llm_response(content)

        if html:
            redis_client = config["configurable"].get("redis_client")
            redis_key = (
                state.get("redis_original_key")
                if isinstance(state, dict)
                else getattr(state, "redis_original_key", None)
            )
            if redis_client and redis_key:
                image_map = await load_image_payload_map(redis_key, redis_client)
                html = restore_base64_images_in_html(html, image_map)

            return {
                "ai_generated_title": generated_title,
                "final_response": html,
                "final_edit_response": html,
                "messages": [
                    AIMessage(content="요청하신 수정을 반영하여 HTML 문서를 새로 작성했습니다.")
                ],
            }
    except Exception:
        pass

    return {
        "ai_generated_title": generated_title,
        "messages": [AIMessage(content="죄송합니다. 응답 생성 중 오류가 발생했습니다.")],
    }
