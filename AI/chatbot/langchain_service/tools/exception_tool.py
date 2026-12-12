import re

import torch
from sentence_transformers import SentenceTransformer, util


embedding_query = [
    # 1. 직접적인 분석 요청 (기본)
    "이 문서 분석해줘", "이 파일 좀 분석해줄래?", "본문 내용 분석 부탁해", "텍스트 분석 시작해줘",
    "해당 문서 검토해봐", "이 내용 좀 뜯어봐줘", "문서 전체적으로 분석해줘", "파일 분석 결과 알려줘",
    "이 데이터 분석해봐", "글의 내용을 정밀 분석해줘",
    # 2. 요약 및 핵심 파악 (의도 포함)
    "이거 요약해줘", "중요한 내용이 뭐야?", "핵심 내용 좀 뽑아줘", "무슨 내용인지 요약 부탁해",
    "한 줄로 요약하면 뭐야?", "이 문서의 주제가 뭐야?", "주요 포인트만 짚어줘", "줄거리 요약해줘",
    "이 글에서 제일 중요한 게 뭐야?", "전체적인 맥락 파악해줘",
    # 3. 상세 내용 파악 및 설명
    "내용 설명해줘", "이게 무슨 뜻이야?", "이 문서 좀 읽어봐", "이 파일에 뭐라고 써있어?",
    "상세 내용을 알려줘", "어떤 내용인지 설명 부탁해", "이해가 안 가는데 설명해줘",
    "문서에 담긴 의미가 뭐야?", "구체적으로 어떤 내용이야?", "내용을 쉽게 풀어서 설명해줘",
    # 4. 정보 추출 및 정리
    "정보 좀 추출해줘", "내용 정리해줄래?", "표나 리스트로 정리해줘", "특이사항 찾아줘",
    "주요 키워드 뽑아줘", "문서에서 중요한 정보만 골라줘", "데이터 정리 부탁해",
    "팩트 위주로 정리해줘", "이 문서의 결론이 뭐야?", "시사점이 뭐야?",
    # 5. 비즈니스/격식체
    "문서 검토 요청드립니다", "해당 파일 분석 바랍니다", "내용 확인 후 분석 부탁드립니다",
    "본 건에 대해 분석 리포트 작성해줘", "자료 검토 후 핵심 보고해줘", "파일의 주요 골자를 파악해줘",
    "상기 문서의 내용을 분석해 주십시오", "입력된 텍스트의 분석을 수행해줘",
    "제시된 문서의 의도를 파악해줘", "참조 문서 분석 실시",
    # 6. 재평가/추가 수정 요청
    "아직 수정 안 된 게 있어", "나머지도 수정해줘", "다시 평가해줘", "다시 분석해줘",
    "못 잡은 거 잡아줘", "추가 수정 부탁해", "아직 몇 개 수정 못한 게 있어",
    "다른 문장도 고쳐줘", "빠뜨린 거 있어", "한 번 더 검토해줘", "재검토 부탁해",
    "수정할 게 더 있어", "이것도 고쳐줘", "문서 다시 봐줘", "다시 한번 확인해줘",
    # 7. 문서 수정/편집 요청
    "이 문서 수정해줘", "문서 고쳐줘", "글 수정 부탁해", "문장 좀 다듬어줘",
    "틀린 부분 고쳐줘", "어색한 문장 수정해줘", "문서 편집해줘", "내용 수정해줘",
    "이 문서를 평가하고 수정해줘", "문서 평가해줘", "글을 검토하고 수정해줘"
]

threshold = 0.6
_MODEL_NAME = "snunlp/KR-SBERT-V40K-klueNLI-augSTS"
_MODEL = None
_MODEL_LOAD_FAILED = False


def _get_model():
    global _MODEL, _MODEL_LOAD_FAILED

    if _MODEL is not None:
        return _MODEL
    if _MODEL_LOAD_FAILED:
        return None

    try:
        _MODEL = SentenceTransformer(_MODEL_NAME)
    except Exception as exc:
        _MODEL_LOAD_FAILED = True
        print(f"[exception_tool] SentenceTransformer 로드 실패, 휴리스틱 폴백 사용: {exc}")
        _MODEL = None

    return _MODEL


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[가-힣A-Za-z0-9_]+", (text or "").lower()))


def _fallback_similarity(user_text: str, references: list[str]) -> float:
    user_tokens = _tokenize(user_text)
    if not user_tokens:
        return 0.0

    best = 0.0
    for reference in references:
        reference_tokens = _tokenize(reference)
        if not reference_tokens:
            continue
        union = user_tokens | reference_tokens
        if not union:
            continue
        score = len(user_tokens & reference_tokens) / len(union)
        best = max(best, score)
    return best


def default_embedding():
    model = _get_model()
    if model is None:
        return embedding_query
    return model.encode(embedding_query, convert_to_tensor=True)


def get_embedding(data):
    model = _get_model()
    if model is None:
        return data or ""
    return model.encode(data or "", convert_to_tensor=True)


def compare_threshold(score: float) -> bool:
    return score >= threshold


def get_max_cos_operation(user_input_embedding, reference_embedding):
    if isinstance(user_input_embedding, str) or isinstance(reference_embedding, list):
        user_text = user_input_embedding if isinstance(user_input_embedding, str) else ""
        references = reference_embedding if isinstance(reference_embedding, list) else embedding_query
        return _fallback_similarity(user_text, references)

    cos_scores = util.cos_sim(user_input_embedding, reference_embedding)
    return torch.max(cos_scores).item()
