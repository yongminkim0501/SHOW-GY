import requests
import urllib.request
from typing import List

from chatbot.config.llm import fast_model
from chatbot.prompts.prompt import topic_prompt
from core.config import settings
from core.security import create_unique_key
from chatbot.langchain_service.tools.redis_common_repo import get_redis_data
from schemas.schema import TopicExtraction, Check_Ban_List_Response, Ban_List_Response, Ban_type

def get_naver_search_data(query:str)->dict:
    naver_id = settings.NAVER_ID
    naver_secret = settings.NAVER_SECRET

    encText = urllib.parse.quote(query)
    url = "https://openapi.naver.com/v1/search/blog?query=" + encText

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
        return {"Error Code": rescode}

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

def get_ban_list(self, user_name: str)->Ban_List_Response:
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

def check_ban_data(self, candidate_negative_sentence: List[str] | None, ban_word: List[str]):
    # 여기에서 document의 개별 문장에 대해서 태그를 걸어야 하기 때문에 문장 단위로 다뤄야 함
    tags_form = "[negative]"
    return 0

def save_sentence_unit(self, redis_key: str, document: str) -> bool:
    sentences = document.split(" ")  # -> 임의로 이거로 함, 원래는 html 파일 기준으로 문장을 나누는 것이 맞다고 생각함
    for idx in range(len(sentences)):
        self.redis_client.hset_struct_redis_data(key=f"sent:{redis_key}:{idx}", data={
            "text": "문장",
            "doc_id": redis_key
        })
    # redis에 한 문장씩 저장, 저장 문장 키 값 : sent:redis_key:idx -> 예시) sent:redis_key:0 = 첫 문장