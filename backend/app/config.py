from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql+asyncpg://novel:novel@localhost:5432/novel_analyzer"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # JWT
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # File upload
    upload_dir: str = "/app/uploads"
    max_file_size_bytes: int = 5 * 1024 * 1024  # 5MB

    # LLM API keys
    anthropic_api_key: str = ""
    moonshot_api_key: str = ""
    gemini_api_key: str = ""
    deepseek_api_key: str = ""

    # LLM endpoints (override via env). Moonshot operates two independent
    # tenants — api.moonshot.cn (China) and api.moonshot.ai (international).
    # API keys are not interchangeable between them, so the base URL must
    # match the tenant that issued the key.
    moonshot_base_url: str = "https://api.moonshot.cn/v1"

    # Worker
    stream_name: str = "novel:pipeline"
    consumer_group: str = "novel-workers"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
