import re
from typing import List

from core.config import settings
from core.security import create_unique_key
from schemas.schema import CheckBanListResponse, BanListResponse, Ban_type
from chatbot.langchain_service.repos.redis_common_repo import save_redis_data,save_document_sentences, hset_struct_redis_data

def save_data_in_redis(document: str, redis_client) -> str:
    # redis에 데이터 저장 위한 함수 (툴)
    redis_unique_key = create_unique_key(document)
    save_redis_data(
        redis_client=redis_client,
        key=redis_unique_key,
        data=document,
        exp=settings.EXPIRY_TIME_SECONDS
    )

    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', document) if s.strip()]
    save_document_sentences(
        doc_id=f"hash:{redis_unique_key}",
        sentences=sentences,
        exp=settings.EXPIRY_TIME_SECONDS,
        redis_client=redis_client
    )

    return redis_unique_key

def first_start_call(document: str, redis_client)->str:
    return save_data_in_redis(document=document, redis_client = redis_client)

def get_ban_list(user_name: str)->BanListResponse:
    # 실제 밴 리스트를 갖고 오게 되며, Ban_word인지 Ban_context인지에 대한 저장 분리 필요
    bans_list = ["금지어1","금지어2","금지어3"]

    return BanListResponse(
        type = Ban_type.WORD,
        bans_list = bans_list
    )

def check_ban_list(user_name:str, db)-> CheckBanListResponse:
    ban_data = get_ban_list(user_name=user_name)
    # 여기서는 ban_list는 그냥 불러오고 ban_type을 통해 확인하였으나 ban 테이블 자체를 나눌 수도 있음
    if ban_data.type == "word":
        ban_word = ban_data.bans_list

    elif ban_data.type == "context":
        ban_context = ban_data.bans_list

    return CheckBanListResponse(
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
        hset_struct_redis_data(key=f"sent:{redis_key}:{idx}", data={
            "text": "문장",
            "doc_id": redis_key
        })
    # redis에 한 문장씩 저장, 저장 문장 키 값 : sent:redis_key:idx -> 예시) sent:redis_key:0 = 첫 문장