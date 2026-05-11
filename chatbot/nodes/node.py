from langchain_core.runnables import RunnableConfig
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI

from chatbot.prompts.prompt import decision_prompt, exception_handler_prompt
from chatbot.states.state import RouteDecision, LangGraphState
from chatbot.prompts.prompt import decision_prompt, html_response_template
from chatbot.states.state import LangGraphState
from chatbot.config.model_router import get_chat_model
from schemas.schema import CheckBanListResponse
from chatbot.langchain_service.tools import first_start_call, check_ban_list, summarize_query_to_title

from chatbot.langchain_service.tools import using_tools
from chatbot.prompts.prompt import html_response_template
from chatbot.langchain_service.repos.redis_common_repo import load_image_payload_map, restore_base64_images_in_html

async def dispatcher_node(state: LangGraphState):
    # 주제문/부정문/편집/예외 처리 후 dispatcher로 돌아온 경우: 이미 response_type이 있으므로
    # LLM 호출·덮어쓰기 하지 않음. 그대로 두면 라우터가 RESPONSE로 보냄.
    rt = state.get("response_type", "") if isinstance(state, dict) else getattr(state, "response_type", "")
    if rt:
        return {}

    user_action = (state.get("action", "") if isinstance(state, dict) else getattr(state, "action", "")) or ""
    user_query = (state.get("query", "") if isinstance(state, dict) else getattr(state, "query", "")) or ""

    # 사용자가 이미 주제/부정문/편집을 선택한 경우(action 설정됨): LLM 호출하지 않고 그대로 두면 라우터가 action으로 분기
    if user_action.strip() in ("negative_selection", "edit_document"):
        return {}

    # 첫 요청(action 비어 있음)이면 항상 MAIN_TOPIC으로 보내서 주제문 5개 먼저 생성
    if not user_action.strip():
        update_data = {
            "classification": "MAIN_TOPIC",
            "action": "",
            "response_type": ""
        }
        return update_data

    prompt = decision_prompt
    chain = prompt | get_chat_model("decision")

    response = await chain.ainvoke({
        "current_action": user_action,
        "user_query": user_query
    })

    response_text = response.content if hasattr(response, "content") else str(response)
    response_text = response_text.strip().upper()

    update_data = {
        "classification": response_text,
        "action": "",
        "response_type": ""
    }
    return update_data

async def light_weight_llm_node(state: LangGraphState, config: RunnableConfig):
    redis_client = config["configurable"].get("redis_client")
    thread_id = config["configurable"].get("thread_id", "")

    # 3. 내부 툴 호출 시 await 추가
    # doc_id는 thread_id를 사용하여 고유 키 생성. 첫 요청 시 last_hash는 "".
    last_hash, redis_approach_key = await first_start_call(
        last_hash=state.last_hash or "",
        doc_id=thread_id,
        document=state.html_list,
        redis_client=redis_client,
    )
    update_data = { # Redis/State 호환성을 위해 None 대신  # 기존 필드 값 변경
        "last_hash": last_hash,
        "redis_original_key": redis_approach_key,  # 새 필드 값 추가
    }
    return update_data

def _extract_html_from_llm_response(content: str) -> str:
    """LLM 응답에서 ```html ... ``` 블록 또는 <html>~</html> 구간 추출."""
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


