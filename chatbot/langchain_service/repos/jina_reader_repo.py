import httpx
import urllib.parse
from typing import List, Any

from core.config import settings
from core.exceptions import JinaAPIError, InternalServerErrorByJinaPart


# 1. 메인 통신 함수를 async def로 변경
async def get_jina_data(urls: List[str]) -> List[dict] | Any:
    jina_urls = []
    target_url = "https://r.jina.ai/"

    for url in urls:
        # safe_url 가공 로직 유지
        safe_url = urllib.parse.quote(url, safe="")
        jina_url = f"https://r.jina.ai/{safe_url}"
        jina_urls.append(jina_url)

    response_list = []

    try:
        # 2. 비동기 HTTP 클라이언트 사용
        async with httpx.AsyncClient() as client:
            for jina_url in jina_urls:
                headers = {
                    "Accept": "application/json",
                    "X-Target-Url": jina_url,
                    "Authorization": f"Bearer {settings.JINA_API_KEY}"
                }
                # 3. requests.get 대신 await client.get 사용
                response = await client.get(target_url, headers=headers, timeout=20.0)

                if response.status_code == 200:
                    response_list.append(response.json())
                else:
                    return JinaAPIError(status_code=response.status_code, detail=response.text)

        return response_list
    except Exception as e:
        return InternalServerErrorByJinaPart(detail=str(e))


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