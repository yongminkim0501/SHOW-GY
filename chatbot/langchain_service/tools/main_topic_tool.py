import requests
from typing import Any, List

from chatbot.langchain_service.repos.google_repo import get_google_search_site_list_repo
from chatbot.langchain_service.repos.jina_reader_repo import get_jina_data
from chatbot.langchain_service.repos.naver_repo import get_naver_list_repo
from chatbot.prompts.prompt import generate_query_prompt, generate_main_topic_prompt
from chatbot.config.llm import fast_model
from core.exceptions import SoupConnectionError
from schemas.schema import CrawlingData, JinaDataList

def get_naver_list(query: str)->Any:
    return get_naver_list_repo(query = query)

def get_google_list(query: str)->List|Any:
    response_dict_data = get_google_search_site_list_repo(query=query)

    if isinstance(response_dict_data, dict) and "items" in response_dict_data:
        return [item["link"] for item in response_dict_data["items"]]

        # 2. 결과가 없거나 에러인 경우 빈 리스트 반환 (워크플로우 유지)
    print(f"⚠️ 구글 검색 결과 없음: {query}")
    return []

def generate_search_query(document:str, query:str) -> str:
    prompt = generate_query_prompt
    chain = prompt | fast_model
    llm_response = chain.invoke({
        "document": document,
        "user_query": query
    })
    return llm_response.content

def get_url_content_by_jina(link_list)-> List[dict] | str:
    try:
        return get_jina_data(urls=link_list)
    except Exception as e:
        return str(e)

def generate_main_topic_sentence(main_topic, document_data):
    prompt = generate_main_topic_prompt
    chain = prompt | fast_model
    search_context = str(main_topic) if main_topic else "검색 결과가 없습니다."
    llm_response = chain.invoke({
        "main_topic": search_context,
        "document_data": document_data
    })
    return llm_response.content


def get_data_in_jina_list(jina_response_list: List[dict]) -> List[dict]:
    response_list = []

    for jina_response in jina_response_list:
        data_struct = {
            "title" : jina_response.get("title"),
            "content": jina_response.get("content")[:700],
            "url": jina_response.get("url")
        }
        response_list.append(data_struct)

    return response_list
