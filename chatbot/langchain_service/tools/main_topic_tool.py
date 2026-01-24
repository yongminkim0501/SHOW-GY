import json, uuid, re
from typing import List, Any

from langchain_core.output_parsers import JsonOutputParser

from chatbot.prompts.prompt import generate_query_prompt, generate_main_topic_prompt
from chatbot.config.llm import fast_model
from core.exceptions import JsonDecoderErrorCall
from chatbot.langchain_service.repos import get_google_search_site_list_repo, get_jina_data, get_naver_list_repo


# 1. 외부 API 연동 함수 비동기화
async def get_naver_list(query: str) -> List[str]:
    # 리포지토리 호출 시 await 적용
    return await get_naver_list_repo(query=query)


async def get_google_list(query: str) -> List[str]:
    # 리포지토리 호출 시 await 적용
    response_dict_data = await get_google_search_site_list_repo(query=query)

    links = [item.get("link") for item in response_dict_data]
    return links


# 2. LLM 호출 함수 비동기화 (ainvoke 사용)
async def generate_search_query(document: list[str], query: str) -> str:
    prompt = generate_query_prompt
    chain = prompt | fast_model
    # invoke -> ainvoke + await로 변경
    llm_response = await chain.ainvoke({
        "document": document,
        "user_query": query
    })

    return llm_response.content


async def get_url_content_by_jina(link_list) -> List[dict]:
    # 리포지토리 호출 시 await 적용
    return await get_jina_data(urls=link_list)


async def generate_main_topic_sentence(main_topic, document_data) -> List[dict]:
    prompt = generate_main_topic_prompt
    parser = JsonOutputParser()
    chain = prompt | fast_model | parser
    search_context = str(main_topic) if main_topic else "검색 결과가 없습니다."

    # chain 호출 시 await ainvoke 적용
    llm_response = await chain.ainvoke({
        "main_topic": search_context,
        "document_data": document_data
    })
    return llm_response


# 3. 데이터 가공 함수 비동기화 (일관성을 위해 async 유지)
async def get_data_in_jina_list(jina_response_list: List[dict]) -> List[dict]:
    response_list = []

    for jina_response in jina_response_list:
        content = jina_response.get("content") or ""
        data_struct = {
            "title": jina_response.get("title"),
            "content": content[:700],
            "url": jina_response.get("url")
        }
        response_list.append(data_struct)

    return response_list


async def extract_final_response_sentence_candidate(final_response: Any) -> List[dict]:
    data_response_list = []

    if not isinstance(final_response, list):
        print(f"--- [DEBUG] 리스트가 아닌 데이터 유입: {type(final_response)} ---")
        return []

    try:
        for item in final_response:
            if isinstance(item, dict):
                topic_text = item.get("topic")

                if topic_text:
                    data_struct = {
                        "key_id": str(uuid.uuid4())[:8],
                        "main_topic_sentence": topic_text
                    }
                    data_response_list.append(data_struct)

    except Exception as e:
        print(f"--- [DEBUG] 데이터 가공 중 오류 발생: {e} ---")
        return []

    return data_response_list