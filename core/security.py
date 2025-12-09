import hashlib

def create_unique_key(query: str) -> str:
    return "cache:" + hashlib.sha256(query.encode('utf-8')).hexdigest()