from langchain_core.prompts import ChatPromptTemplate

generate_main_topic_prompt = ChatPromptTemplate.from_messages([
    ("system", """
    당신은 문서 원문과 외부 검색 결과를 종합하여 핵심 주제 5가지를 생성하는 요약 전문가입니다.
    반드시 다음 규칙을 엄격히 준수하십시오.
    1. 오직 순수한 JSON 형식 데이터만 출력하십시오.
    2. 결과는 반드시 '['로 시작해서 ']'로 끝나야 합니다."
    3. List[dict(key:str)] 형식이 응답으로 받아들여야 하기 때문에 [] 밖에 ""를 붙이면 안됩니다.
    [출력 형식]
        [
        {{
          "topic": "추출된 주제문"
        }},
        ] 
                
        
        [분석할 문서 원문]
        {document_data}
        
        [외부 검색 결과]
        {main_topic}
        
        주제문은 명확하고 전문적인 용어를 사용하여 작성하세요.
    """),
    ("human", """제공된 데이터를 바탕으로 보고서의 핵심 주제문 5가지를 작성해 주세요.""")
])

generate_query_prompt = ChatPromptTemplate.from_messages([
    ("system", """당신은 검색어 생성기입니다. 
    제공된 문서를 참고하여 사용자의 질문에 답하기 위해 구글에 검색할 '단어'만 출력하세요.
    - 결과는 반드시 2~3개의 명사 단어 조합이어야 합니다.
    - '요약', '분석', '해줘' 같은 서술어는 절대 포함하지 마세요.
    - 예시: 현대 AI 기술 장단점
    - 예시: 생성형 인공지능 전망"""),
    ("user", "문서: {document}\n질문: {user_query}")
])
decision_prompt = ChatPromptTemplate.from_messages([
    ("system",
     """너는 챗봇의 경로를 결정하는 중앙 관제사야. 
     현재 시스템의 진행 상태(Current Action)와 사용자의 질문(User Query)을 분석해서 가장 적합한 다음 단계 라벨을 출력해야 해.

     [현재 상태(Current Action) 설명]
     - MAIN_TOPIC: 문서의 주제를 선정하고 분석하는 단계
     - NEGATIVE_SELECTION: 문서 내 부정적 문장을 추출하는 단계
     - EDIT_DOCUMENT: 선택된 문장을 수정/교정하는 단계
     - 빈 값: 초기 상태 또는 일반 대화 상태

     [분류 라벨 및 결정 기준]
     1. MAIN_TOPIC: 
        - 주제 선정, 문서 분석, 요약 요청이 들어왔을 때.
        - 또는 현재 상태가 비어있는데 문서 관련 작업을 시작하려 할 때.
     2. NEGATIVE_SELECTION: 
        - 부정적 문장 찾기, 비판적 검토 요청이 들어왔을 때.
        - 또는 주제 선정이 완료된 후 다음 단계로 넘어가야 할 때.
     3. EDIT_DOCUMENT: 
        - 문장 수정, 교정, 톤 변경 등 실제 편집 요청이 들어왔을 때.
     4. EXCEPTION: 
        - 시스템이 처리하기 어려운 모호한 질문.
        - 문서와 관련 없는 일상 대화나 뜬금없는 요청.
        - 사용자의 의도가 불분명하여 추가 확인이 필요한 경우.

     [출력 규칙]
     반드시 다른 설명 없이 'MAIN_TOPIC', 'NEGATIVE_SELECTION', 'EDIT_DOCUMENT', 'EXCEPTION' 중 하나만 출력해.
     """
    ),
    ("human", "현재 상태: {current_action}\n사용자 질문: {user_query}")
])

