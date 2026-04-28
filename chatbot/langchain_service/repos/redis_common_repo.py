import hashlib
import json
import re
from html import escape
from typing import Dict, List, Tuple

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


DATA_URI_IMAGE_PATTERN = re.compile(
    r"data:image\/[a-zA-Z0-9.+-]+;base64,[A-Za-z0-9+/=]+"
)
CID_PATTERN = re.compile(r"cid:([a-f0-9]{16})")


def _image_payload_key(redis_key: str) -> str:
    return f"{redis_key}:images"


def _replace_data_uri_with_cid(content: str, image_map: Dict[str, str]) -> str:
    if not isinstance(content, str) or "data:image/" not in content:
        return content

    def _repl(match):
        data_uri = match.group(0)
        image_id = hashlib.sha256(data_uri.encode("utf-8")).hexdigest()[:16]
        image_map[image_id] = data_uri
        return f"cid:{image_id}"

    return DATA_URI_IMAGE_PATTERN.sub(_repl, content)


def split_base64_images_from_tree(nested_list: list[dict]) -> Tuple[list[dict], Dict[str, str]]:
    """
    HTML 트리에서 data URI(base64 이미지)를 cid 플레이스홀더로 치환하고
    이미지 본문은 별도 map으로 분리합니다.
    """
    image_map: Dict[str, str] = {}
    source_nodes = nested_list if isinstance(nested_list, list) else []

    def _walk(nodes: list[dict]) -> list[dict]:
        result = []
        for node in nodes:
            if not isinstance(node, dict):
                continue
            copied = dict(node)
            copied_content = copied.get("content")
            if isinstance(copied_content, str):
                copied["content"] = _replace_data_uri_with_cid(copied_content, image_map)

            attrs = copied.get("attrs")
            if isinstance(attrs, dict):
                copied["attrs"] = {
                    key: _replace_data_uri_with_cid(value, image_map) if isinstance(value, str) else value
                    for key, value in attrs.items()
                }

            children = copied.get("children", [])
            if isinstance(children, list):
                copied["children"] = _walk(children)
            result.append(copied)
        return result

    return _walk(source_nodes), image_map


def restore_base64_images_in_html(html: str, image_map: Dict[str, str]) -> str:
    """
    cid 플레이스홀더를 원본 data URI 이미지로 복원합니다.
    """
    if not isinstance(html, str) or not html or not image_map:
        return html if isinstance(html, str) else ""

    def _repl(match):
        image_id = match.group(1)
        return image_map.get(image_id, match.group(0))

    return CID_PATTERN.sub(_repl, html)


def _restore_base64_images_in_tree(nodes: list[dict], image_map: Dict[str, str]) -> list[dict]:
    if not image_map:
        return nodes

    def _walk(items: list[dict]) -> list[dict]:
        restored = []
        for item in items:
            if not isinstance(item, dict):
                continue
            copied = dict(item)
            content = copied.get("content")
            if isinstance(content, str):
                copied["content"] = restore_base64_images_in_html(content, image_map)
            attrs = copied.get("attrs")
            if isinstance(attrs, dict):
                copied["attrs"] = {
                    key: restore_base64_images_in_html(value, image_map) if isinstance(value, str) else value
                    for key, value in attrs.items()
                }
            children = copied.get("children", [])
            if isinstance(children, list):
                copied["children"] = _walk(children)
            restored.append(copied)
        return restored

    return _walk(nodes)


async def save_image_payload_map(redis_key: str, image_map: Dict[str, str], redis_client, expire: int = 3600):
    key = _image_payload_key(redis_key)
    if not image_map:
        await redis_client.delete(key)
        return

    payload = json.dumps(image_map, ensure_ascii=False)
    await redis_client.setex(key, expire, payload)


async def load_image_payload_map(redis_key: str, redis_client) -> Dict[str, str]:
    key = _image_payload_key(redis_key)
    raw = await redis_client.get(key)
    if not raw:
        return {}

    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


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
                attrs=node.get("attrs"),
                parent_id=parent_id,
                child_ids=child_ids
            ).model_dump()  # Pydantic 모델을 dict로 변환

        return node_ids

    root_order = walk(nested_list)
    return flat_nodes, root_order

async def save_html_tree_to_redis(doc_id: str, nested_list: list[dict], redis_client, expire: int = 3600):
    key = f"doc:{doc_id}"

    # 이미지 data URI를 분리해 본문 HTML 저장 크기를 줄임
    sanitized_tree, image_map = split_base64_images_from_tree(nested_list)

    # 데이터 변환
    flat_nodes, root_order = prepare_for_redis(sanitized_tree)

    # Redis Hash에 넣기 위해 모든 value를 JSON 문자열로 변환
    mapping = {node_id: json.dumps(data) for node_id, data in flat_nodes.items()}

    # 메타데이터(순서) 추가
    mapping["__metadata__"] = json.dumps({
        "root_order": root_order,
        "doc_id": doc_id
    })

    # Redis Hash 저장 (HSET)
    await redis_client.hset(key, mapping=mapping)
    await redis_client.expire(key, expire)
    await save_image_payload_map(redis_key=key, image_map=image_map, redis_client=redis_client, expire=expire)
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

    tree = assemble(root_order)
    image_map = await load_image_payload_map(redis_key=key, redis_client=redis_client)
    return _restore_base64_images_in_tree(tree, image_map)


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
        print(f"[부정문] get_document_as_sentence_list: Redis에서 데이터 없음 redis_key={redis_key!r}")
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
    print(f"[부정문] get_document_as_sentence_list: redis_key={redis_key!r}, 추출 문장 수={len(all_sentences)}")
    return all_sentences


