# show-gy-backend/service/document/vector_repo.py
import asyncio
import logging
import os
import pickle
from typing import List

import faiss
import numpy as np

logger = logging.getLogger(__name__)


class VectorRepository:
    # 벡터 데이터 저장 경로 로컬 관리
    BASE_DIR = os.path.join(os.path.dirname(__file__), "../../storage/vectors")
    INDEX_FILE = "faiss_index.index"
    META_FILE = "metadata.pkl"

    # 동시 add_documents 호출 시 index/metadata 부분 업데이트 방지
    _write_lock = asyncio.Lock()

    def __init__(self, dimension: int = 384):
        self.dimension = dimension
        self.index_path = os.path.join(self.BASE_DIR, self.INDEX_FILE)
        self.meta_path = os.path.join(self.BASE_DIR, self.META_FILE)

        # 저장 디렉토리 보장
        os.makedirs(self.BASE_DIR, exist_ok=True)

        # 기존 데이터 로드 또는 신규 생성 — 손상 시 graceful fallback
        if os.path.exists(self.index_path) and os.path.exists(self.meta_path):
            try:
                self.index = faiss.read_index(self.index_path)
                with open(self.meta_path, "rb") as f:
                    self.metadata = pickle.load(f)
            except Exception as e:
                logger.error(
                    f"[VectorRepository] 벡터 인덱스 로드 실패, 빈 인덱스로 초기화: {e}"
                )
                self.index = faiss.IndexFlatL2(dimension)
                self.metadata = []
        else:
            self.index = faiss.IndexFlatL2(dimension)
            self.metadata = []

    @staticmethod
    def _atomic_write_bytes(target_path: str, data: bytes) -> None:
        """임시 파일 쓰기 → fsync → os.replace 로 원자적 교체."""
        tmp_path = f"{target_path}.tmp"
        with open(tmp_path, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, target_path)

    @staticmethod
    def _atomic_write_faiss(target_path: str, index) -> None:
        """faiss.write_index를 임시 파일에 쓰고 원자적 교체."""
        tmp_path = f"{target_path}.tmp"
        faiss.write_index(index, tmp_path)
        # faiss는 file handle 반환을 지원하지 않으므로 별도 파일 객체로 fsync
        try:
            fd = os.open(tmp_path, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError:
            # fsync 실패는 치명적이지 않음 — 다음 단계에서 replace로 진행
            pass
        os.replace(tmp_path, target_path)

    async def add_documents(self, doc_id: int, embeddings: np.ndarray, chunks: List[str]):
        # 락 안에서 메모리 상태 변경 + 디스크 쓰기 모두 수행
        async with self._write_lock:
            # 디스크 쓰기 실패 시 메모리 상태도 롤백할 수 있도록 백업
            prev_metadata = list(self.metadata)
            prev_ntotal = self.index.ntotal

            try:
                self.index.add(embeddings.astype("float32"))
                for chunk in chunks:
                    self.metadata.append({"doc_id": doc_id, "content": chunk})

                # atomic write: 두 파일 모두 임시 파일 → os.replace
                self._atomic_write_faiss(self.index_path, self.index)
                self._atomic_write_bytes(self.meta_path, pickle.dumps(self.metadata))
            except Exception:
                # 디스크 쓰기 실패 — 메모리 상태 원복 (faiss는 reset+rebuild가 비싸지만
                # 일관성을 위해 디스크에서 다시 로드)
                self.metadata = prev_metadata
                try:
                    if os.path.exists(self.index_path):
                        self.index = faiss.read_index(self.index_path)
                    else:
                        self.index = faiss.IndexFlatL2(self.dimension)
                except Exception as reload_err:
                    logger.error(
                        f"[VectorRepository] 롤백 중 인덱스 재로드 실패: {reload_err}"
                    )
                    self.index = faiss.IndexFlatL2(self.dimension)
                logger.error(
                    f"[VectorRepository] add_documents 실패, 메모리 롤백 (doc_id={doc_id})"
                )
                raise
            finally:
                # 임시 파일 잔여 정리
                for tmp in (f"{self.index_path}.tmp", f"{self.meta_path}.tmp"):
                    if os.path.exists(tmp):
                        try:
                            os.remove(tmp)
                        except OSError:
                            pass
