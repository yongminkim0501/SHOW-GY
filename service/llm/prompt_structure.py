from langchain_core.prompts import ChatPromptTemplate

agent_prompt = ChatPromptTemplate.from_messages([
    ("system", "당신은 사용자의 요청을 듣고 주어진 '도구(tool)'를 사용하여 작업을 수행하는 유능한 비서입니다. 문서가 제공되면 'get_topic_sentence' 도구를 사용하여 주제문을 추출하세요. 최종 답변은 한국어로 하세요."),
    ("user", "{input}"),
    ("placeholder", "{agent_scratchpad}") # Agent의 중간 생각 과정을 담는 자리
])

topic_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        "당신은 주어진 텍스트에서 가장 핵심적인 '주제문' 하나만 추출하여 다른 설명 없이 그대로 출력하는 전문 추출기입니다. 절대 다른 텍스트를 추가하거나 설명을 덧붙이지 마세요."
    ),
    ("user", "다음 문서에서 주제문을 추출하세요:\n{text}")
])