# ============================================================
# HTML 렌더링 및 스타일 적용 유틸리티
# ============================================================

def _node_to_html(node: dict, negative_indices: set = None, current_idx: list = None, edits: dict = None) -> str:
    """
    단일 노드를 HTML 문자열로 변환.
    
    Args:
        node: {"id": ..., "type": ..., "content": ..., "children": [...]}
        negative_indices: 부정문 인덱스 집합 (빨간 밑줄 적용용)
        current_idx: [현재 문장 인덱스] - mutable로 카운트 유지
        edits: {인덱스: 수정된_문장} - 편집 적용용
    """
    if current_idx is None:
        current_idx = [0]
    if negative_indices is None:
        negative_indices = set()
    if edits is None:
        edits = {}
    
    node_type = node.get("type", "")
    content = node.get("content", "") or ""
    children = node.get("children", [])
    attrs = dict(node.get("attrs") or {})
    
    # 텍스트 콘텐츠가 있는 노드인지 확인 (실제 문장)
    has_text_content = bool(clean_html(content))
    
    # 현재 문장 인덱스 (텍스트 콘텐츠가 있는 경우에만 증가)
    sentence_idx = None
    if has_text_content:
        sentence_idx = current_idx[0]
        current_idx[0] += 1
        
        # 편집이 있으면 content 교체
        if sentence_idx in edits:
            content = edits[sentence_idx]
    
    # 부정문이면 빨간 밑줄 스타일 추가
    if sentence_idx is not None and sentence_idx in negative_indices:
        # content에 빨간 밑줄 스타일 추가
        content = f'<span style="text-decoration: underline wavy red; text-decoration-thickness: 2px;">{content}</span>'
    
    # 자식 노드 렌더링
    children_html = ""
    for child in children:
        children_html += _node_to_html(child, negative_indices, current_idx, edits)
    
    # 노드 타입별 HTML 태그 매핑
    tag_map = {
        "h1": "h1", "h2": "h2", "h3": "h3", "h4": "h4", "h5": "h5", "h6": "h6",
        "p": "p", "paragraph": "p",
        "strong": "strong", "bold": "strong",
        "em": "em", "italic": "em", "u": "u",
        "ul": "ul", "ol": "ol", "li": "li",
        "blockquote": "blockquote",
        "code": "code", "pre": "pre",
        "span": "span", "div": "div",
        "a": "a",
        "img": "img",
        "table": "table", "thead": "thead", "tbody": "tbody", "tr": "tr", "td": "td", "th": "th",
    }
    
    tag = tag_map.get(node_type, "")

    def render_attrs(attrs_dict: dict) -> str:
        if not attrs_dict:
            return ""
        rendered = []
        for key, value in attrs_dict.items():
            if value in (None, False, ""):
                continue
            if value is True:
                rendered.append(key)
                continue
            rendered.append(f'{key}="{escape(str(value), quote=True)}"')
        if not rendered:
            return ""
        return " " + " ".join(rendered)
    
    # 특수 처리: list-item (data-list 속성)
    if node_type == "list-item" or node_type == "li":
        data_list = attrs.get("data-list") or node.get("data-list", "bullet")
        attrs["data-list"] = data_list
        if content or children_html:
            return f'<li{render_attrs(attrs)}>{content}{children_html}</li>\n'
        return ""

    if tag == "img":
        return f"<img{render_attrs(attrs)} />\n"
    
    # 일반 태그
    if tag:
        inner = content + children_html
        if inner.strip():
            return f"<{tag}{render_attrs(attrs)}>{inner}</{tag}>\n"
        return ""
    
    # 태그 없는 경우 (루트 또는 텍스트 노드)
    return content + children_html


async def render_html_with_highlights(
    redis_key: str,
    redis_client,
    negative_indices: List[int] = None,
    edits: List[dict] = None
) -> str:
    """
    Redis에서 HTML 트리를 불러와 문자열로 렌더링.
    
    Args:
        redis_key: Redis 키 (예: "doc:thread_id")
        redis_client: Redis 클라이언트
        negative_indices: 부정문 인덱스 리스트 (빨간 밑줄 적용)
        edits: [{"sentence_idx": int, "editted_sentence": str}, ...] 편집 목록
    
    Returns:
        렌더링된 HTML 문자열
    """
    raw_data = await redis_client.hgetall(redis_key)
    
    if not raw_data:
        return ""
    
    # 데이터 파싱
    nodes = {}
    root_order = []
    for field, value in raw_data.items():
        f_name = field.decode('utf-8') if isinstance(field, bytes) else field
        val = json.loads(value)
        if f_name == "__metadata__":
            root_order = val.get("root_order", [])
        else:
            nodes[f_name] = val
    
    # 트리 복원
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
    
    tree = assemble(root_order)
    
    # 부정문 인덱스 집합 변환
    neg_set = set(negative_indices or [])
    
    # 편집 목록을 딕셔너리로 변환
    edit_dict = {}
    if edits:
        for e in edits:
            idx = e.get("sentence_idx")
            sentence = e.get("edited_sentence") or e.get("editted_sentence") or ""
            if idx is not None:
                edit_dict[idx] = sentence
    
    # HTML 렌더링
    current_idx = [0]
    html_parts = []
    for node in tree:
        html_parts.append(_node_to_html(node, neg_set, current_idx, edit_dict))

    rendered_html = "".join(html_parts)
    image_map = await load_image_payload_map(redis_key=redis_key, redis_client=redis_client)
    return restore_base64_images_in_html(rendered_html, image_map)
