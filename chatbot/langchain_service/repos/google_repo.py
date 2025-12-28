import requests

from core.config import settings

GOOGLE_API_KEY = settings.GOOGLE_SEARCH_API_KEY
GOOGLE_ENGINE_ID = settings.GOOGLE_SEARCH_ENGINE_ID
GOOGLE_SEARCH_URL = settings.GOOGLE_SEARCH_URL

def get_google_search_site_list_repo(query:str)->dict:
    try:
        params = {
            "key": GOOGLE_API_KEY,
            "cx": GOOGLE_ENGINE_ID,
            "q": query
        }
        response = requests.get(GOOGLE_SEARCH_URL, params=params)

        if response.status_code != 200:
            print(f"🚨 Google API Error ({response.status_code}): {response.text}")
            return {}
        response_data = response.json()
        print(f"Response: {response.text}")
        return response_data.get("data")

    except Exception as e:
        return print(f"google error: {str(e)}")