from langchain_core.tools import tool
from langchain_core.output_parsers import StrOutputParser

from chatbot.prompts.prompt import topic_prompt, first_step_llm_promp
from chatbot.core.llm import fast_model

@tool
def get_topic_sentence(input_document: str) -> str:
    '''
    주제문을 찾기 위한 함수입니다. 문서 내용을 입력받아 핵심 주제문을 반환합니다.
    input 파라미터 : input_document (분석할 텍스트 원문)
    '''
    try:
        topic_sentence_chain = topic_prompt | fast_model | StrOutputParser()

        topic_sentence = topic_sentence_chain.invoke({"text": input_document})
        result = topic_sentence.strip()

        return result
    except Exception as e:
        error_msg = f"체인 실행 중 오류 발생: {e}"
        return error_msg

@tool
def check_ban_list(input_document: str) -> str:
    '''
    ban_list 배열 중에 사용 하지 말아야 하는 단어가 있는 지를 체크 하는 함수입니다.
    input 파라미터 : input_document (분석할 텍스트 원문)
    '''
    try:
        return ""
    except Exception as e:
        error_msg = f"Ban_list를 불러오는 과정에서 오류 발생{e}"
        return error_msg

@tool
def type_check_agent(input_document: str) -> str:
    '''
    입력을 분석하여 어떤 agent를 호출할 것인지 체크 하는 함수입니다.
    input 파라미터 : input_document (분석할 질문)
    '''
    try:
        type_check = first_step_llm_promp | fast_model | StrOutputParser()

        output_data = type_check.invoke({input_document})
        return output_data.strip()

    except Exception as e:
        error_msg = f"에러 발생 : {e}"
        return error_msg

light_tools = [get_topic_sentence, check_ban_list, type_check_agent]

