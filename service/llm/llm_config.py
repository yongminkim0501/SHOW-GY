import os

from langchain_groq import ChatGroq

from core.config import Settings

groq_api_key = Settings.GROQ_API_KEY

if "GROQ_API_KEY" not in os.environ and 'groq_api_key' in locals():
    os.environ["GROQ_API_KEY"] = groq_api_key

main_model = ChatGroq(
            model="llama-3.3-70b-versatile",
            temperature=0
        )

fast_model = ChatGroq(
            model="llama-3.1-8b-instant",
            temperature=0
        )