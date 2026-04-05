import httpx
import urllib.parse
from typing import List, Any

from core.config import settings
from core.exceptions import JinaAPIError, InternalServerErrorByJinaPart


# 1. 메인 통신 함수를 async def로 변경
async def get_jina_data(urls: List[str]) -> List[dict]:
    jina_urls = [f"https://r.jina.ai/{urllib.parse.quote(url, safe='')}" for url in urls]
    target_url = "https://r.jina.ai/"
    response_list = []

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            for jina_url in jina_urls:
                headers = {
                    "Accept": "application/json",
                    "X-Target-Url": jina_url,
                    "Authorization": f"Bearer {settings.JINA_API_KEY}"
                }
                try:
                    response = await client.get(target_url, headers=headers)
                    if response.status_code == 200:
                        response_list.append(response.json())
                    else:
                        print(f"[Jina] API 에러: {response.status_code} - URL: {jina_url}")
                except Exception as e:
                    print(f"[Jina] 개별 URL 실패: {jina_url} - {e}")

        return response_list

    except Exception as e:
        print(f"[Jina] 전체 요청 실패: {e}")
        return []

# 가공 함수들은 데이터가 이미 메모리에 있으므로 async를 붙이되 로직은 그대로 유지합니다.
async def get_jina_title(jina_object):
    return jina_object.get("title")


async def get_jina_title_list(jina_object_list: List[dict]) -> List[str]:
    title_list = []
    for jina_object in jina_object_list:
        title = jina_object.get("title")
        title_list.append(title)
    return title_list


async def get_jina_url(jina_object):
    return jina_object.get("url")


async def get_jina_url_list(jina_object_list: List[dict]) -> List[str]:
    url_list = []
    for jina_object in jina_object_list:
        url = jina_object.get("url")
        url_list.append(url)
    return url_list


async def get_jina_description(jina_object):
    return jina_object.get("description")


async def get_jina_description_list(jina_object_list: List[dict]) -> List[dict]:
    description_list = []
    for jina_object in jina_object_list:
        description = jina_object.get("description")
        description_list.append(description)
    return description_list