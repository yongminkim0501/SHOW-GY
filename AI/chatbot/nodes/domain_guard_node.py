"""
도메인 가드 노드 — show-gy 는 문서 어시스턴트라는 정체성을 그래프 레벨에서 강제.

판정 로직 (우선순위):
0. f_word_check 가 True 면 (filtering 노드에서 욕설 적중) → 도메인 밖
1. messages 가 비어 있지 않음 (후속 턴) → 자동 통과 (기존 세션 우회 정책 유지)
2. 명시적 문서/작업 키워드 매칭 → 통과
3. document 가 있고 쿼리가 너무 짧지 않음 → 통과 (관대 정책)
4. 그 외 → 차단

기존 `chatbot/nodes/rule_node.py:27-44` 의 first_query_direction_check_node 를 흡수/대체.
"""
from chatbot.states.state import LangGraphState


# 명시적으로 문서 작업/도메인 안임을 가리키는 키워드 (확장 가능)
_DOMAIN_KEYWORDS = (
    "문서", "보고서", "초안", "주제", "주제문", "부정문",
    "요약", "정리", "분석", "평가", "약점", "강점", "장점",
    "단점", "장단점", "보완", "개선", "한계", "리뷰",
    "수정", "고쳐", "다듬", "다시 써", "재작성", "추가",
    "삽입", "삭제", "지워", "톤", "어조", "스타일",
    "팀장", "팀 규칙", "적용", "반영", "너가 해",
    "doc", "document",
)

# 첫 턴 관대 정책 — 문서가 어느 정도 있고 쿼리가 너무 짧지 않으면 통과.
_MIN_DOCUMENT_LENGTH = 100  # 그 미만은 사실상 빈 문서로 간주
_MIN_QUERY_LENGTH = 2       # 1글자 발화("응", "ㅇ")는 의도 불명확


def _has_domain_keyword(q: str) -> bool:
    if not q:
        return False
    lower = q.lower()
    return any(k.lower() in lower for k in _DOMAIN_KEYWORDS)


async def domain_guard_node(state: LangGraphState) -> dict:
    """state.domain_in_scope 를 결정해서 반환."""
    # 0) filtering 노드에서 욕설/금칙어 차단 적중되면 도메인 밖으로 강제
    if state.f_word_check:
        return {"domain_in_scope": False}

    # 1) 같은 thread 후속 턴은 이미 문서 맥락 안에 있음
    if state.messages:
        return {"domain_in_scope": True}

    query = (state.query or "").strip()
    document = (state.document or "").strip()

    # 2) 명시적 도메인 키워드 매칭
    if _has_domain_keyword(query):
        return {"domain_in_scope": True}

    # 3) 문서가 충분히 있고 쿼리가 너무 짧지 않으면 통과 (관대 정책)
    if document and len(document) >= _MIN_DOCUMENT_LENGTH and len(query) >= _MIN_QUERY_LENGTH:
        return {"domain_in_scope": True}

    # 4) 그 외 차단
    return {"domain_in_scope": False}
