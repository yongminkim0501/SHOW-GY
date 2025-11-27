import os

from langchain_groq import ChatGroq

from core.config import settings

os.environ["GROQ_API_KEY"] = settings.GROQ_API_KEY

groq = ChatGroq(
    model = "llama-3.3-70b-versatile",
    temperature=0
)