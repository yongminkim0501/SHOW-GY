import hashlib

async def create_unique_key(query: str) -> str:
    return "cache:" + hashlib.sha256(query.encode('utf-8')).hexdigest()

async def hash_data(data):
    encode_data = data.encode()
    result = hashlib.md5(encode_data).hexdigest()
    return result