import requests
import urllib.request
from typing import List, Any

from chatbot.config.llm import fast_model
from chatbot.langchain_service.tools.bs4_repo import get_beautiful_soup_object, get_paragraphs, get_title
from chatbot.prompts.prompt import topic_prompt, google_search_prompt, generate_query_prompt, generate_main_topic_prompt
from core.config import settings
from core.security import create_unique_key
from chatbot.langchain_service.tools.redis_common_repo import get_redis_data
from schemas.schema import TopicExtraction, Check_Ban_List_Response, Ban_List_Response, Ban_type, CrawlingData, \
    CrawlingDataList

def generate_search_query(document:str, query:str) -> str:
    prompt = generate_query_prompt
    chain = prompt | fast_model
    llm_response = chain.invoke({
        "document": document,
        "user_query": query
    })
    return llm_response["query"]


def get_google_search_site_list(query:str, url:str, key:str, engine_id:str)->dict:
    params = {
        "key": key,
        "cx": engine_id,
        "q": query
    }
    response = requests.get(url, params=params)
    return response.json()

def save_data_in_redis(document: str, redis_client) -> str:
    # redis에 데이터 저장 위한 함수 (툴)
    redis_unique_key = create_unique_key(document)
    redis_client.save_redis_data(key=redis_unique_key, data=document, exp=settings.EXPIRY_TIME_SECONDS)
    return redis_unique_key

def extract_topic(query: str, redis_key: str, redis_client) -> TopicExtraction:
    llm_with_structure = fast_model.with_structured_output(TopicExtraction)
    document = get_redis_data(key=redis_key, redis_client=redis_client)
    topic_chain = topic_prompt | llm_with_structure

    response = topic_chain.invoke({
        "document_text": document,
        "full_query": query
    })
    return response

def first_start_call(document: str, redis_client)->str:
    return save_data_in_redis(document=document, redis_client = redis_client)

def get_ban_list(user_name: str)->Ban_List_Response:
    # 실제 밴 리스트를 갖고 오게 되며, Ban_word인지 Ban_context인지에 대한 저장 분리 필요
    bans_list = ["금지어1","금지어2","금지어3"]

    return Ban_List_Response(
        type = Ban_type.WORD,
        bans_list = bans_list
    )

def check_ban_list(user_name:str, db)-> Check_Ban_List_Response:
    ban_data = get_ban_list(user_name=user_name)
    # 여기서는 ban_list는 그냥 불러오고 ban_type을 통해 확인하였으나 ban 테이블 자체를 나눌 수도 있음
    if ban_data.type == "word":
        ban_word = ban_data.bans_list

    elif ban_data.type == "context":
        ban_context = ban_data.bans_list

    return Check_Ban_List_Response(
        ban_word = ban_word, # If, elif를 사용하였기 때문에 참조 전 할당 가능성에 대해서 주의문 띄움, 실제로는 None으로 처리 가능하기 때문에 일단 무시
        ban_context = ban_context
    )

def check_ban_data(candidate_negative_sentence: List[str] | None, ban_word: List[str]):
    # 여기에서 document의 개별 문장에 대해서 태그를 걸어야 하기 때문에 문장 단위로 다뤄야 함
    tags_form = "[negative]"
    return 0

def save_sentence_unit(redis_key: str, document: str, redis_client) -> bool:
    sentences = document.split(" ")  # -> 임의로 이거로 함, 원래는 html 파일 기준으로 문장을 나누는 것이 맞다고 생각함
    for idx in range(len(sentences)):
        redis_client.hset_struct_redis_data(key=f"sent:{redis_key}:{idx}", data={
            "text": "문장",
            "doc_id": redis_key
        })
    # redis에 한 문장씩 저장, 저장 문장 키 값 : sent:redis_key:idx -> 예시) sent:redis_key:0 = 첫 문장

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

def generate_main_topic_sentence(main_topic, document_data):
    prompt = generate_main_topic_prompt
    chain = prompt | fast_model
    llm_response = chain.invoke({
        "main_topic": main_topic,
        "document_data": document_data
    })
    return llm_response["generated_query"]


def get_analyze_google_search_tool(crawled_data: List[dict], query: str):
    prompt = google_search_prompt
    chain = prompt | fast_model

    llm_response = chain.invoke({
        "crawled_data" : crawled_data,
        "user_query": query
    })

    return llm_response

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


def get_naver_list(query:str) -> Any:
    naver_id, naver_secret, naver_url = settings.NAVER_ID, settings._NAVER_SECRET, settings.NAVER_URL

    encText = urllib.parse.quote(query)
    url = naver_url + encText

    request = urllib.request.Request(url)
    request.add_header("X-Naver-Client-Id", naver_id)
    request.add_header("X-Naver-Client-Secret", naver_secret)
    response = urllib.request.urlopen(request)
    rescode = response.getcode()

    if rescode == 200 :
        response_body = response.read()
        data = response_body.decode('utf-8')
        return data
    else:
        return str(rescode)

