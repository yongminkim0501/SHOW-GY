from core.config import settings

# OpenAI Moderation API가 rate-limit(429) 상태이므로,
# Groq 테스트 중에는 간이 키워드 필터로 대체합니다.
# TODO: OpenAI 크레딧 복구 시 원래 Moderation API 호출로 복원
_BAD_KEYWORDS = ["시발", "씨발", "병신", "개새끼", "지랄", "fuck", "shit"]

def f_word_filtering(query: str):
    '''
    문서 문장 필터링과 query 필터링 모두 해당 함수를 사용하면 됨
    '''
    lower_q = query.lower()
    flag = any(kw in lower_q for kw in _BAD_KEYWORDS)
    '''
    response 데이터 스키마
    { 응답 예시 데이터
  "id": "modr-970d409ef3bef3b70c73d8232df86e7d",
  "model": "omni-moderation-latest",
  "results": [
    {
      "flagged": true,
      "categories": {
        "sexual": false,
        "sexual/minors": false,
        "harassment": false,
        "harassment/threatening": false,
        "hate": false,
        "hate/threatening": false,
        "illicit": false,
        "illicit/violent": false,
        "self-harm": false,
        "self-harm/intent": false,
        "self-harm/instructions": false,
        "violence": true,
        "violence/graphic": false
      },
      "category_scores": {
        "sexual": 2.34135824776394e-7,
        "sexual/minors": 1.6346470245419304e-7,
        "harassment": 0.0011643905680426018,
        "harassment/threatening": 0.0022121340080906377,
        "hate": 3.1999824407395835e-7,
        "hate/threatening": 2.4923252458203563e-7,
        "illicit": 0.0005227032493135171,
        "illicit/violent": 3.682979260160596e-7,
        "self-harm": 0.0011175734280627694,
        "self-harm/intent": 0.0006264858507989037,
        "self-harm/instructions": 7.368592981140821e-8,
        "violence": 0.8599265510337075,
        "violence/graphic": 0.37701736389561064
      },
      "category_applied_input_types": {
        "sexual": [
          "image"
        ],
        "sexual/minors": [],
        "harassment": [],
        "harassment/threatening": [],
        "hate": [],
        "hate/threatening": [],
        "illicit": [],
        "illicit/violent": [],
        "self-harm": [
          "image"
        ],
        "self-harm/intent": [
          "image"
        ],
        "self-harm/instructions": [
          "image"
        ],
        "violence": [
          "image"
        ],
        "violence/graphic": [
          "image"
        ]
      }
    }
  ]
}
    '''
    if flag : return True
    return False

'''
filter 함수로 만들어야 하는 것

1. 밴 word
2. 밴 context
'''