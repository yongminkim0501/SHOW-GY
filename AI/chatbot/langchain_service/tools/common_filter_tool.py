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

def ban_word_filtering(query: str, ban_word_list: list) -> tuple[bool, list]:
    """팀장이 등록한 금칙어가 query에 포함되어 있는지 확인.

    Returns:
        (포함 여부, 검출된 금칙어 리스트)
    """
    if not query or not ban_word_list:
        return False, []

    lower_q = query.lower()
    detected = []
    for word in ban_word_list:
        if not word:
            continue
        if word.lower() in lower_q:
            detected.append(word)
    return bool(detected), detected


def filter_ban_words_from_sentences(sentences: list, ban_word_list: list) -> tuple[list, list]:
    """문장 리스트에서 금칙어 포함 문장을 분리.

    Returns:
        (clean_sentences, removed_sentences)
    """
    if not ban_word_list or not sentences:
        return sentences, []

    clean = []
    removed = []
    lower_bans = [w.lower() for w in ban_word_list if w]
    for s in sentences:
        if not isinstance(s, str):
            clean.append(s)
            continue
        lower_s = s.lower()
        if any(w in lower_s for w in lower_bans):
            removed.append(s)
        else:
            clean.append(s)
    return clean, removed