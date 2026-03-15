from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://recsys:recsys_dev@localhost:5432/recommendations"
    redis_url: str = "redis://localhost:6379/0"
    kafka_bootstrap_servers: str = "localhost:9092"
    environment: str = "development"

    model_config = {"env_file": ".env"}


settings = Settings()