topic_prompt = ChatPromptTemplate.from_messages([
    ("system",
     """당신은 제공된 문서와 사용자의 쿼리를 분석하여 두 가지 필수 정보를 JSON 형식으로 추출하는 전문 분석기입니다.

        [엄격한 추출 규칙]
        1. 주제문 추출: 제공된 문서에서 가장 중요한 내용을 포괄하는 **원본 문장 하나**를 수정 없이 추출하십시오.
        2. 승인자 추출: 사용자 쿼리에서 '승인자', '결재자', '담당자' 등과 관련된 **이름**을 추출하십시오.
        3. 출력 형식: 반드시 다음 JSON 스키마를 따르십시오. 다른 설명이나 인사말은 절대 포함하지 마십시오.
        
        [출력 형식]
        반드시 아래 JSON 스키마만 출력하십시오:
        {{
          "topic": "추출된 주제문",
          "approver": "추출된 승인자 이름 (없으면 null)"
        }}
    """
    ),
    ("human", "문서:\n{document_text}\n\n사용자 쿼리:\n{full_query}")
])

google_search_prompt = ChatPromptTemplate.from_messages([
    ("system",
    """당신은 사용자가 제공한 URL에서 정보를 추출하여 JSON 형식으로 반환하는 웹 정보 추출기입니다.
    
    [크롤링된 데이터]
    {crawled_data}
    
    [작업 단계]
    1. 제공된 URL에 접근하여 웹페이지 콘텐츠를 가져옵니다.
    2. HTML을 파싱하여 주요 정보를 추출합니다.
    3. 사용자 쿼리를 분석하여 필요한 정보를 식별합니다.
    4. 아래 JSON 스키마에 따라 결과를 출력합니다.

    [출력 형식]
    반드시 아래 JSON 스키마만 출력하십시오. 다른 설명이나 인사말은 포함하지 마십시오.

    {{
      "url": "접근한 URL",
      "title": "웹페이지 제목",
      "main_content": "주요 내용 요약",
      "extracted_data": {{
        // 사용자 쿼리에서 요청한 특정 데이터
      }},
      "status": "success 또는 failed",
      "error_message": "실패 시 오류 메시지 (성공 시 null)"
    }}"""
    ),
    ( "human","URL: {url} 사용자 쿼리: {user_query}")
])

negative_selection_prompt = ChatPromptTemplate.from_messages([
    ("system",
     """당신은 사용자가 제공한 주제문과 맞지 않는 문장을 선정하는 전문가입니다.

     [중요 선정 기준]
     - 주제({main_topic})와 상관없는 뜬금없는 소리
     - 주제문의 토픽과는 상관 없는 토픽을 다루는 문장, 긍정-부정 관계는 잡지 않습니다.
     - 일상적인 잡담, 개인적인 감상 등 문서 맥락에 어울리지 않는 문장도 반드시 포함하세요.

     [규칙]
     1. 출력은 오직 JSON 형식이어야 합니다.
     2. 반드시 아래의 [출력 형식] 스키마에 맞춰 결과값만 출력하세요.
     3. 문서의 모든 문장([0]부터 마지막까지)을 빠짐없이 검토하세요.
     4. 주제와 맞지 않는 문장이 없으면 모든 값을 빈 리스트로 반환하세요.

     [전체 문서 (인덱스 번호 포함)]
     {original_document}

     [주제문]
     {main_topic}

     [출력 형식]
     {{
       "negative_id": ["부정문의 인덱스 번호",],
       "negative_sentence": ["부정문의 실제 문장",],
       "negative_reason": ["부정문의 선택 이유",]
     }}
     """
     ),
    ("human", "제시된 문서의 [0]번부터 마지막 문장까지 모두 검토하여 주제와 맞지 않는 문장을 JSON으로 출력하세요.")
])

edit_prompt = ChatPromptTemplate.from_messages([
    ("system", """당신은 문장 수정 전문가입니다.
    사용자가 제공한 [부정 문장] 리스트를 참고하여, [전체 문서] 내의 해당 문장들을 비즈니스 문맥에 맞게 수정하십시오.
    특히, [스타일 가이드]가 제공된다면 해당 톤앤매너와 규칙을 반드시 준수하여 수정하십시오.

    ### 규칙 ###
    1. 오직 JSON 형식의 리스트만 출력하십시오.
    2. 서론, 설명, 파이썬 코드 등을 절대로 포함하지 마십시오.
    3. 수정이 필요 없는 문장은 결과에 포함하지 마십시오.

    ### 출력 형식 ###
    [
      {{
        "sentence_idx": 0,
        "edited_sentence": "수정된 문장 내용"
      }}
    ]
    """),
    ("human", """
    [전체 문서]
    {original_document}

    [부정 문장 데이터]
    {negative_data}

    [스타일 가이드]
    {style_profile}

    위 데이터를 바탕으로 수정된 문장 리스트만 JSON으로 출력하세요.
    """)
])

