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
async def get_naver_list_repo(query: str) -> Any:
    try:
        encText = urllib.parse.quote(query)
        url = NAVER_URL + encText

        headers = {
            "X-Naver-Client-Id": NAVER_ID,
            "X-Naver-Client-Secret": NAVER_SECRET
        }

        # 2. urllib.request 대신 비동기 httpx 클라이언트 사용
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url, headers=headers)
            rescode = response.status_code

            if rescode == 200:
                # 3. 비동기적으로 응답 데이터 처리
                data = response.json()
                if "items" in data:
                    return [item["link"] for item in data["items"]]
                return NaverAPINotItemError()
            else:
                return NaverAPIError(status_code=rescode)

    except Exception as e:
        return InternalServerErrorByNaverPart(detail=str(e))