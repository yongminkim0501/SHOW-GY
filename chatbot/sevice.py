from langchain_core.messages import HumanMessage

from core.exceptions import ActionError
from schemas.schema import ChatRequest, LLMResponse
from chatbot.workflows.workflow import app as langgraph_app

async def first_action(request, config):
    # json_document가 있으면 html_list로 사용, 없으면 빈 리스트
    html_list = request.json_document if request.json_document else []
    initial_state = {
        "html_list": html_list,  # 파싱된 트리 구조
        "query": request.query or "",
        "document": request.document or "",# 원본 HTML (참고용)
        "messages": [HumanMessage(content=request.query or "")]
    }
    final_state = await langgraph_app.ainvoke(initial_state, config=config)
    
    # final_state에서 response_type 추출
    if isinstance(final_state, dict):
        response_type = final_state.get("response_type", "")
        state_data = final_state
    else:
        response_type = getattr(final_state, "response_type", "")
        state_data = final_state.dict() if hasattr(final_state, "dict") else final_state
    
    # 주제문 데이터 확인 및 response_type 강제 설정
    # exception으로 갔어도 주제문이 생성되었다면 주제문을 우선 표시
    if isinstance(state_data, dict):
        final_response = state_data.get("final_response", [])
        
        # final_response가 리스트이고 주제문 데이터가 있는 경우
        if isinstance(final_response, list) and len(final_response) > 0:
            # 주제문 데이터 구조 확인 (key_id, main_topic_sentence 등이 있는지)
            if len(final_response) > 0 and isinstance(final_response[0], dict):
                if "main_topic_sentence" in final_response[0] or "topic" in final_response[0]:
                    response_type = "selection_main_topic"
        
        # final_response가 문자열인 경우 (exception에서 온 err_msg)
        # 이 경우 response_type이 "exception"이지만, 실제로는 주제문이 생성되었을 수 있음
        # LangGraph checkpoint에서 이전 상태를 확인해야 하지만, 더 간단하게 처리
        # state_data의 다른 필드에서 주제문 찾기 시도는 어려우므로,
        # 일단 response_type이 "exception"이고 final_response가 문자열이면 그대로 둠
        # 프론트엔드에서 주제문을 찾도록 하는 것이 더 나을 수 있음
    
    return {
        "status": "success", 
        "response_type": response_type,
        "data": state_data
    }

async def selection_main_topic(request, config):
    await langgraph_app.aupdate_state(
        config,
        {
            "selected_topic_id": request.topic_id.strip('"') if request.topic_id else "",
            "action": "negative_selection",  # 다음 단계로 진행 (라우터 키와 일치)
            "response_type": "",  # 이전 응답 타입 제거 → dispatcher가 action으로 negative_selection 분기
        },
        as_node="selection_main_topic"
    )
    final_state = await langgraph_app.ainvoke(None, config=config)

    # final_state에서 response_type 추출
    if isinstance(final_state, dict):
        response_type = final_state.get("response_type", "")
        state_data = final_state
    else:
        response_type = getattr(final_state, "response_type", "")
        state_data = final_state.dict() if hasattr(final_state, "dict") else final_state

    # 부정문 응답 시 state 구조 확인용 로그
    fr = state_data.get("final_response") if isinstance(state_data, dict) else None
    print(f"[부정문] selection_main_topic 반환 직후: state_data type={type(state_data).__name__}, 'final_response' in state_data={'final_response' in state_data if isinstance(state_data, dict) else 'N/A'}")
    if isinstance(state_data, dict):
        print(f"[부정문]   state_data.keys()={list(state_data.keys())[:15]}")
    if fr is not None:
        print(f"[부정문]   final_response type={type(fr).__name__}, isinstance(dict)={isinstance(fr, dict)}, 'negative_sentence_list' in fr={isinstance(fr, dict) and 'negative_sentence_list' in fr}")
        if isinstance(fr, dict):
            nsl = fr.get("negative_sentence_list") or []
            print(f"[부정문]   negative_sentence_list len={len(nsl)}")

    return {
        "status": "success",
        "response_type": response_type,
        "data": state_data
    }

async def selection_negative_topic(request, config):
    await langgraph_app.aupdate_state(
        config,
        {
            "selected_negative_id": request.negative_id,
            "action": "edit_document",  # 다음 단계로 진행 (라우터 키와 일치)
            "response_type": "",  # 이전 응답 타입 제거 → dispatcher가 action으로 edit_document 분기
        },
        as_node="negative_selection"
    )
    final_state = await langgraph_app.ainvoke(None, config=config)
    
    # final_state에서 response_type 추출
    if isinstance(final_state, dict):
        response_type = final_state.get("response_type", "")
        state_data = final_state
    else:
        response_type = getattr(final_state, "response_type", "")
        state_data = final_state.dict() if hasattr(final_state, "dict") else final_state
    
    return {
        "status": "success", 
        "response_type": response_type,
        "data": state_data
    }

async def edit_document(config):
    await langgraph_app.aupdate_state(
        config,
        {"action": "edit_document", "response_type": ""},  # response_type 제거 → edit 분기
        as_node="negative_selection"
    )
    final_state = await langgraph_app.ainvoke(None, config=config)

    # 상태에서 최종 결과물 추출
    if isinstance(final_state, dict):
        response_type = final_state.get("response_type", "final_edit")
        res_data = final_state.get("final_edit_response")
        state_data = final_state
    else:
        response_type = getattr(final_state, "response_type", "final_edit")
        res_data = getattr(final_state, "final_edit_response", None)
        state_data = final_state.dict() if hasattr(final_state, "dict") else final_state

    return {
        "status": "success", 
        "response_type": response_type,
        "data": {"result": res_data, "state": state_data}
    }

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
    
    # final_state에서 response_type 추출
    if isinstance(final_state, dict):
        response_type = final_state.get("response_type", "exception")
        state_data = final_state
    else:
        response_type = getattr(final_state, "response_type", "exception")
        state_data = final_state.dict() if hasattr(final_state, "dict") else final_state
    
    return {
        "status": "exception", 
        "response_type": response_type,
        "message": "예외 노드로 흐름이 전환되었습니다.", 
        "data": state_data
    }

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

    # response에서 response_type과 message 추출
    response_type = response.get("response_type", "")
    message = response.get("message")
    response_data = response.get("data", response)
    title = response.get("ai_generated_title")
    return LLMResponse(
        status = response.get("status", "success"),
        response_type = response_type,
        data = response_data,
        message = message,
        title = title
    )
