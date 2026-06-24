from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str
    ASYNC_DATABASE_URL: str
    REDIS_URL: str = "redis://redis:6379/0"
    GROQ_API_KEY: str
    GROQ_MODEL: str = "llama-3.1-8b-instant"
    CSV_STORAGE_PATH: str = "/app/csv_storage"

    class Config:
        env_file = ".env"


settings = Settings()
