# show-gy-backend/service/document/vector_repo.py
import faiss
import numpy as np
import pickle
import os
from typing import List

class VectorRepository:
    # 벡터 데이터 저장 경로 로컬 관리
    BASE_DIR = os.path.join(os.path.dirname(__file__), "../../storage/vectors")
    INDEX_FILE = "faiss_index.index"
    META_FILE = "metadata.pkl"

    def __init__(self, dimension: int = 384):
        self.dimension = dimension
        self.index_path = os.path.join(self.BASE_DIR, self.INDEX_FILE)
        self.meta_path = os.path.join(self.BASE_DIR, self.META_FILE)
        
        # 저장 디렉토리 보장
        os.makedirs(self.BASE_DIR, exist_ok=True)
        
        # 기존 데이터 로드 또는 신규 생성
        if os.path.exists(self.index_path) and os.path.exists(self.meta_path):
            self.index = faiss.read_index(self.index_path)
            with open(self.meta_path, 'rb') as f:
                self.metadata = pickle.load(f)
        else:
            self.index = faiss.IndexFlatL2(dimension)
            self.metadata = []

    async def add_documents(self, doc_id: int, embeddings: np.ndarray, chunks: List[str]):
        self.index.add(embeddings.astype('float32'))
        
        for chunk in chunks:
            self.metadata.append({
                "doc_id": doc_id,
                "content": chunk
            })
        
        # 물리 파일 저장
        faiss.write_index(self.index, self.index_path)
        with open(self.meta_path, 'wb') as f:
            pickle.dump(self.metadata, f)
