import re
from typing import List
from langchain_openai import ChatOpenAI


from core.config import settings
from core.security import create_unique_key, hash_data
from schemas.schema import CheckBanListResponse, BanListResponse, Ban_type
from chatbot.langchain_service.repos import save_redis_data, save_document_sentences, hset_struct_redis_data, \
    save_html_tree_to_redis


# 1. 데이터를 저장하는 모든 툴 함수를 async def로 변경
async def save_data_in_redis(document: str, redis_client) -> str:
    # redis에 데이터 저장 위한 함수 (툴)
    redis_unique_key = await create_unique_key(document)

    # Redis 저장 로직에 await 적용
    await save_redis_data(
        redis_client=redis_client,
        key=redis_unique_key,
        data=document,
        exp=settings.EXPIRY_TIME_SECONDS
    )

    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', document) if s.strip()]

    # 문장 단위 저장 로직에 await 적용
    await save_document_sentences(
        doc_id=f"hash:{redis_unique_key}",
        sentences=sentences,
        exp=settings.EXPIRY_TIME_SECONDS,
        redis_client=redis_client
    )

    return redis_unique_key


async def first_start_call(last_hash: str, doc_id: str, document: list, redis_client) -> str:
    current_doc = document
    hash_value = await hash_data(data=current_doc)

    redis_key = f"doc:{doc_id}"
    if hash_value != last_hash:
        await save_html_tree_to_redis(
            doc_id=doc_id,
            nested_list=document,
            redis_client=redis_client
        )
        return hash_value, redis_key

    return last_hash, redis_key

async def get_ban_list(user_name: str) -> BanListResponse:
    # 실제 밴 리스트를 갖고 오게 되며, Ban_word인지 Ban_context인지에 대한 저장 분리 필요
    bans_list = ["금지어1", "금지어2", "금지어3"]

    return BanListResponse(
        type=Ban_type.WORD,
        bans_list=bans_list
    )


async def check_ban_list(user_name: str, db) -> CheckBanListResponse:
    # 내부 비동기 함수 호출 시 await 적용
    ban_data = await get_ban_list(user_name=user_name)

    # 초기화 (UnboundLocalError 방지 및 Redis NoneType 에러 방지)
    ban_word = []
    ban_context = ""

    # 여기서는 ban_list는 그냥 불러오고 ban_type을 통해 확인하였으나 ban 테이블 자체를 나눌 수도 있음
    if ban_data.type == "word":
        ban_word = ban_data.bans_list
    elif ban_data.type == "context":
        ban_context = ban_data.bans_list

    return CheckBanListResponse(
        ban_word=ban_word,
        ban_context=ban_context
    )


async def check_ban_data(candidate_negative_sentence: List[str] | None, ban_word: List[str]):
    # 여기에서 document의 개별 문장에 대해서 태그를 걸어야 하기 때문에 문장 단위로 다뤄야 함
    tags_form = "[negative]"
    return 0


async def save_sentence_unit(redis_key: str, document: str, redis_client) -> bool:
    sentences = document.split(" ")  # -> 임의로 이거로 함
    for idx in range(len(sentences)):
        # 개별 문장 저장 시 await 적용
        await hset_struct_redis_data(key=f"sent:{redis_key}:{idx}", data={
            "text": "문장",
            "doc_id": redis_key
        })
    return True

async def summarize_query_to_title(query: str, main_topic: str = None):
    from chatbot.config.llm import fast_model as llm

    # 주제 정보가 있다면 더 구체적으로 요청
    context = f"주제: {main_topic}\n질문: {query}" if main_topic else f"질문: {query}"

    prompt = f"""
    아래 내용을 바탕으로 사용자의 의도를 잘 나타내는 10자 이내의 아주 짧은 제목을 만들어줘. 
    조사 빼고 핵심 키워드 위주로 작성해.
    ---
    {context}
    """

    res = await llm.ainvoke(prompt)
    return res.content.strip().replace('"', '')