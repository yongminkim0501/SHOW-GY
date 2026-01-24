from core.exceptions import ActionError
from schemas.schema import ChatRequest, LLMResponse
from chatbot.workflows.workflow import app as langgraph_app

async def first_action(request, config):
    initial_state = {
        "data": request.document,
        "query": request.query,
        "error_occurred": False  # 플래그 초기화
    }
    final_state = await langgraph_app.ainvoke(initial_state, config=config)
    return {"status": "success", "data": final_state}

async def selection_main_topic(request, config):
    await langgraph_app.aupdate_state(
        config,
        {
            "selected_topic_id": request.topic_id.strip('"') if request.topic_id else "",
            "selection_bool": True,
        },
        as_node="selection_main_topic"
    )
    final_state = await langgraph_app.ainvoke(None, config=config)
    return {"status": "success", "next_step": "NEGATIVE_SELECTION_DONE", "data": final_state}

async def selection_negative_topic(request, config):
    await langgraph_app.aupdate_state(
        config,
        {
            "selected_negative_id": request.negative_id,
            "selection_bool": True
        },
        as_node="selection_negative_node"
    )
    final_state = await langgraph_app.ainvoke(None, config=config)
    return {"status": "success", "data": final_state}

async def edit_document(config):
    await langgraph_app.aupdate_state(
        config,
        {"selection_bool": True},
        as_node="selection_negative_node"
    )
    final_state = await langgraph_app.ainvoke(None, config=config)

    # 상태에서 최종 결과물 추출
    state_values = final_state if isinstance(final_state, dict) else getattr(final_state, "values", {})
    res_data = state_values.get("final_edit_response")

    return {"status": "success", "data": {"result": res_data}}

async def exception(config):
    await langgraph_app.aupdate_state(
        config,
        {
            "error_occurred": True,
            "error_message": "사용자가 요청을 취소했거나 알 수 없는 에러가 발생했습니다."
        },
        # 현재 어디에 멈춰있든 dispatcher가 끝난 시점으로 간주하여 route 함수를 태웁니다.
        as_node="dispatcher"
    )
    # 2. 재개하면 decide_route(또는 다른 route함수)가 state["error_occurred"]를 보고 exception 노드로 보냄
    final_state = await langgraph_app.ainvoke(None, config=config)
    return {"status": "exception", "message": "예외 노드로 흐름이 전환되었습니다.", "data": final_state}

async def chatbot_request(db, redis_client, request: ChatRequest):
    config = {
        "configurable": {
            "thread_id": request.thread_id,
            "redis_client": redis_client,
            "db": db,
        }
    }

    if request.action == "first":
        response = await first_action(request = request, config = config)

    elif request.action == "selection_main_topic":
        response = await selection_main_topic(request = request, config = config)

    elif request.action == "selection_negative_topic":
        response = await selection_negative_topic(request = request, config = config)

    elif request.action == "edit_document":
        response = await edit_document(config = config)

    elif request.action == "exception":
        response = await exception(config = config)

    else :
        raise ActionError()

    return LLMResponse(
        status = "success",
        data = response
    )
