from typing import List

from langchain_core.output_parsers import JsonOutputParser

from chatbot.config.model_router import get_chat_model
from chatbot.prompts.prompt import negative_selection_prompt
from chatbot.langchain_service.repos import get_all_document_by_sentence_list


# 1. 모든 함수를 async def로 변경
async def get_original_data(redis_original_key: str, redis_client):
    # Redis 조회 함수 호출 시 await 적용
    return await get_all_document_by_sentence_list(key=redis_original_key, redis_client=redis_client)


async def check_document_by_main_topic(main_topic: str, original_document: List[str]) -> dict:
    prompt = negative_selection_prompt
    parser = JsonOutputParser()
    chain = prompt | get_chat_model("negative_selection") | parser
    '''
    llm_request 구조
    [전체 문서]
         {original_document}

    [주제문]
         {main_topic}

    llm_response 구조
    {
           "negative_id": ["부정문의 인덱스 번호",]
           "negative_sentence": ["부정문의 실제 문장",]
           "negative_reason": ["부정문의 선택 이유",]
    }
    '''
    print(f"[부정문] check_document_by_main_topic 입력: main_topic(앞80자)={(main_topic or '')[:80]!r}, 문서 문장 수={len(original_document)}")
    # 2. ainvoke 앞에 반드시 await를 붙여 비동기 실행 결과를 기다립니다.
    llm_response = await chain.ainvoke({
        "original_document": original_document,
        "main_topic": main_topic
    })
    print(f"[부정문] check_document_by_main_topic LLM 반환: type={type(llm_response).__name__}, dict_keys={list(llm_response.keys()) if isinstance(llm_response, dict) else 'N/A'}")
    if isinstance(llm_response, dict):
        for k in ("negative_id", "negative_sentence", "negative_reason"):
            v = llm_response.get(k)
            print(f"[부정문]   {k}={type(v).__name__} len={len(v) if isinstance(v, (list, dict)) else 'N/A'}")

    # 만약 llm_response가 LangChain Message 객체라면 content만 추출하거나
    # 사전에 정의된 출력 구조(Dict)로 반환되도록 보완이 필요할 수 있습니다.
    return llm_response
