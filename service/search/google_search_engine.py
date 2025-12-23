import requests

from core.interface import AbstractGoogleEngine
from core.config import settings

class GoogleSearchEngine(AbstractGoogleEngine):
    def __init__(self):
        self.GOOGLE_SEARCH_URL = settings.GOOGLE_SEARCH_URL
        self.GOOGLE_SEARCH_API_KEY = settings.GOOGLE_SEARCH_API_KEY
        self.GOOGLE_SEARCH_ENGINE_ID = settings.GOOGLE_SEARCH_ENGINE_ID

    def search_custom(self, query)->dict:
        url = self.GOOGLE_SEARCH_URL
        params = {
            "key": self.GOOGLE_SEARCH_API_KEY,
            "cx": self.GOOGLE_SEARCH_ENGINE_ID,
            "q": query
        }
        response = requests.get(url, params = params)
        return response.json()