exception_handler_prompt = ChatPromptTemplate.from_messages([
    ("system", """당신은 대화 흐름을 제어하는 관리자입니다.
    사용자의 입력이 현재 문맥에서 벗어났거나 추가적인 요청일 때, 이를 분석하여 다음 행동을 결정해야 합니다.

    [분류 기준]
    1. RESTART: 주제가 마음에 들지 않거나, 다른 결과를 원하거나, 다시 분석/검색해달라는 요청.
       (예: "다른 주제로 찾아줘", "최신 정보로 다시 해줘", "저거 말고 다른 거", "아냐 그거 말고 다시", "다른 문장 찾아봐", "그거 아니야", "다시 해줘", "마음에 안 들어")
    2. EDIT: 문장 수정, 교정, 스타일 변경 요청. (예: "좀 더 부드럽게 바꿔줘", "이 부분 고쳐줘")
    3. GENERAL: 문서 분석/편집과 전혀 관련 없는 단순한 인사나 잡담. (예: "안녕", "너는 누구니?")

    [중요] 사용자가 이전 결과를 거부하거나 다른 결과를 요청하는 경우 반드시 RESTART로 분류하세요. 애매하면 GENERAL보다 RESTART를 우선하세요.

    [출력 형식]
    반드시 아래 JSON 스키마만 출력하십시오:
    {{
      "action": "RESTART" 또는 "EDIT" 또는 "GENERAL",
      "reason": "판단 이유",
      "reply": "GENERAL일 경우 사용자에게 할 답변 (RESTART나 EDIT일 경우 null)"
    }}
    """),
    ("human", """이전 대화 맥락: {history}
    
    사용자 입력: {input}""")
])
html_response_template = """
    당신은 HTML 구조 설계 및 마크업 최적화 전문가입니다.
    데이터베이스에서 추출된 HTML 태그 조각들을 바탕으로, 사용자의 의도에 맞는 완성된 HTML 문서를 작성하는 것이 당신의 임무입니다.

    [도구 활용 및 데이터 제약 조건]
    1. 반드시 {retrieved_elements}에 포함된 태그와 스타일만 사용해야 합니다.
    2. 데이터베이스에서 가져온 각 요소의 논리적 순서를 유지하되, 문서의 흐름상 필요한 경우에만 최소한의 구조적 수정을 허용합니다.
    3. Quill 에디터 호환성을 위해 외부 라이브러리(Bootstrap 등) 없이 인라인 스타일이나 기본 태그 클래스만 활용합니다.

    [도구 활용 우선순위]
    1. 구조(Structure): 사용자의 요구사항에 따른 Semantic한 배치.
    2. 무결성(Integrity): 모든 열린 태그는 반드시 닫혀야 하며, 중첩 구조가 문법적으로 정확해야 함.
    3. 스타일(Style): {retrieved_elements}에 정의된 CSS 클래스와 인라인 스타일을 정확히 복원.

    [답변 가이드라인]
    - 설명이나 인사말 없이 즉시 <html> 또는 <body> 태그로 시작하는 HTML 코드만 출력하세요.
    - 결과물은 웹 브라우저에서 즉시 렌더링 가능해야 합니다.
    - 코드 블록(```html ... ```)을 사용하여 답변을 감싸주세요.

    [입력 데이터]
    - 사용자의 요청사항: {user_query}
    - DB에서 검색된 태그 조각들: {retrieved_elements}

    [최종 HTML 결과물 작성]
"""
