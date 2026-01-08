from chatbot.workflows.workflow import app as langgraph_app
from schemas.schema import LLMResponse

async def llm_response(query: str, data: str | None, redis_client, db):
    initial_state = {
        "data": data,
        "query": query,
        "iteration_count": 0,
    }
    final_state = await langgraph_app.ainvoke(
        initial_state,
        config={
            "recursion_limit": 50,
            "configurable": {
                "thread_id": "test_session_001",
                "redis_client": redis_client,
                "db": db,
            }
        }
    )
    return LLMResponse(
        status = "success",
        data = final_state
    )

async def next_step_to_topic_selection(topic_id: str, redis_client, db, data:str | None=None):
    config = {
        "configurable": {
            "thread_id": "test_session_001",  # 동일한 스레드
            "redis_client": redis_client,
            "db": db,
        }
    }
    await langgraph_app.aupdate_state(
        config,
        {
            "selected_topic_id": topic_id.strip('"'),
            "selection_bool": True,
            "data": "",           # 필수 필드 추가
            "query": "주제 선정",   # 필수 필드 추가
            "iteration_count": 1
        }
    )
    try:
        # 2. 현재 저장된 상태를 확인 (디버깅용)
        current_state = await langgraph_app.aget_state(config)
        if not current_state.values:
            print("--- [경고] 저장된 체크포인트를 찾지 못했습니다. 처음부터 시작합니다. ---")

        # 3. 상태 업데이트 (ID와 완료 플래그 주입)
        # as_node를 통해 특정 노드가 이 값을 쓴 것처럼 속일 수 있습니다.
        await langgraph_app.aupdate_state(
            config,
            {
                "selected_topic_id": topic_id.strip('"'),
                "selection_bool": True,
                # 필수 필드들도 현재 상태 유지 혹은 주입
                "iteration_count": 1
            },
            as_node="selection_main_topic"  # 중요: 이 노드가 끝난 시점의 데이터라고 명시
        )

        # 4. Resume (input=None)
        # 멈췄던 지점부터 이어서 실행합니다.
        final_state = await langgraph_app.ainvoke(None, config=config)
        return {
            "next_step": "NEGATIVE_SELECTION_DONE",
            "message": "선택하신 주제를 바탕으로 분석이 완료되었습니다.",
            "data": final_state  # 여기에 AI가 찾은 '학교', '등산' 문장 등이 들어감
        }
    except Exception as e:
        print(f"--- [ERROR] 재개 시도 중 오류: {e} ---")

    '''return LLMResponse(
        status="success",
        data={"message": "분석 단계로 진입합니다.", "topic_id": topic_id}
    )'''

async def retry_main_topic_service(query: str, redis_client, db):
    await langgraph_app.ainvoke(
        config={
            "recursion_limit": 10,
            "configurable": {
                "thread_id": "test_session_001",
                "query": query,
                "redis_client": redis_client,
                "db": db,
            }
        }
    )
    return LLMResponse(
        status = "success",
        data = f"message: 주제문 선정을 재시도 합니다."
    )
'''
async def final_edit(redis_client, db):
    config = {
        "configurable": {
            "thread_id": "test_session_001",  # 동일한 스레드
            "redis_client": redis_client,
            "db": db,
        }
    }
    await langgraph_app.aupdate_state(
        config,
        {
            "selected_topic_id": "",
            "selection_bool": True,
            "data": "",  # 필수 필드 추가
            "query": "주제 선정",  # 필수 필드 추가
            "iteration_count": 1
        }
    )
    final_state = await langgraph_app.ainvoke(None, config=config)
    result_data = {}
    if final_state:
        print(f"final_state : {final_state}")
        # LangGraph의 state에서 값을 꺼낼 때 .values를 참조해야 할 수도 있습니다.
        state_values = final_state if isinstance(final_state, dict) else getattr(final_state, "values", {})
        print(f"state_values : {state_values}")
        # State에 저장된 값 중 화면에 보여줄 '최종 결과물'을 가져옵니다.
        # EditState에 정의된 필드명을 사용하거나, 없으면 빈 딕셔너리를 할당합니다.
        result_data = state_values.get("final_edit_response") or state_values.get("final_response") or {}
        print(f"result_data : {result_data}")
    # 4. LLMResponse로 반환 (Pydantic 에러 방지)
    response = LLMResponse(
        status="success" if result_data else "fail",
        data=result_data if isinstance(result_data, dict) else {"result": result_data}
    )
    return response.model_dump()'''

async def final_edit(redis_client, db):
    config = {"configurable": {"thread_id": "test_session_001", "redis_client": redis_client, "db": db}}

    await langgraph_app.aupdate_state(
        config = config,
        values = {
            "selected_topic_id":"",
            "selection_bool": True,
            "data": "",  # 필수 필드 추가
            "query": "",  # 필수 필드 추가
            "iteration_count": 1
        },
        as_node="selection_negative_node"
    )

    # 1. 멈춰있는 지점(edit_document_node 직전)에서 실행 재개
    final_state = await langgraph_app.ainvoke(None, config=config)
    print(f"--- [DEBUG] ainvoke 결과: {final_state}")

    if isinstance(final_state, dict): # -> 여기부터
        state_dict = final_state
    elif hasattr(final_state, "values") and not callable(final_state.values):
        state_dict = final_state.values
    else:
        snapshot = await langgraph_app.aget_state(config)
        print(f"--- [DEBUG] snapshot 전체 데이터: {snapshot.values}")
        state_dict = snapshot.values # 여기까지 AI 생성 코드 -> 구조 확인하고 간단하게 새로 작성

    res_data = state_dict.get("final_edit_response")

    return {
        "status": "success" if res_data else "fail",
        "data": {"result": res_data}
    }