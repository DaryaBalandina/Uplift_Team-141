from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки сервиса. Читаются из переменных окружения и файла .env."""

    model_config = SettingsConfigDict(
        env_file=(".env.example", ".env"),
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://uplift:change-me@localhost:5432/uplift"
    model_path: str = "artifacts/model.cbm"
    jwt_secret_key: str | None = None
    jwt_access_token_expire_minutes: int = Field(default=30, gt=0)


settings = Settings()
