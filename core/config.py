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

    # LLM 백엔드 선택: "groq" | "gemini" | "anthropic"
    LLM_PROVIDER: str = "gemini"

    # Groq용 모델
    GROQ_HEAVY_MODEL: str = "llama-3.3-70b-versatile"
    GROQ_LIGHT_MODEL: str = "llama-3.1-8b-instant"

    # Gemini용 모델 (무료 한도 1M TPM, 1500 RPD)
    # gemini-2.0-flash는 신규 사용자에게 닫혔으므로 2.5 계열 사용
    GEMINI_HEAVY_MODEL: str = "gemini-2.5-flash"
    GEMINI_LIGHT_MODEL: str = "gemini-2.5-flash"

    # 하위 호환 (기존 코드가 settings.HEAVY_MODEL을 참조해도 동작하도록)
    @property
    def HEAVY_MODEL(self) -> str:
        if self.LLM_PROVIDER == "gemini":
            return self.GEMINI_HEAVY_MODEL
        if self.LLM_PROVIDER == "anthropic":
            return self.ANTHROPIC_HEAVY_MODEL
        return self.GROQ_HEAVY_MODEL

    @property
    def LIGHT_MODEL(self) -> str:
        if self.LLM_PROVIDER == "gemini":
            return self.GEMINI_LIGHT_MODEL
        if self.LLM_PROVIDER == "anthropic":
            return self.ANTHROPIC_LIGHT_MODEL
        return self.GROQ_LIGHT_MODEL

    # Gemini API 키 (없으면 GOOGLE_SEARCH_API_KEY 재사용 — 같은 GCP 프로젝트인 경우)
    GOOGLE_API_KEY: str = ""

    @property
    def EFFECTIVE_GOOGLE_API_KEY(self) -> str:
        return self.GOOGLE_API_KEY or self.GOOGLE_SEARCH_API_KEY

    # OpenAI 모델 (model_router의 openai 백엔드용)
    OPENAI_CHAT_MODEL: str = "gpt-4o"
    OPENAI_MINI_MODEL: str = "gpt-4o-mini"

    # Anthropic Claude 모델 (model_router의 anthropic 백엔드용)
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_HEAVY_MODEL: str = "claude-sonnet-4-20250514"
    ANTHROPIC_LIGHT_MODEL: str = "claude-3-5-haiku-20241022"

    # Task 기반 모델 라우팅 (chatbot/config/model_router.py 참조)
    # 지원 백엔드: groq | gemini | openai | anthropic | internal
    MODEL_BACKEND_DEFAULT: str = "gemini"
    MODEL_BACKEND_DEFAULT_FAST: str = ""
    MODEL_BACKEND_DEFAULT_HEAVY: str = ""
    MODEL_BACKEND_DECISION: str = ""
    MODEL_BACKEND_SEARCH_QUERY: str = ""
    MODEL_BACKEND_MAIN_TOPIC: str = ""
    MODEL_BACKEND_NEGATIVE_SELECTION: str = ""
    MODEL_BACKEND_EDIT: str = ""
    MODEL_BACKEND_EDIT_FALLBACK: str = ""
    MODEL_BACKEND_EDITOR_DELTA: str = ""
    MODEL_BACKEND_FLEX_DOCUMENT: str = ""  # 자유 문서 질의/요약/수정 fallback. Claude 사용 시 "anthropic"
    MODEL_BACKEND_TITLE: str = ""  # OpenAI quota 소진으로 임시 default(gemini) fallback. 복구 시 "openai" 복원
    MODEL_BACKEND_HTML_RENDER: str = ""  # 동일
    MODEL_BACKEND_EXCEPTION: str = ""  # 동일

    MODEL_NAME_DEFAULT_FAST: str = ""
    MODEL_NAME_DEFAULT_HEAVY: str = ""
    MODEL_NAME_DECISION: str = ""
    MODEL_NAME_SEARCH_QUERY: str = ""
    MODEL_NAME_MAIN_TOPIC: str = ""
    MODEL_NAME_NEGATIVE_SELECTION: str = ""
    MODEL_NAME_EDIT: str = ""
    MODEL_NAME_EDIT_FALLBACK: str = ""
    MODEL_NAME_EDITOR_DELTA: str = ""
    MODEL_NAME_FLEX_DOCUMENT: str = ""
    MODEL_NAME_TITLE: str = ""
    MODEL_NAME_HTML_RENDER: str = ""
    MODEL_NAME_EXCEPTION: str = ""

    # 사내(internal) 모델 (model_router의 internal 백엔드용)
    INTERNAL_MODEL_BASE_URL: str = ""
    INTERNAL_MODEL_API_KEY: str = "test"
    INTERNAL_MODEL_NAME: str = ""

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
