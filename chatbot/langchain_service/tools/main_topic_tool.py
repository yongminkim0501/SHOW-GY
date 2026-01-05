import json, uuid
from typing import List, Any

from chatbot.prompts.prompt import generate_query_prompt, generate_main_topic_prompt
from chatbot.config.llm import fast_model
from core.exceptions import JsonDecoderErrorCall
from chatbot.langchain_service.repos import get_google_search_site_list_repo, get_jina_data, get_naver_list_repo


def get_naver_list(query: str)->List[str]:
    return get_naver_list_repo(query = query)

def get_google_list(query: str)->List[str]:
    response_dict_data = get_google_search_site_list_repo(query=query)

    links = [item.get("link") for item in response_dict_data]
    return links

def generate_search_query(document:str, query:str) -> str:
    prompt = generate_query_prompt
    chain = prompt | fast_model
    llm_response = chain.invoke({
        "document": document,
        "user_query": query
    })
    return llm_response.content

def get_url_content_by_jina(link_list)-> List[dict]:
    return get_jina_data(urls=link_list)

def generate_main_topic_sentence(main_topic, document_data):
    prompt = generate_main_topic_prompt
    chain = prompt | fast_model
    search_context = str(main_topic) if main_topic else "검색 결과가 없습니다."
    llm_response = chain.invoke({
        "main_topic": search_context,
        "document_data": document_data
    })
    return llm_response.content


def get_data_in_jina_list(jina_response_list: List[dict]) -> List[dict]:
    response_list = []

    for jina_response in jina_response_list:
        content = jina_response.get("content") or ""
        data_struct = {
            "title" : jina_response.get("title"),
            "content": content[:700],
            "url": jina_response.get("url")
        }
        response_list.append(data_struct)

    return response_list

def extract_final_response_sentence_candidate(final_response: dict)->List[dict]|Any:
    data_response_list = []
    try:
        clean_response = final_response.strip()
        if clean_response.startswith("```"):
            clean_response = clean_response.split("```")[1]
            if clean_response.startswith("json"):
                clean_response = clean_response[4:]

        raw_topics = json.loads(clean_response)

        for item in raw_topics:
            topic_text = item.get("topic")
            if topic_text:
                data_struct = {
                    "key_id": str(uuid.uuid4())[:8],
                    "main_topic_sentence": topic_text
                }
                data_response_list.append(data_struct)
    except json.JSONDecodeError as e:
        #return JsonDecoderErrorCall(detail=str(e))
        print(f"--- [DEBUG] LLM Raw Response: {final_response} ---")  # 이 로그를 확인해야 합니다.

        return [{
            "error": "파싱 에러",
            "detail": str(e)
        }]
    return data_response_list