import requests

from core.config import settings

GOOGLE_API_KEY = settings.GOOGLE_SEARCH_API_KEY
GOOGLE_ENGINE_ID = settings.GOOGLE_SEARCH_ENGINE_ID
GOOGLE_SEARCH_URL = settings.GOOGLE_SEARCH_URL

def get_google_search_site_list_repo(query:str)->dict:
    params = {
        "key": GOOGLE_API_KEY,
        "cx": GOOGLE_ENGINE_ID,
        "q": query
    }
    response = requests.get(GOOGLE_SEARCH_URL, params=params)
    return response.json()