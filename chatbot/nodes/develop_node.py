from chatbot.states.state import MainTopicState

def generate_query_node(state: MainTopicState):
    print("검색 쿼리 문 생성")
    return None

def parallel_search_node(state: MainTopicState):
    print("검색 병렬 처리 / 네이버 5개, 구글 5개")
    return None

def input_document_node(state: MainTopicState):
    print("입력 문서 RAG를 통하여 LLM 입력 데이터로 처리")
    return None

def topic_generation_node(state: MainTopicState):
    print("검색 병렬 처리 값과 입력 문서 분석을 통하여 프롬프트 입력하여"
          " llm을 통하여 주제문 5가지 생성")
    return None




