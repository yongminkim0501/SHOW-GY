from typing import List

from chatbot.config.llm import fast_model
from chatbot.prompts.prompt import edit_prompt

def edit_tool_by_negative_sentence_not_reason(original_document_list:List[str], negative_data: List[dict])->List[dict]:
    # reason을 의도적으로 배제시켰기 때문에 고도화 과정에서 Reason을 신경 써야함
    chain = edit_prompt | fast_model
    response_data = chain.ainvoke({
        "original_document": original_document_list,
        "negative_data": negative_data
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