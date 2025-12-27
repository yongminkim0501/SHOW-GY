import requests
from typing import Any, List

from chatbot.langchain_service.repos.google_repo import get_google_search_site_list_repo
from chatbot.langchain_service.repos.naver_repo import get_naver_list_repo
from chatbot.langchain_service.repos.bs4_repo import get_title, get_paragraphs, get_beautiful_soup_object
from chatbot.prompts.prompt import generate_query_prompt, generate_main_topic_prompt
from chatbot.config.llm import fast_model
from core.exceptions import InternalServerError, SoupConnectionError
from schemas.schema import CrawlingData, CrawlingDataList

def get_naver_list(query: str)->Any:
    return get_naver_list_repo(query = query)

def get_google_list(query: str)->List|Any:
    response_dict_data = get_google_search_site_list_repo(query=query)

    if "items" in response_dict_data:
        return [item["link"] for item in response_dict_data["items"]]

    return InternalServerError(detail="예기치 못한 오류 - get_google_list 함수에서 오류가 일어남 / 디버깅을 위함 배포 때는 삭제 예정")

def generate_search_query(document:str, query:str) -> str:
    prompt = generate_query_prompt
    chain = prompt | fast_model
    llm_response = chain.invoke({
        "document": document,
        "user_query": query
    })
    return llm_response["query"]

def get_url_content_by_soup(link_list, timeout=10)->CrawlingDataList|SoupConnectionError:
    crawling_data_list = []
    try:
        for idx in range(len(link_list)):
            response = requests.get(link_list[idx], timeout = timeout)
            soup = get_beautiful_soup_object(response.text)
            title = get_title(soup)
            paragraphs = get_paragraphs(soup)
            content = '\n'.join(paragraphs)

            crawling_data = CrawlingData(
                title = title,
                paragraphs = paragraphs,
                content = content
            )

            crawling_data_list.append(crawling_data)

        return CrawlingDataList(
            DataList = crawling_data_list
        )
    except Exception as e:
        return SoupConnectionError(detail=str(e))

def generate_main_topic_sentence(main_topic, document_data):
    prompt = generate_main_topic_prompt
    chain = prompt | fast_model
    llm_response = chain.invoke({
        "main_topic": main_topic,
        "document_data": document_data
    })
    return llm_response["generated_query"]

def get_crawled_data(crawled_response)->List[dict]:
    data = {
        "title": str,
        "content": str
    } # 데이터 스키마 자체에서 paragraphs를 제거하고 사용해도 괜찮지만, 혹시나 사용할 수 있다고 생각해서 일단 보류
    crawled_data = []

    for crawling_data in crawled_response:
        title = crawling_data["title"]
        content = crawling_data["content"]

        data["title"] = title
        data["content"] = content

        crawled_data.append(data)

    return crawled_data