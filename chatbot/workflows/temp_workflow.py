from langchain_community.document_loaders import PyMuPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import FAISS
from langchain_core.prompts import ChatPromptTemplate
from langchain.agents import AgentExecutor, create_openai_functions_agent
from langchain.tools import tool

from chatbot.states.state import LangGraphState


async def context_by_query():
    '''
    LLM에게 판단 or 수행하기 위한 context 수행 용
    RDB를 호출할 수도, Vector DB를 호출할 수도 있음
    -> 검색을 추가적으로 요청할 수도 있음.
    llm 에게 판단을 맡겨야 하는 부분
    1. Html 파일로 재조립
    2. VectorDB, RDB를 호출 해야 하나? -> 어느 시점에 왜?
    '''
    return 0

async def create_rag_(pdf_path):
    loader = PyMuPDFLoader(pdf_path)
    docs = loader.load()
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=400,  # 청크 사이즈 조절
        chunk_overlap=100,  # 오버랩 조절
        length_function=len,
        separators=["\n\n", "\n", " ", ""]
    )
    split_documents = text_splitter.split_documents(docs)

    embeddings = OpenAIEmbeddings()
    vectorstore = FAISS.from_documents(documents=split_documents, embedding=embeddings)

    retriever = vectorstore.as_retriever(
        search_type="similarity",
        search_kwargs={"k": 3}
    )
    return retriever

template = """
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
@tool
async def get_retrieved_elements(retriever, query) -> list:
    return retriever.invoke(query)

using_tools = [get_retrieved_elements]

async def response_node(state: LangGraphState):
    response_type = state.response_type

    prompt = ChatPromptTemplate.from_messages([
        ("system",template),
        ("human", "{input}"),
        ("placeholder","{agent_scratchpad}"),
    ])
    llm = ChatOpenAI(model_name= "gpt-4o", temperature = 0)
    agent = create_openai_functions_agent(llm, using_tools, prompt)

"""
기능 구분 , 마크다운 문법 : 데이터 , Quill HTML 출력 문법 (조립 규격) , 특이사항
제목 (H1) , # Blue Moon , <h1>Blue Moon</h1> , 블록 요소
제목 (H2) , ## 가수 : 엔플라잉 , <h2>가수 : 엔플라잉</h2> , 블록 요소
제목 (H3) , ### 글쓴이 : 박성철,<h3>글쓴이 : 박성철</h3> , 블록 요소
불렛 리스트 , - 중요! , "<ol><li data-list=""bullet"">중요!</li></ol>" , <ul> 대신 <ol> 사용
숫자 리스트 , 1. 초코파이 , "<ol><li data-list=""ordered"">초코파이</li></ol>" , "data-list=""ordered"" 속성 필수"
공백 라인 , (Enter) , <p><br></p> , 단순 <br>보다 권장되는 엔터 처리
굵게 , **텍스트** , <strong>푸르른 달에...</strong> , 인라인 스타일
밑줄 , (Underline) , <u>세상에 너와 나...</u> , 인라인 스타일
기울임 , (Italic) , <em>이 순간이 잠시라면</em> , 인라인 스타일
글자 색상 , (Red) , "<span style=""color: rgb(255, 0, 0);"">영원히...</span>" , 반드시 RGB 포맷 사용
가운데 정렬 , (Center) , "<p class=""ql-align-center"">너에게...</p>" , 클래스 기반 정렬

레벨,분류,태그 예시,역할
Level 1 (최외곽),Block , "<h1>, <p>, <ol><li>",문서의 구조와 구역을 결정
Level 2,Inline Style , "<strong>, <em>",텍스트의 강조 상태를 결정
Level 3,Decoration , "<u>, <s>, <a>",텍스트 위의 장식을 추가
Level 4 (최내곽),Attribute , "<span style=""..."">","글자 색상, 크기 등 세부 속성"
Level 5 (Leaf),Content , 순수 텍스트,실제 내용물

3. 트리를 합칠 때의 로직 (Inside-Out)
텍스트를 가져온다.
span(색상)이 있으면 감싼다.
u(밑줄)가 있으면 감싼다.
strong(굵게)이 있으면 감싼다.
마지막으로 h1이나 p(블록)로 최종 포장한다.

밑줄 + 빨간 글씨 -> 부정문 선정에서 사용 -> TempResponse로 Final Response로 응답 => 원래부터 이 상태로 저장하면 안됨
Content + RAG 문법 정보 + Original Document 정보 => 평소 응답
저 사용 문법 -> VectorDB로 검증 라인에서 사용(전체)

"""