from langchain_core.runnables import RunnableConfig
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

from chatbot.states.state import LangGraphState
from chatbot.langchain_service.tools.style_tool import search_style_guide, recommend_style_by_content

async def context_analysis_node(state: LangGraphState, config: RunnableConfig):
    """
    예외/추가 질의 처리 단계에서 사용자 쿼리를 분석하여
    스타일 가이드나 외부 데이터가 필요한지 판단하고 State에 주입합니다.
    """
    query = state.query
    current_style = state.style_profile

    # 1. Tool 호출 (직접 호출하거나 Agent를 통해 호출 가능)
    # 여기서는 간단히 쿼리에 특정 키워드가 있는지 확인하거나, LLM이 판단하여 Tool을 호출하는 로직을 시뮬레이션합니다.
    
    # 간단한 키워드 기반 트리거 (실제로는 LLM Function Calling 권장)
    retrieved_style = ""
    
    # 1. 명시적 요청 확인 (사용자가 스타일을 직접 언급한 경우)
    if any(keyword in query for keyword in ["스타일", "팀장", "말투", "톤", "방식"]):
        # Tool 실행
        tool_result = search_style_guide.invoke(query)
        if tool_result:
            retrieved_style = tool_result
            print(f"--- [Context Injection] 스타일 가이드 검색됨: {retrieved_style[:30]}...")
            
    # 2. 자동 추천 (명시적 요청이 없고, 문서 내용이 있는 경우)
    elif not current_style and state.html_list:
        # 문서 내용 일부 추출 (최대 500자)
        doc_text = " ".join([
            item.get("text", "") 
            for item in state.html_list 
            if isinstance(item, dict) and "text" in item
        ])[:500]
        
        if doc_text:
            print(f"--- [Context Injection] 문서 내용 기반 스타일 자동 추천 시도")
            tool_result = recommend_style_by_content.invoke(doc_text)
            if tool_result:
                retrieved_style = tool_result
                print(f"--- [Context Injection] 추천된 스타일: {retrieved_style[:30]}...")

    # 2. 결과 업데이트
    # 기존 스타일이 있다면 유지할지, 덮어쓸지 결정 (여기서는 덮어쓰기)
    new_style = retrieved_style if retrieved_style else current_style

    # 3. 다음 행동 결정 (Dispatcher가 다시 판단하도록 유도하거나, 특정 액션 강제)
    # 스타일을 찾았다면, 사용자가 '수정'을 원할 확률이 높으므로 EDIT_DOCUMENT로 유도할 수도 있음
    # 하지만 여기서는 Context만 채우고 원래 흐름(Dispatcher)으로 돌려보냅니다.
    
    return {
        "style_profile": new_style,
        # 만약 스타일 변경 요청이 명확하다면 action을 강제로 설정할 수도 있습니다.
        # "action": "edit_document" 
    }