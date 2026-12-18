"""Settings from the environment (and ../.env in dev)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str = "postgresql+asyncpg://jobs:jobs@localhost:5447/jobs"
    rabbitmq_url: str = "amqp://jobs:jobs@localhost:5674/"
    opensearch_url: str = "http://localhost:9202"
    api_port: int = 8000
    web_origin: str = "http://localhost:5174"

    # Crawler politeness
    user_agent: str = "JobCrawlerBot/0.1 (+https://github.com/your-name/job-crawler)"
    min_delay_seconds: float = 2.0  # per host, raised further by robots.txt Crawl-delay
    request_timeout_seconds: float = 15.0
    max_pages_per_run: int = 200
    worker_concurrency: int = 4

    # Origin the demo board is served from (the API itself, see app/main.py)
    public_base_url: str = "http://localhost:8000"


@lru_cache
def settings() -> Settings:
    return Settings()
