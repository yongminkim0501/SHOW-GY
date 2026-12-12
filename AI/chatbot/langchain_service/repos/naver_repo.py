import httpx
import json
import urllib.parse
from typing import Any

from core.config import settings
from core.exceptions import NaverAPIError, NaverAPINotItemError, InternalServerErrorByNaverPart

NAVER_ID = settings.NAVER_ID
NAVER_SECRET = settings.NAVER_SECRET
NAVER_URL = settings.NAVER_URL


# 1. 함수를 async def로 변경
async def get_naver_list_repo(query: str) -> list[str]:
    """Naver Search API 호출. 실패 시 빈 리스트 반환."""
    try:
        encText = urllib.parse.quote(query)
        url = NAVER_URL + encText

        headers = {
            "X-Naver-Client-Id": NAVER_ID,
            "X-Naver-Client-Secret": NAVER_SECRET
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(url, headers=headers)

            if response.status_code != 200:
                print(f"[Naver] API 에러: {response.status_code}")
                return []

            data = response.json()
            if "items" in data:
                return [item["link"] for item in data["items"] if "link" in item]
            return []

    except Exception as e:
        print(f"[Naver] 요청 실패: {e}")
        return []