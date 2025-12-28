import requests

from core.config import settings
from core.exceptions import GoogleAPIError, InternalServerErrorByGooglePart

GOOGLE_API_KEY = settings.GOOGLE_SEARCH_API_KEY
GOOGLE_ENGINE_ID = settings.GOOGLE_SEARCH_ENGINE_ID
GOOGLE_SEARCH_URL = settings.GOOGLE_SEARCH_URL

def get_google_search_site_list_repo(query:str)->dict|GoogleAPIError|InternalServerErrorByGooglePart:
    try:
        clean_query = query.replace("\n", " ").replace("**", "").strip()
        params = {
            "key": GOOGLE_API_KEY,
            "cx": GOOGLE_ENGINE_ID,
            "q": clean_query
        }
        response = requests.get(GOOGLE_SEARCH_URL, params=params)

        if response.status_code != 200:
            return GoogleAPIError(status_code = response.status_code, detail=f"Google API Error ({response.status_code}): {response.text}")
        response_data = response.json()
        return response_data.get("items")

    except Exception as e:
        return InternalServerErrorByGooglePart(detail=str(e))