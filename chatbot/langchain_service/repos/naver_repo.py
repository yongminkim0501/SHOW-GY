import urllib.request
import json
from typing import Any

from core.config import settings
from core.exceptions import NaverAPIError, NaverAPINotItemError, InternalServerErrorByNaverPart

NAVER_ID = settings.NAVER_ID
NAVER_SECRET = settings.NAVER_SECRET
NAVER_URL = settings.NAVER_URL

def get_naver_list_repo(query:str) -> Any:
    try:
        encText = urllib.parse.quote(query)
        url = NAVER_URL + encText

        request = urllib.request.Request(url)
        request.add_header("X-Naver-Client-Id", NAVER_ID)
        request.add_header("X-Naver-Client-Secret", NAVER_SECRET)
        response = urllib.request.urlopen(request)
        rescode = response.getcode()

        if rescode == 200 :
            response_body = response.read()
            data = json.loads(response_body.decode('utf-8'))
            if "items" in data:
                return [item["link"] for item in data["items"]]
            return NaverAPINotItemError()
        else:
            return NaverAPIError(status_code=rescode)
    except Exception as e:
        return InternalServerErrorByNaverPart(detail=str(e))