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
        async with httpx.AsyncClient() as client:
            for jina_url in jina_urls:
                headers = {
                    "Accept": "application/json",
                    "X-Target-Url": jina_url,
                    "Authorization": f"Bearer {settings.JINA_API_KEY}"
                }
                response = await client.get(target_url, headers=headers, timeout=20.0)

                if response.status_code == 200:
                    response_list.append(response.json())
                else:
                    # 로그를 찍어 실제 에러 내용을 확인합니다 (중요!)
                    print(f"JINA API ERROR LOG: {response.status_code} - {response.text}")
                    # 에러 객체를 리턴하지 말고 예외를 던집니다.
                    raise JinaAPIError(status_code=response.status_code, detail=response.text)

        return response_list

    except JinaAPIError as e:
        # 에러가 나면 호출부에서 루프가 터지지 않게 빈 리스트를 주거나,
        # 상위에서 처리하도록 raise를 유지합니다.
        print(f"Handled Jina Error: {e.detail}")
        return [] # 빈 리스트를 리턴하면 상위 for문이 안전하게 넘어갑니다.
    except Exception as e:
        print(f"Internal Server Error: {str(e)}")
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