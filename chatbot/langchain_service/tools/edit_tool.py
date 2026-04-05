from typing import List

from langchain_core.output_parsers import JsonOutputParser

from chatbot.config.llm import fast_model
from chatbot.prompts.prompt import edit_prompt


# 1. 함수 선언을 async def로 변경
async def edit_tool_by_negative_sentence_not_reason(
    original_document_list: List[str],
    negative_data: List[dict],
    style_profile: str = "",
) -> \
List[str]:
    # reason을 의도적으로 배제시켰기 때문에 고도화 과정에서 Reason을 신경 써야함
    parser = JsonOutputParser()
    chain = edit_prompt | fast_model | parser

    # 2. ainvoke 앞에 await를 추가하여 비동기 실행 결과를 기다립니다.
    response_data = await chain.ainvoke({
        "original_document": original_document_list,
        "negative_data": negative_data,
        "style_profile": style_profile or "",
    })
    '''
    response_struct
    [
    {
        sentence_idx: "바꾼 문장 번호",
        editted_sentence: "바꾼 문장"
    },...
    ]
    '''
    return response_data
