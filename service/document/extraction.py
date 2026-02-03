import asyncio
import pdfplumber
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from core.exceptions import InternalServerError
from models import Document

# [내부 함수] PDF 처리는 CPU를 많이 쓰므로 별도 동기 함수로 분리
def _process_pdf_sync(file_path: str):
    with pdfplumber.open(file_path) as pdf:
        full_text = ""
        all_fonts = set()
        page_layouts = []

        for page in pdf.pages:
            # 텍스트 추출
            text = page.extract_text() or ""
            full_text += text + "\n"

            # 마진 및 폰트 계산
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

# [메인 함수] 비동기 파이프라인
async def run_extraction_pipeline(db: AsyncSession, doc_id: int):
    # 1. 문서 조회 (비동기)
    stmt = select(Document).where(Document.id == doc_id)
    result = await db.execute(stmt)
    doc = result.scalars().first()

    if not doc:
        print(f"[Error] Document {doc_id} not found")
        return

    try:
        # 2. PDF 처리 (비동기 스레드 실행)
        # to_thread를 사용하여 동기 함수(_process_pdf_sync)를 별도 스레드에서 돌리고 기다립니다.
        extraction_result = await asyncio.to_thread(_process_pdf_sync, doc.file_path)

        # 3. DB 업데이트 (비동기)
        doc.extracted_data = extraction_result
        doc.status = "completed" if extraction_result["has_text"] else "ocr_process"
        
        await db.commit()
        # 필요시 await db.refresh(doc)

    except Exception as e:
        await db.rollback()
        # 실패 상태 업데이트
        doc.status = "failed"
        await db.commit()
        raise InternalServerError(detail=f"Extraction Error for doc_id {doc_id}: {str(e)}")