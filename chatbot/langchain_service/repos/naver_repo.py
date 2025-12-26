import urllib.request
from typing import Any

from core.config import settings

NAVER_ID = settings.NAVER_ID
NAVER_SECRET = settings.NAVER_SECRET
NAVER_URL = settings.NAVER_URL

def get_naver_list_repo(query:str) -> Any:
    encText = urllib.parse.quote(query)
    url = NAVER_URL + encText

    request = urllib.request.Request(url)
    request.add_header("X-Naver-Client-Id", NAVER_ID)
    request.add_header("X-Naver-Client-Secret", NAVER_SECRET)
    response = urllib.request.urlopen(request)
    rescode = response.getcode()

    if rescode == 200 :
        response_body = response.read()
        data = response_body.decode('utf-8')
        return data
    else:
        return str(rescode)