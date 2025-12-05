import os

from langchain_groq import ChatGroq

from core.config import Settings

groq_api_key = Settings.GROQ_API_KEY

if "GROQ_API_KEY" not in os.environ and 'groq_api_key' in locals():
    os.environ["GROQ_API_KEY"] = groq_api_key

llm_heavy = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0
)

llm_light = ChatGroq(
    model="llama-3.1-8b-instant",
    temperature=0
)