import pdfplumber
from sqlalchemy.orm import Session
from models import Document

def run_extraction_pipeline(db: Session, doc_id: int):
    # 1. 문서 조회
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        print(f"[Error] Document {doc_id} not found")
        return

    try:
        with pdfplumber.open(doc.file_path) as pdf:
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

            # --- 핵심: 추출 결과 딕셔너리를 여기서 정의 (루프 밖) ---
            extraction_result = {
                "text": full_text.strip(),
                "summary": full_text.strip()[:200],
                "total_pages": len(pdf.pages),
                "common_fonts": list(all_fonts),
                "structure": page_layouts
            }

            # 2. DB 업데이트
            doc.extracted_data = extraction_result
            doc.status = "completed" if full_text.strip() else "ocr_process"
            db.commit()
            print(f"Successfully extracted data for doc_id: {doc_id}")

    except Exception as e:
        db.rollback()
        doc.status = "failed"
        db.commit()
        # 터미널에 에러 내용을 출력하여 디버깅을 돕습니다.
        print(f"!!! Extraction Error for doc_id {doc_id}: {str(e)}")