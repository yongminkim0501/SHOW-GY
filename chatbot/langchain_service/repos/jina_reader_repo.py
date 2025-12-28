import requests
from typing import List, Any

def get_jina_data(urls: List[str])->List[dict] | Any:
    jina_urls = []
    for url in urls:
        jina_url = f"https://r.jina.ai/{url}"
        jina_urls.append(jina_url)

    headers = {
        # "Authorization": "jina API 키 환경 변수 값 들어가야 함"
    }
    response_list = []
    try:
        for jina_url in jina_urls:
            response = requests.get(jina_url, headers=headers)
            if response.status_code == 200:
                response_list.append(response)
            else:
                return f"Error: {response.status_code}"
        return response_list
    except Exception as e:
        return str(e)

def get_jina_title(jina_object):
    return jina_object.get("title")

def get_jina_title_list(jina_object_list : List[dict])->List[str]:
    title_list = []
    for idx in range (len(jina_object_list)):
        jina_object = jina_object_list[idx]
        title = jina_object.get("title")
        title_list.append(title)
    return title_list

def get_jina_url(jina_object):
    return jina_object.get("url")

def get_jina_url_list(jina_object_list : List[dict])->List[str]:
    url_list = []
    for idx in range (len(jina_object_list)):
        jina_object = jina_object_list[idx]
        url = jina_object.get("url")
        url_list.append(url)
    return url_list

def get_jina_description(jina_object):
    return jina_object["description"]

def get_jina_description_list(jina_object_list: List[dict])->List[dict]:
    description_list = []
    for idx in range (len(jina_object_list)):
        jina_object = jina_object_list[idx]
        description = jina_object.get("description")
        description_list.append(description)

    return description_list