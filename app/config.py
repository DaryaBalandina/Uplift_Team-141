from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки сервиса. Читаются из переменных окружения и файла .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://uplift@localhost:5432/uplift"
    model_path: str = "api/uplift_model.joblib"
    jwt_secret_key: str | None = None
    jwt_access_token_expire_minutes: int = Field(default=30, gt=0)


settings = Settings()
