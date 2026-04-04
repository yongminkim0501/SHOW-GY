import hashlib
import json

async def create_unique_key(query: str) -> str:
    return "cache:" + hashlib.sha256(query.encode('utf-8')).hexdigest()

async def hash_data(data):
    """str/bytes는 그대로, list/dict 등은 JSON 직렬화 후 해시."""
    if isinstance(data, (list, dict)):
        encode_data = json.dumps(data, sort_keys=True, ensure_ascii=False).encode('utf-8')
    elif isinstance(data, bytes):
        encode_data = data
    else:
        encode_data = str(data).encode('utf-8')
    result = hashlib.md5(encode_data).hexdigest()
    return result