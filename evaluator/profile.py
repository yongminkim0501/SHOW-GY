from .extractor.normalize import normalize_text
from .extractor.structure import extract_structure
from .extractor.tone import extract_tone
from .extractor.lexical import extract_connectives
from .extractor.punctuation import extract_punctuation
from .extractor.format import extract_formats
from .extractor.version import PROFILE_VERSION

def build_profile(raw_text: str) -> dict:
    """
    입력 문서를 정규화한 뒤, 문서 스타일/구조 프로파일을 생성한다.

    반환되는 프로파일 항목:
    - version: 프로파일 스키마 버전
    - structure: 문서 구조 특성
    - tone: 문서 어조 및 공손도 특성
    - lexical: 문서의 연결어 및 완곡성 특성
    - format: 날짜/리스트/인용구 특성
    - punctuation: 문장 부호 사용 특성
    """
    text = normalize_text(raw_text)

    return {
        "version": PROFILE_VERSION,
        "structure": extract_structure(text),
        "tone": extract_tone(text),
        "lexical": extract_connectives(text),
        "format": extract_formats(text),
        "punctuation": extract_punctuation(text),
    }