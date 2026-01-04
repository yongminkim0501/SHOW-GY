from langchain_core.tools import tool

from chatbot.langchain_service.repos.google_repo import get_google_search_site_list_repo
from chatbot.langchain_service.repos.naver_repo import get_naver_list_repo

@tool
def search_url(query: str):
    '''
    사용자가 원하는 질문을 검색하기 위하여 사용하는 도구입니다. 응답으로 URL dict를 반환해주기 때문에 URL을 통하여 content를 가져올 함수를 호출해야 합니다.
    :param query: 사용자 질문
    :return: 사용자 질문에 대한 URL
    '''
    google_search_url_dict : dict = get_google_search_site_list_repo(query = query)
    naver_search_url_dict: dict = get_naver_list_repo(query = query)