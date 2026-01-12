from schemas.schema import ChatRequest
from chatbot.workflows.workflow import app as langgraph_app

DUMMY_THREAD_ID = "permanent_test_user_001"


async def chatbot_request(db, redis_client, request: ChatRequest):
    # 공통 설정: 모든 요청은 동일한 thread_id를 공유하여 상태를 이어갑니다.
    config = {
        "configurable": {
            "thread_id": request.thread_id, # 여기서 user_id가 들어가야 함
            #"thread_id": DUMMY_THREAD_ID,
            "redis_client": redis_client,
            "db": db,
        }
    }

    # 1. 처음 시작하는 경우
    if request.action == "first":
        initial_state = {
            "data": request.document,
            "query": request.query,
            "iteration_count": 0,
            "error_occurred": False  # 플래그 초기화
        }
        final_state = await langgraph_app.ainvoke(initial_state, config=config)
        return {"status": "success", "data": final_state}

    # 2. 메인 주제 선정 후 다음 단계로 (인터럽트 재개)
    elif request.action == "selection_main_topic":
        await langgraph_app.aupdate_state(
            config,
            {
                "selected_topic_id": request.topic_id.strip('"') if request.topic_id else "",
                "selection_bool": True,
                "iteration_count": 1
            },
            as_node="selection_main_topic"
        )
        final_state = await langgraph_app.ainvoke(None, config=config)
        return {"status": "success", "next_step": "NEGATIVE_SELECTION_DONE", "data": final_state}

    # 3. 부정문 선정 후 다음 단계로 (인터럽트 재개)
    elif request.action == "selection_negative_topic":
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

    # 4. 문서 편집 단계로 진입
    elif request.action == "edit_document":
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

    # 5. 예외 발생 시 처리 (강제 분기)
    elif request.action == "exception_node":
        # 1. 상태에 에러 플래그 주입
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

    else:
        return {"status": "error", "message": "Action 값이 올바르지 않습니다."}