from chatbot.temp_lang_chain_for_develop.temp_state import *

async def transform_to_sub(state: LangGraphState) -> dict:
    # 메인 State에서 서브 그래프에 필요한 데이터만 추출해서 dict로 반환
    return {
        "query" : state.query,
        "redis_original_id" : state.redis_original_key
    }

## Query문의 "김 부장님 스타일로 처리해줘 와 같은 것은 우리 서비스를 이용하는 가정 하에서 그 내부 요구 사항으로 처리하는 것이 맞다고 생각함


# 현재 main_topic -> 주제문 정하는 노드 ->
# Generate Query | parallel_search | input_document | topic generation | input document dispatcher
# -> 1. 여기서 말하는 input document_dispatcher -> 문서가 입력되었는지 확인하는데 저기서, query문도 판별하여 문서 요청인지를 봐야함
# -> 예를 들어 쿼리문 분석으로 "김부장님 스타일로 처리해줘 / 팀장님 성향대로 처리해줘" -> input document가 들어온 거랑 같은 상황으로 처리해야 함.
