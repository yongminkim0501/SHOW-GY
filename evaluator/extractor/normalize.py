def normalize_text(text: str) -> str:
    """
    문서 분석을 위한 기본 정규화
    
    수행 작업
    - 줄바꿈 통일 (\r\n -> \n)
    - 탭 문자를 공백으로 변환
    - 문자열 앞뒤 공백 제거
    """
    text = text.replace("\r\n", "\n")
    text = text.replace("\t", " ")
    return text.strip()
