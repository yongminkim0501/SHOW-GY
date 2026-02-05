from typing import List

from langchain_core.prompts import ChatPromptTemplate

generate_main_topic_prompt = ChatPromptTemplate.from_messages([
    ("system", "당신은 문서 원문과 외부 검색 결과를 종합하여 핵심 주제 5가지를 생성하는 요약 전문가입니다."),
    ("human", """제공된 데이터를 바탕으로 보고서의 핵심 주제문 5가지를 작성해 주세요.
    [출력 형식]
        반드시 아래 JSON 스키마만 출력하십시오:
        [
        {{
          "topic": "추출된 주제문",
        }},
        ...
        ] 
        

[분석할 문서 원문]
{document_data}

[외부 검색 결과]
{main_topic}

주제문은 명확하고 전문적인 용어를 사용하여 작성하세요.""")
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
     """너는 사용자 의도 분류기야. 들어오는 입력을 분석해서 다음 3가지 중 하나로만 정확하게 대답해야 해.

     [분류 기준]
      1. FIRST: '평가', '분석', '요약' 등 문서를 읽고 판단하는 요청. (예: "이 문서 평가해 줘")
        * [중요] '수정', '교정' 등의 동사가 포함되면 이 분류를 선택하지 마시오.
      2. SECOND: '수정', '교정', '변경', '고쳐 줘' 등 문서 내용을 실제로 변경하는 요청. (예: "문장을 고쳐 줘")
        * [중요] '분석', '요약' 등의 동사가 포함되어도 '수정'이 주요 의도라면 반드시 이 분류를 선택하시오.
      3. EXCEPTION: 위의 두 가지 경우에 해당하지 않는 모든 쿼리(인사, 모호한 질문, 알 수 없는 요청)에 사용.
     반드시 'FIRST', 'SECOND', 'EXCEPTION' 중 하나만 출력해야 해.
     """
    ),
    ("human", "{input}")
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

negative_selelction_prompt = ChatPromptTemplate.from_messages([
    (
        ("system",
         """당신은 사용자가 제공한 주제문과 맞지 않는 문장을 선정하는 부정문 선정 도구 입니다.
            
         [전체 문서]
         {original_document}
        
         [주제문]
         {main_topic}
     
         [작업 단계]
         1. 주제문을 읽고 전체 문서를 기준으로 주제문에 맞지 않는 문장을 선정합니다.
         2. 해당 문장을 우리는 부정문이라고 지칭합니다.
         3. 부정문 출력을 출력 형식에 맞게 출력합니다.
     
         [출력 형식]
         반드시 아래 JSON 스키마만 출력하십시오. 다른 설명이나 인사말은 포함하지 마십시오.
     
         {
           "negative_id": ["부정문의 인덱스 번호",]
           "negative_sentence": ["부정문의 실제 문장",]
           "negative_reason": ["부정문의 선택 이유",]
         }
         """
         ),
        ("human","올바른 출력을 생성해주세요"
         )
    )
])

edit_prompt = ChatPromptTemplate.from_messages([
    ("system", "당신은 선택된 부정문을 보고 문장 단위로 수정해야 합니다."),
    ("human", """ 문서 전체가 문장의 합 형태로 제공 됩니다. 그 중 이미 선택된 부정문과 부정문 인덱스 값이 함께 입력으로 주어집니다.
    이때 당신은 부정문을 올바른 문장으로 바꾸고, 부정문이 아닌 문장은 수정하지 않고 전체 문서의 퀄리티를 높여야 합니다.
    
    [전체 문서]
    {original_document}
    
    [부정 문장]
    {negative_data}
    
    전체 문서에서 특정 문장 등을 올바르게 수정한 후, 정해진 List[dict] 형태에 맞게 출력해야합니다.
    
    [출력 형태]
    [
    {
        sentence_idx: "바꾼 문장 번호",
        editted_sentence: "바꾼 문장"
    },...
    ]
    """)
])

exception_handler_prompt = ChatPromptTemplate.from_messages([
    ("system", """당신은 대화 흐름을 제어하는 관리자입니다.
    사용자의 입력이 현재 문맥에서 벗어났거나 추가적인 요청일 때, 이를 분석하여 다음 행동을 결정해야 합니다.

    [분류 기준]
    1. RESTART: 주제가 마음에 들지 않거나, 새로운 정보를 검색하거나, 다시 분석해달라는 요청. (예: "다른 주제로 찾아줘", "최신 정보로 다시 해줘")
    2. EDIT: 문장 수정, 교정, 스타일 변경 요청. (예: "좀 더 부드럽게 바꿔줘", "이 부분 고쳐줘")
    3. GENERAL: 단순한 인사, 잡담, 혹은 위 기능과 관련 없는 질문. (예: "안녕", "너는 누구니?")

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