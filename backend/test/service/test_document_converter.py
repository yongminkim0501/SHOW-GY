import pytest
from service.document.converter.document_converter import markdown_to_html, html_to_delta

def test_math_and_table_integration():
    # 표 내부에 수식이 들어간 형태
    md_input = (
        "| 항목 | 수식 |\n"
        "| :--- | :--- |\n"
        "| 에너지 | $E=mc^2$ |"
    )

    html = markdown_to_html(md_input)
    delta = html_to_delta(html)
    ops = delta["ops"]

    # 검증 1: 테이블 셀 내용 확인 (현재 구현은 셀을 " | "로 구분하여 인라인으로 렌더링)
    assert any("항목" in str(op.get("insert")) for op in ops)

    # 검증 2: 수식 데이터(formula) 생성 확인
    # 정규표현식 처리를 통해 HTML에 $ 기호가 남아있더라도 formula 객체로 변환됨
    has_formula = any(isinstance(op.get("insert"), dict) and "formula" in op["insert"] for op in ops)
    assert has_formula, "Delta에 formula 데이터가 생성되지 않았습니다."
    
    # 검증 3: 실제 수식 내용 확인
    formula_op = next(op for op in ops if isinstance(op.get("insert"), dict) and "formula" in op["insert"])
    assert formula_op["insert"]["formula"] == "E=mc^2"