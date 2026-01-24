import json

from schemas.schema import *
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


def prepare_for_redis(nested_list: list[dict]):
    flat_nodes = {}

    def walk(nodes, parent_id=None):
        node_ids = []
        for node in nodes:
            curr_id = node["id"]
            node_ids.append(curr_id)

            children = node.get("children", [])
            child_ids = walk(children, curr_id) if children else []

            # 객체 형태로 저장 (나중에 json.dumps로 변환)
            flat_nodes[curr_id] = FlatNode(
                id=curr_id,
                type=node["type"],
                content=node.get("content"),
                parent_id=parent_id,
                child_ids=child_ids
            ).model_dump()  # Pydantic 모델을 dict로 변환

        return node_ids

    root_order = walk(nested_list)
    return flat_nodes, root_order

async def save_html_tree_to_redis(doc_id: str, nested_list: list[dict], redis_client, expire: int = 3600):
    # 데이터 변환
    flat_nodes, root_order = prepare_for_redis(nested_list)

    # Redis Hash에 넣기 위해 모든 value를 JSON 문자열로 변환
    mapping = {node_id: json.dumps(data) for node_id, data in flat_nodes.items()}

    # 메타데이터(순서) 추가
    mapping["__metadata__"] = json.dumps({
        "root_order": root_order,
        "doc_id": doc_id
    })

    # Redis Hash 저장 (HSET)
    key = f"doc:{doc_id}"
    await redis_client.hset(key, mapping=mapping)
    await redis_client.expire(key, expire)
    return key


async def load_html_tree_from_redis(doc_id: str, redis_client):
    key = f"doc:{doc_id}"
    raw_data = await redis_client.hgetall(key)

    if not raw_data:
        return None

    nodes = {}
    root_order = []

    # Redis 바이트 데이터를 파싱
    for field, value in raw_data.items():
        f_name = field.decode('utf-8') if isinstance(field, bytes) else field
        val_data = json.loads(value)

        if f_name == "__metadata__":
            root_order = val_data["root_order"]
        else:
            nodes[f_name] = val_data

    # 재귀적으로 트리 복원
    def assemble(node_ids):
        tree = []
        for n_id in node_ids:
            if n_id in nodes:
                node = nodes[n_id].copy()
                c_ids = node.pop("child_ids", [])
                if c_ids:
                    node["children"] = assemble(c_ids)
                tree.append(node)
        return tree

    return assemble(root_order)


import re
import json
from typing import List


def clean_html(raw_html: str) -> str:
    """HTML 태그를 제거하고 순수 텍스트만 남깁니다."""
    if not raw_html:
        return ""
    # <br/> 등은 공백으로 바꾸고 나머지는 제거
    clean_text = re.sub(r'<br\s*/?>', ' ', raw_html)
    clean_text = re.sub(r'<[^>]+>', '', clean_text)
    return clean_text.strip()


async def get_document_as_sentence_list(redis_key: str, redis_client) -> List[str]:
    """
    전달받은 redis_original_key를 사용해
    Redis의 평면 구조를 훑어서 순서대로 정제된 문장 리스트를 반환합니다.
    """
    # 이전 예시의 f"doc:{doc_id}" 대신, 넘겨받은 키를 그대로 사용합니다.
    raw_data = await redis_client.hgetall(redis_key)

    if not raw_data:
        print(f"⚠️ Redis에서 데이터를 찾을 수 없습니다: {redis_key}")
        return []

    # 1. 데이터 디코딩 및 분리 (이전과 동일)
    nodes = {}
    root_order = []
    for field, value in raw_data.items():
        # aioredis 등에서 바이트로 올 경우를 대비한 디코딩
        f_name = field.decode('utf-8') if isinstance(field, bytes) else field
        val = json.loads(value)

        if f_name == "__metadata__":
            root_order = val.get("root_order", [])
        else:
            nodes[f_name] = val

    # 2. 트리 순서대로 텍스트 수집 (이전과 동일)
    all_sentences = []

    def extract_text_recursive(node_ids):
        for n_id in node_ids:
            if n_id in nodes:
                node = nodes[n_id]
                text = clean_html(node.get("content", ""))
                if text:
                    all_sentences.append(text)

                child_ids = node.get("child_ids", [])
                if child_ids:
                    extract_text_recursive(child_ids)

    extract_text_recursive(root_order)
    return all_sentences