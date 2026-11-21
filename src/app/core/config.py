"""Cau hinh doc tu bien moi truong (12-factor)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"

    # LLM
    llm_api_key: str = ""
    llm_base_url: str = "https://api.anthropic.com/v1/"
    llm_model: str = "claude-sonnet-5-5"
    llm_fallback_models: str = ""
    llm_max_retries: int = 3
    llm_total_timeout: int = 45

    # Embedding
    embed_model: str = "BAAI/bge-m3"
    embed_dim: int = 1024

    # Postgres
    postgres_user: str = "advisor"
    postgres_password: str = "advisor"
    postgres_db: str = "advisor"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    @property
    def fallback_models(self) -> list[str]:
        return [m.strip() for m in self.llm_fallback_models.split(",") if m.strip()]

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