async def response_node(state: LangGraphState, config: RunnableConfig):
    """
    response_type별로 이미 채워진 state를 그대로 넘기거나,
    final_edit인 경우에만 RAG+LLM으로 Quill 호환 HTML을 생성해 state에 반영.
    """
    generated_title = ""
    if state.is_session_init == False and state.action != "exception":
        generated_title = await summarize_query_to_title(query=state.query)
        is_session = True


    response_type = getattr(state, "response_type", "") or (state.get("response_type") if isinstance(state, dict) else "")

    # final_edit가 아니면 이미 이전 노드에서 final_response/final_edit_response가 설정됨 → 패스스루
    if response_type != "final_edit":
        res_content = state.get("final_response") if isinstance(state, dict) else getattr(state, "final_response", "")
        return{
            "ai_generated_title": generated_title,
            "messages": [AIMessage(content=f"결과를 생성했습니다: {str(res_content)}")]
        }

    # final_edit: 수정 목록을 바탕으로 Quill 프로토콜 RAG + LLM으로 최종 HTML 생성
    final_edit_data = getattr(state, "final_response", None) or getattr(state, "final_edit_response", None)
    if isinstance(state, dict):
        final_edit_data = final_edit_data or state.get("final_edit_response") or state.get("final_response")
    user_query = getattr(state, "query", "") or (state.get("query") if isinstance(state, dict) else "")

    try:
        from chatbot.langchain_service.tools.response_tool import get_retrieved_elements

        docs = await get_retrieved_elements.ainvoke(user_query or "Quill HTML 문서 구조")
        retrieved_str = "\n".join(getattr(d, "page_content", str(d)) for d in (docs or [])) if docs else ""

        system_msg = html_response_template.format(
            retrieved_elements=retrieved_str or "(검색된 태그 없음)",
            user_query=user_query or "수정된 문장을 반영한 HTML 문서 작성",
        )
        edit_list_str = str(final_edit_data) if final_edit_data is not None else ""
        human_msg = f"수정된 문장 목록:\n{edit_list_str}\n\n위 수정 사항을 반영하여 Quill 호환 HTML 문서를 작성해주세요."

        # 팀장 스타일 의도가 감지됐으면 human_msg 앞에 style_directive prepend
        from chatbot.nodes.rule_node import apply_style_directive
        style_directive = getattr(state, "style_directive", "") or ""
        human_msg = apply_style_directive(human_msg, style_directive)

        prompt = ChatPromptTemplate.from_messages([
            ("system", system_msg),
            ("human", "{input}"),
        ])
        llm = get_chat_model("html_render")
        chain = prompt | llm
        result = await chain.ainvoke({"input": human_msg})
        content = result.content if hasattr(result, "content") else str(result)
        html = _extract_html_from_llm_response(content)

        if html:
            # 분리되었던 Base64 이미지를 다시 결합 (Restoration)
            redis_client = config["configurable"].get("redis_client")
            redis_key = getattr(state, "redis_original_key", None) or (state.get("redis_original_key") if isinstance(state, dict) else None)
            
            if redis_client and redis_key:
                image_map = await load_image_payload_map(redis_key, redis_client)
                html = restore_base64_images_in_html(html, image_map)

            return {
                "ai_generated_title": generated_title,
                "final_response": html,
                "final_edit_response": html,
                "messages": [AIMessage(content="요청하신 수정을 반영하여 HTML 문서를 새로 작성했습니다.")],
            }
    except Exception:
        pass  # RAG/LLM 실패 시 기존 편집 목록 유지

    return {
        "ai_generated_title": generated_title,
        "messages": [AIMessage(content="죄송합니다. 응답 생성 중 오류가 발생했습니다.")],
    } # AI의 생성 응답을 완성된 형태로 직렬화 하지 않았기 때문에 코드 수정 필요 -> Redis 대화 저장 때문에 임시로 설정


def exception_node(state: LangGraphState, config = RunnableConfig):
    import json
    import logging
    from chatbot.nodes.rule_node import apply_style_directive
    _logger = logging.getLogger(__name__)
    _logger.info("예외 처리 노드 진입: 사용자 의도 재분석 중...")
    query = state.query

    # 팀장 스타일 의도가 감지됐으면 input에 style_directive를 prepend
    style_directive = getattr(state, "style_directive", "") or ""
    user_input = apply_style_directive(query, style_directive)

    # 예외 처리 프롬프트 실행
    chain = exception_handler_prompt | get_chat_model("exception")
    history = getattr(state, "history", "이전 대화 없음")

    # LLM 호출 자체 실패 → GENERAL fallback
    try:
        response = chain.invoke({"input": user_input, "history": history})
        raw = getattr(response, "content", "") or ""
    except Exception as e:
        _logger.error(f"[exception_node] LLM 호출 실패: {type(e).__name__}: {e}")
        return {
            "exception_next_action": "GENERAL",
            "final_response": "죄송합니다. 일시적인 오류로 요청을 처리하지 못했습니다.",
        }

    # JSON 파싱 실패 → GENERAL fallback (raw 텍스트를 reply로 활용)
    try:
        result = json.loads(raw)
        action = result.get("action", "GENERAL")
        reply = result.get("reply")
    except (json.JSONDecodeError, TypeError) as e:
        _logger.warning(
            f"[exception_node] JSON 파싱 실패, raw 응답을 GENERAL로 처리: {e}"
        )
        action = "GENERAL"
        reply = raw.strip() or "죄송합니다. 응답을 이해하지 못했습니다."

    _logger.info(f"Exception 판단 결과: {action}")

    return {
        "exception_next_action": action,
        "final_response": reply if action == "GENERAL" else None,
    }


async def heavy_weight_llm_node(state: LangGraphState, config: RunnableConfig):
    """예외 후 EDIT 재시도 경로 — heavy LLM 본 구현이 도입되기 전까지는
    사용자에게 graceful한 안내 메시지로 대체한다 (빈 응답 방지)."""
    import logging
    logging.getLogger(__name__).warning(
        "[heavy_weight_llm_node] 본 구현 대기 — fallback 응답 반환"
    )
    return {
        "final_response": (
            "요청하신 추가 편집 작업은 현재 준비 중입니다. "
            "잠시 후 다시 시도하거나 다른 방식으로 요청해 주세요."
        ),
    }