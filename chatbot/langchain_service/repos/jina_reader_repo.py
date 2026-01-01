import requests
import urllib.parse
from typing import List, Any

from core.config import settings
from core.exceptions import JinaAPIError, InternalServerErrorByJinaPart


def get_jina_data(urls: List[str])->List[dict] | Any:
    jina_urls = []
    target_url = "https://r.jina.ai/"

    for url in urls:
        safe_url = urllib.parse.quote(url)
        jina_url = f"https://r.jina.ai/{safe_url}"
        jina_urls.append(jina_url)

    response_list = []

    try:
        for jina_url in jina_urls:
            headers = {
                "Accept": "application/json",
                "X-Target-Url": jina_url,
                "Authorization": f"Bearer {settings.JINA_API_KEY}"
            }
            response = requests.get(target_url, headers=headers, timeout=10)
            if response.status_code == 200:
                response_list.append(response.json())
            else:
                return JinaAPIError(status_code = response.status_code, detail=response.text)
        return response_list
    except Exception as e:
        return InternalServerErrorByJinaPart(detail=str(e))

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