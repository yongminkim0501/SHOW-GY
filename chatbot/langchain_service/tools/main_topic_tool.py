import requests
from typing import Any

from chatbot.langchain_service.repos.google_repo import get_google_search_site_list_repo
from chatbot.langchain_service.repos.naver_repo import get_naver_list_repo
from chatbot.langchain_service.repos.bs4_repo import get_title, get_paragraphs, get_beautiful_soup_object
from chatbot.prompts.prompt import generate_query_prompt
from chatbot.config.llm import fast_model
from schemas.schema import CrawlingData, CrawlingDataList

def get_naver_list(query: str)->Any:
    return get_naver_list_repo(query = query)

def get_google_list(query: str)->dict:
    return get_google_search_site_list_repo(query=query)

def generate_search_query(document:str, query:str) -> str:
    prompt = generate_query_prompt
    chain = prompt | fast_model
    llm_response = chain.invoke({
        "document": document,
        "user_query": query
    })
    return llm_response["query"]

def get_url_content_by_soup(link_list, timeout=10)->CrawlingDataList|str:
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
        return str(e)