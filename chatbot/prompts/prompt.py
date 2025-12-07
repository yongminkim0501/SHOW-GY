from langchain_core.prompts import ChatPromptTemplate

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