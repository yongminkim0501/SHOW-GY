from langchain_core.tools import tool

# Mock Data: 실제로는 VectorDB나 RDB에 저장된 스타일 프로필들입니다.
STYLE_DATABASE = {
    # 1. 인물별 스타일 (Persona)
    "박팀장": (
        "- 핵심 결론을 문장 처음에 배치하는 두괄식 작성\n"
        "- 불필요한 형용사 제거 및 간결한 문체 사용\n"
        "- '합니다', '됩니다' 등의 정중한 종결어미 사용\n"
        "- 주요 수치는 볼드체 처리하지 않음 (텍스트로만 강조)"
    ),
    "김이사": (
        "- 전체적인 흐름과 배경 설명을 중시하는 서술형 작성\n"
        "- 부드러운 권유형 어조 사용 ('~하는 것이 좋겠습니다')\n"
        "- 핵심 키워드는 #해시태그 스타일로 강조"
    ),
    
    # 2. 부서/조직별 스타일 (Department)
    "개발팀": (
        "- 기술적 용어의 정확한 사용 및 정의 필수\n"
        "- 단계별 절차는 번호 매기기(1., 2.) 사용하여 구조화\n"
        "- 객관적 사실 위주의 건조하고 명확한 문체"
    ),
    "마케팅": (
        "- 독자의 흥미를 유발하는 감성적 어휘 사용\n"
        "- 느낌표(!) 및 물음표(?)를 활용한 대화형 문체\n"
        "- 친근하고 부드러운 '해요'체 사용 권장"
    ),
    
    # 3. 톤앤매너/목적별 스타일 (Tone & Manner)
    "보고서": (
        "- 주관적 감정 배제 및 객관적 수치 중심 작성\n"
        "- 명사형 종결 어미('~함', '~음') 사용으로 간결성 확보\n"
        "- 불렛 포인트(•)를 적극 활용하여 가독성 높임"
    ),
    "이메일": (
        "- 상대방을 존중하는 경어체('~습니다', '~요') 사용\n"
        "- 서두와 맺음말에 적절한 인사말 포함\n"
        "- 용건은 명확하게, 요청 사항은 정중하게 표현"
    )
}

@tool
def search_style_guide(query: str) -> str:
    """
    사용자의 쿼리(자연어)를 분석하여 가장 적합한 스타일 가이드(Tone & Manner)를 검색합니다.
    VectorDB(유사도 검색)와 RDB(메타데이터)를 조회하여 매칭되는 스타일 정보를 반환합니다.
    """
    # 실제 구현 시: 
    # 1. Query Embedding 생성
    # 2. VectorDB에서 유사한 Style Profile 검색 (Similarity Search)
    # 3. RDB에서 메타데이터 필터링 (예: 부서명, 작성자명 등)
    
    query_lower = query.lower()
    matched_results = []

    # Mock Search: 키워드 매칭 방식으로 시뮬레이션
    for key, style_content in STYLE_DATABASE.items():
        # 쿼리에 키워드가 포함되어 있거나, 키워드가 쿼리의 일부인 경우 (간단한 매칭)
        if key in query_lower:
             matched_results.append(f"[{key} 스타일 가이드]\n{style_content}")
    
    if matched_results:
        # 여러 스타일이 매칭될 경우 병합하여 반환
        return "\n\n".join(matched_results)
    
    return "" # 검색 결과 없음

@tool
def recommend_style_by_content(document_snippet: str) -> str:
    """
    문서의 내용(Snippet)을 분석하여 가장 적합한 스타일 가이드를 자동으로 추천합니다.
    문서의 성격(보고서, 이메일, 기술문서 등)을 파악하여 스타일을 매칭합니다.
    """
    # Mock Logic: 실제로는 LLM 분류 모델을 사용하거나 임베딩 유사도를 비교해야 합니다.
    snippet_lower = document_snippet.lower()
    
    recommended_key = "보고서" # 기본값
    
    if any(k in snippet_lower for k in ["def ", "class ", "import ", "api", "function", "code"]):
        recommended_key = "개발팀"
    elif any(k in snippet_lower for k in ["안녕하세요", "참조", "드림", "올림", "dear", "best regards"]):
        recommended_key = "이메일"
    elif any(k in snippet_lower for k in ["광고", "홍보", "이벤트", "혜택", "!", "고객님"]):
        recommended_key = "마케팅"
        
    # DB에서 해당 키의 스타일 정보를 가져옴
    style_content = STYLE_DATABASE.get(recommended_key, "")
    if style_content:
        return f"[자동 추천: {recommended_key} 스타일]\n{style_content}"
    
    return ""