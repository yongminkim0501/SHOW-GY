from pydantic_settings import BaseSettings
import os
from dotenv import load_dotenv

load_dotenv()


class Settings(BaseSettings):
    API_V1_STR: str = "/api/v1"
    ENV: str = "local"  # "local" or "production"
    CORS_ORIGINS: str = "http://127.0.0.1:8000,http://localhost:3000,http://localhost:5173"
    DOCUMENT_DIR: str = ""
    IMAGE_DIR: str = ""

    @property
    def MEDIA_DIR(self) -> str:
        path = os.path.join(os.path.dirname(__file__), "../media")
        os.makedirs(path, exist_ok=True)
        return path

    @property
    def DOCUMENT_BASE_DIR(self) -> str:
        """문서 디렉토리 구조의 루트 (teams/{team_id}/pending|published|.../members/...)."""
        path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../document"))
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

    SMTP_SERVER: str
    MANAGER_EMAIL: str
    MANAGER_PASSWORD : str
    SMTP_PORT: int

    # 챗봇 통신 서버 메인 URL
    SERVER_URL: str

    # LlamaParse (PDF 추출, 선택 사항)
    LLAMA_CLOUD_API_KEY: str = ""

    # Anthropic Claude API (요약 서비스에서 직접 호출)
    ANTHROPIC_API_KEY: str = ""

    # /metrics 접근 허용 IP (콤마 구분). 기본은 localhost만.
    METRICS_ALLOWED_IPS: str = "127.0.0.1,::1"

    model_config = {"env_file": ".env", "case_sensitive": True, "extra": "ignore"}


settings = Settings()