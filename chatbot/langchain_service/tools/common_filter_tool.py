from openai import OpenAI

from core.config import settings

open_ai_client = OpenAI(api_key=settings.OPEN_AI_API_KEY)

def f_word_filtering(query: str):
    '''
    문서 문장 필터링과 query 필터링 모두 해당 함수를 사용하면 됨
    '''
    response = open_ai_client.moderations.create(input = query)
    results_data = response.results
    result = results_data[0]
    flag = result.flagged

    if flag : return True
    return False

'''
filter 함수로 만들어야 하는 것

1. 밴 word
2. 밴 context
'''