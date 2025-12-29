from infra.redis.redis_error_check import handle_redis_connection_error

@handle_redis_connection_error
def delete_redis_data(key: str, redis_client):
    return redis_client.delete(key)

@handle_redis_connection_error
def get_redis_data(key: str, redis_client):
    return redis_client.get(key)

@handle_redis_connection_error
def save_document_sentences(doc_id: str, sentences: list[str], exp: int, redis_client):
    # mapping 구조 생성: {"sentence:0": "첫번째 문장", "sentence:1": "두번째 문장"...}
    mapping = {f"sentence:{i}": sent for i, sent in enumerate(sentences)}

    # Redis Hash로 저장
    redis_client.hset(doc_id, mapping=mapping)
    # 만료 시간 설정
    redis_client.expire(doc_id, exp)

@handle_redis_connection_error
def save_redis_data(key, data, exp: int, redis_client):
    redis_client.setex(key, exp, data)

@handle_redis_connection_error
def check_redis_data(key: str, redis_client) -> bool:
    '''
    :param key: 키로 저장 되어 있는지 확인하는 용도
    :return: 있으면 True, 없으면 False
    '''
    return bool(redis_client.exists(key))

@handle_redis_connection_error
def hget_redis_data(key: str, field: str, redis_client):
    '''
    :param key: 해시 키
    :param field: 해시 키 밑 지정 필드 값
    :return: 특정 필드 값 조회 (가져오기)
    '''
    return redis_client.hget(key, field)

@handle_redis_connection_error
def hset_struct_redis_data(key: str, data, redis_client):
    '''
    :param key: Redis 해시 키 값
    :param data: 해시 키 밑 멀티 필드 값 (있으면 덮어 씌움)
    :return:
    '''
    return redis_client.hset(key, data)


@handle_redis_connection_error
def get_all_document_by_sentence_list(key, redis_client):
    # document 전체 문장 가져오기 by Sentence List
    return redis_client.hgetall(key)


@handle_redis_connection_error
def save_set_redis_data(sent_id, doc_id, text, redis_client):
    return redis_client.hset(sent_id, mapping={"text": text, "doc_id": doc_id})

@handle_redis_connection_error
def delete_chat_session(thread_id: str, checkpoint_client):
    pattern = f"checkpoint: {thread_id}:*"
    keys_to_delete = list(checkpoint_client.scan_iter(pattern))

    if keys_to_delete:
        checkpoint_client.delete(*keys_to_delete)
        print(f"성공 : {keys_to_delete}")
    else:
        print(f"실패 : {thread_id}")