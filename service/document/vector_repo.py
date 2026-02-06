"""
벡터 저장소(FAISS 등) 연동.
FAISS 미설치 시 no-op으로 앱 로드 가능.
"""
from typing import List


class VectorRepository:
    """문서 임베딩 저장/조회. FAISS 없으면 저장만 스킵."""

    async def add_documents(self, doc_id: int, embeddings: List[List[float]], chunks: List[str]) -> None:
        try:
            import faiss
            import numpy as np
        except ImportError:
            return
        if not embeddings or not chunks:
            return
        # 실제 구현 시 여기서 FAISS 인덱스에 추가
        # 현재는 no-op (인덱스 파일 경로 등 설정 필요)
        pass
