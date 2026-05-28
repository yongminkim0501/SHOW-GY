from typing import List
from sentence_transformers import SentenceTransformer

class TextProcessor:
    # 청킹 관련 파라미터 로컬 관리
    DEFAULT_CHUNK_SIZE = 500
    DEFAULT_CHUNK_OVERLAP = 50

    @staticmethod
    def split_text(text: str, chunk_size: int = None, overlap: int = None) -> List[str]:
        if not text:
            return []
            
        size = chunk_size or TextProcessor.DEFAULT_CHUNK_SIZE
        step = size - (overlap or TextProcessor.DEFAULT_CHUNK_OVERLAP)
        
        chunks = []
        for i in range(0, len(text), step):
            chunks.append(text[i:i + size])
        return chunks

class EmbeddingProvider:
    # 사용할 모델명 로컬 관리
    MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

    def __init__(self):
        self.model = SentenceTransformer(self.MODEL_NAME)

    def get_embeddings(self, texts: List[str]):
        return self.model.encode(texts)
