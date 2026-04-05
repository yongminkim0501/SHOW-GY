from pydantic_settings import BaseSettings
import os
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    API_V1_STR: str = "/api/v1"
    ENV: str = "local"
    CORS_ORIGINS: str = "*"

    @property
    def MEDIA_DIR(self) -> str:
        path = os.path.join(os.path.dirname(__file__), "../media")
        os.makedirs(path, exist_ok=True)
        return path

    @property
    def LOG_DIR(self) -> str:
        path = os.path.join(os.path.dirname(__file__), "../log")
        os.makedirs(path, exist_ok=True)
        return path

    # MariaDB
    MARIADB_HOST: str
    MARIADB_PORT: str
    MARIADB_USERNAME: str
    MARIADB_PASSWORD: str
    MARIADB_DATABASE: str

    @property
    def MARIADB_URL(self) -> str:
        return (f'mariadb+pymysql://{self.MARIADB_USERNAME}:{self.MARIADB_PASSWORD}'
                f'@{self.MARIADB_HOST}:{self.MARIADB_PORT}'
                f'/{self.MARIADB_DATABASE}?charset=utf8mb4')

    # Redis
    REDIS_HOST: str
    REDIS_PORT: int
    REDIS_PASSWORD: str
    REDIS_DB: int
    REDIS_SSL: bool

    @property
    def REDIS_URL(self) -> str:
        protocol = "rediss" if self.REDIS_SSL else "redis"

        if self.REDIS_PASSWORD:
            return f"{protocol}://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
        else:
            return f"{protocol}://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    ALGORITHM : str
    SECRET_KEY : str
    ACCESS_TOKEN_EXPIRE_MINUTES : int
    REFRESH_TOKEN_EXPIRE_MINUTES : int

    GROQ_API_KEY : str

    HEAVY_MODEL: str = "llama-3.3-70b-versatile"
    LIGHT_MODEL: str = "llama-3.1-8b-instant"

    EXPIRY_TIME_SECONDS: int = 86400

    # Google Search Engine
    GOOGLE_SEARCH_API_KEY: str
    GOOGLE_SEARCH_ENGINE_ID: str
    GOOGLE_SEARCH_URL: str

    # Naver Search Engine
    NAVER_ID: str
    NAVER_SECRET: str
    NAVER_URL: str

    # JINA API
    JINA_API_KEY: str

    # OPENAI API
    OPEN_AI_API_KEY : str

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()