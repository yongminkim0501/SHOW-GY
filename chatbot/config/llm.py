from langchain_groq import ChatGroq

from core.config import settings

heavy_model = ChatGroq(
    model=settings.HEAVY_MODEL,
    temperature=0
)

fast_model = ChatGroq(
    model=settings.LIGHT_MODEL,
    temperature=0
)