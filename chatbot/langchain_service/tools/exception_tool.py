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
    "제시된 문서의 의도를 파악해줘", "참조 문서 분석 실시"
]
model = SentenceTransformer('snunlp/KR-SBERT-V40K-klueNLI-augSTS')

threshold = 0.6

async def default_embedding():
    response = model.encode(embedding_query, convert_to_tensor = True)
    return response

async def get_embedding(data):
    response = model.encode(data, convert_to_tensor = True)
    return response

async def compare_threshold(score:float)->bool:
    if score >= threshold:
        return True
    return False

async def get_max_cos_operation(user_input_embedding, reference_embedding):
    cos_scores = util.cos_sim(user_input_embedding, reference_embedding)
    max_score = torch.max(cos_scores).item()
    return max_score