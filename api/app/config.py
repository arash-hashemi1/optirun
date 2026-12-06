from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    env: str = "development"
    auth_provider: str = "dev"
    jwt_secret: str = "change-this-development-secret-key"
    database_url: str = "postgresql+asyncpg://optirun:optirun@localhost:5432/optirun"
    redis_url: str = "redis://localhost:6379/0"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
if settings.env == "production" and settings.auth_provider == "dev":
    raise RuntimeError("AUTH_PROVIDER=dev is forbidden when ENV=production")
