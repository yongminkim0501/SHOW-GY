from langchain.tools import tool
from langchain_core.output_parsers import StrOutputParser

from core.exceptions import ChainRunningError
from service.llm.prompt_structure import topic_prompt

@tool
def get_topic_sentence(self, input_document: str) -> str:
    '''
    주제문을 찾기 위한 함수입니다. 문서 내용을 입력받아 핵심 주제문을 반환합니다.
    input 파라미터 : input_document (분석할 텍스트 원문)
    '''
    try:
        topic_sentence_chain = topic_prompt | self.fast_model | StrOutputParser()

        topic_sentence = topic_sentence_chain.invoke({"text": input_document})
        result = topic_sentence.strip()

        print(f"\n[Tool 내부 실행]")
        print(f"**추출된 주제문:** {result}")

        return result

    except Exception as e:
        raise ChainRunningError(detail=str(e))

tools = [get_topic_sentence]
