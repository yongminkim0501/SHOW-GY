import asyncio
import pdfplumber
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from core.exceptions import InternalServerError
from models import Document
# 벡터화 및 저장 관련 서비스 임포트
from .embedding_service import TextProcessor, EmbeddingProvider
from .vector_repo import VectorRepository

# 서비스 객체 초기화
embedding_provider = EmbeddingProvider()
vector_repo = VectorRepository()

# [내부 함수] 기존 PDF 추출 로직
def _process_pdf_sync(file_path: str):
    with pdfplumber.open(file_path) as pdf:
        full_text = ""
        all_fonts = set()
        page_layouts = []

        for page in pdf.pages:
            text = page.extract_text() or ""
            full_text += text + "\n"

            chars = page.chars
            if chars:
                char_x0 = min(c['x0'] for c in chars)
                char_top = min(c['top'] for c in chars)
                char_x1 = max(c['x1'] for c in chars)
                char_bottom = max(c['bottom'] for c in chars)

                margins = {
                    "top": round(float(char_top), 2),
                    "left": round(float(char_x0), 2),
                    "bottom": round(float(page.height - char_bottom), 2),
                    "right": round(float(page.width - char_x1), 2)
                }
                page_fonts = {f"{c['fontname']} ({round(c['size'], 1)}pt)" for c in chars if 'fontname' in c}
            else:
                margins = {"top": 0, "left": 0, "bottom": 0, "right": 0}
                page_fonts = set()

            all_fonts.update(page_fonts)
            page_layouts.append({
                "page_number": page.page_number,
                "width": float(page.width),
                "height": float(page.height),
                "margins": margins,
                "fonts": list(page_fonts)
            })

        return {
            "text": full_text.strip(),
            "summary": full_text.strip()[:200],
            "total_pages": len(pdf.pages),
            "common_fonts": list(all_fonts),
            "structure": page_layouts,
            "has_text": bool(full_text.strip())
        }

# [메인 함수] 비동기 파이프라인 수정
async def run_extraction_pipeline(db: AsyncSession, doc_id: int):
    # 1. 문서 조회 (비동기)
    stmt = select(Document).where(Document.id == doc_id)
    result = await db.execute(stmt)
    doc = result.scalars().first()

    if not doc:
        print(f"[Error] Document {doc_id} not found")
        return

    try:
        # 2. PDF 처리 (기존 로직 유지 - 비동기 스레드 실행)
        extraction_result = await asyncio.to_thread(_process_pdf_sync, doc.file_path)

        # 3. DB 업데이트 및 Vector DB 동 동시 저장
        # 3-1. Vector DB 저장 로직 (텍스트가 있을 경우에만 실행)
        if extraction_result.get("has_text"):
            full_text = extraction_result["text"]
            
            # 청킹 실행
            chunks = TextProcessor.split_text(full_text)
            
            # 임베딩 생성 (CPU 연산이므로 to_thread 권장)
            embeddings = await asyncio.to_thread(
                embedding_provider.get_embeddings, 
                chunks
            )
            
            # Vector DB(FAISS)에 저장
            await vector_repo.add_documents(doc_id, embeddings, chunks)

        # 3-2. 기존 RDB 업데이트 로직 (유지)
        doc.extracted_data = extraction_result
        doc.status = "completed" if extraction_result["has_text"] else "ocr_process"
        
        await db.commit() #

    except Exception as e:
        await db.rollback() #
        doc.status = "failed" #
        await db.commit() #
        raise InternalServerError(detail=f"Extraction & Vectorization Error for doc_id {doc_id}: {str(e)}") #