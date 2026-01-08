import json

from infra.redis.redis_error_check import handle_redis_connection_error


# 1. 모든 함수를 async def로 변경하고 내부 redis_client 호출 앞에 await 추가
@handle_redis_connection_error
async def delete_redis_data(key: str, redis_client):
    return await redis_client.delete(key)


@handle_redis_connection_error
async def get_redis_data(key: str, redis_client):
    return await redis_client.get(key)


@handle_redis_connection_error
async def save_document_sentences(doc_id: str, sentences: list[str], exp: int, redis_client):
    # mapping 구조 생성: {"sentence:0": "첫번째 문장", "sentence:1": "두번째 문장"...}
    mapping = {f"sentence:{i}": sent for i, sent in enumerate(sentences)}

    # Redis Hash로 저장
    await redis_client.hset(doc_id, mapping=mapping)
    # 만료 시간 설정
    await redis_client.expire(doc_id, exp)


@handle_redis_connection_error
async def save_redis_data(key, data, exp: int, redis_client):
    await redis_client.setex(key, exp, data)


@handle_redis_connection_error
async def check_redis_data(key: str, redis_client) -> bool:
    '''
    :param key: 키로 저장 되어 있는지 확인하는 용도
    :return: 있으면 True, 없으면 False
    '''
    # exists의 결과가 정수(0 또는 1)로 오므로 await 후 bool 변환
    result = await redis_client.exists(key)
    return bool(result)


@handle_redis_connection_error
async def hget_redis_data(key: str, field: str, redis_client):
    '''
    :param key: 해시 키
    :param field: 해시 키 밑 지정 필드 값
    :return: 특정 필드 값 조회 (가져오기)
    '''
    return await redis_client.hget(key, field)


@handle_redis_connection_error
async def hset_struct_redis_data(key: str, data, redis_client):
    '''
    :param key: Redis 해시 키 값
    :param data: 해시 키 밑 멀티 필드 값 (있으면 덮어 씌움)
    :return:
    '''
    # Pydantic 모델의 State를 저장할 때 None이 섞이지 않도록 주의해야 함
    return await redis_client.hset(key, mapping=data)


async def get_all_document_by_sentence_list(key: str, redis_client):
    try:
        # 1. 먼저 해당 키의 타입을 확인합니다.
        key_type = await redis_client.type(key)

        if key_type == b'hash' or key_type == 'hash':
            # Hash 구조라면 기존처럼 hgetall 사용
            return await redis_client.hgetall(key)

        else:
            # String 구조라면 get 사용
            data = await redis_client.get(key)
            if data:
                # 데이터가 JSON 문자열 형태라면 파싱하여 리턴
                try:
                    return json.loads(data)
                except json.JSONDecodeError:
                    return data  # 일반 문자열이면 그대로 리턴
            return {}

    except Exception as e:
        print(f"🔥 Redis 조회 중 오류 발생: {str(e)}")
        # 에러 발생 시 None이 아닌 빈 딕셔너리를 리턴하여 FastAPI 검증 에러를 방지합니다.
        return {}

@handle_redis_connection_error
async def save_set_redis_data(sent_id, doc_id, text, redis_client):
    return await redis_client.hset(sent_id, mapping={"text": text, "doc_id": doc_id})


@handle_redis_connection_error
async def delete_chat_session(thread_id: str, checkpoint_client):
    pattern = f"checkpoint:{thread_id}:*"

    # scan_iter는 비동기 반복자(AsyncIterator)를 반환하므로 리스트 변환 시 비동기 for문 사용
    keys_to_delete = []
    async for key in checkpoint_client.scan_iter(pattern):
        keys_to_delete.append(key)

    if keys_to_delete:
        await checkpoint_client.delete(*keys_to_delete)
        print(f"성공 : {keys_to_delete}")
    else:
        print(f"실패 : {thread_id}")