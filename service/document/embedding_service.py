"""
텍스트 청킹 및 임베딩 제공.
sentence_transformers 미설치 시 스텁 동작으로 앱 로드 가능.
"""
from typing import List

# 기본 청크 크기(문자 수)
DEFAULT_CHUNK_SIZE = 500


class TextProcessor:
    """텍스트를 청크로 분할."""

    @staticmethod
    def split_text(text: str, chunk_size: int = DEFAULT_CHUNK_SIZE) -> List[str]:
        if not text or not text.strip():
            return []
        text = text.strip()
        if len(text) <= chunk_size:
            return [text]
        chunks = []
        for i in range(0, len(text), chunk_size):
            chunks.append(text[i : i + chunk_size])
        return chunks


class EmbeddingProvider:
    """임베딩 벡터 생성. sentence_transformers 없으면 더미 벡터 반환."""

    def __init__(self):
        self._model = None
        self._dim = 384
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer("all-MiniLM-L6-v2")
            self._dim = self._model.get_sentence_embedding_dimension()
        except Exception:
            pass

    def get_embeddings(self, chunks: List[str]) -> List[List[float]]:
        if self._model is not None:
            import numpy as np
            arr = self._model.encode(chunks)
            if hasattr(arr, "tolist"):
                return arr.tolist()
            return [list(row) for row in arr]
        # 스텁: 동일 길이의 더미 벡터
        return [[0.0] * self._dim for _ in chunks]
