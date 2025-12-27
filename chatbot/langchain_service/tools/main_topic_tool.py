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

def get_url_content_by_soup(link_list, timeout=10)->CrawlingDataList|SoupConnectionError:
    crawling_data_list = []
    try:
        headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36"
            ,"Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7"
        }
        for idx in range(len(link_list)):
            response = requests.get(link_list[idx], headers=headers,timeout = timeout)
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
    search_context = str(main_topic) if main_topic else "검색 결과가 없습니다."
    llm_response = chain.invoke({
        "main_topic": search_context,
        "document_data": document_data
    })
    return llm_response.content


def get_crawled_data(crawled_response) -> List[dict]:
    if not isinstance(crawled_response, list):
        print(f"⚠️ 크롤링 응답 무효 (타입: {type(crawled_response)}) - 데이터를 가져오지 못했습니다.")
        return []

    crawled_data = []

    for crawling_data in crawled_response:
        try:
            # 1. 데이터가 딕셔너리인 경우 (정상)
            if isinstance(crawling_data, dict):
                title = crawling_data.get("title", "제목 없음")
                content = crawling_data.get("content", "")

            # 2. 데이터가 튜플인 경우 (현재 에러의 원인 해결)
            elif isinstance(crawling_data, tuple):
                title = crawling_data[0] if len(crawling_data) > 0 else "제목 없음"
                content = crawling_data[1] if len(crawling_data) > 1 else ""
            else:
                continue

            # 3. 딕셔너리를 루프 안에서 새로 생성 (참조 문제 해결)
            crawled_data.append({
                "title": title,
                "content": content
            })

        except Exception as e:
            print(f"⚠️ 데이터 파싱 오류: {e}")

    return crawled_data