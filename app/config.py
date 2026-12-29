"""Runtime settings, read from environment variables (12-factor)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DATA_", extra="ignore")

    database_url: str | None = None          # None: in-memory store (tests, local demo)
    model_provider: str = "offline"          # the lineage assistant is deterministic; no LLM in the core path
    publish_to_aws: bool = False             # True: also write context records to DynamoDB and raw files to S3
    aws_region: str = "us-east-1"
    context_table: str = "agent-context"
    raw_bucket: str = "agent-data-raw-zone"
    freshness_hours: float = 1.0             # PRD: pipeline freshness within 1 hour for test sources


@lru_cache
def get_settings() -> Settings:
    return Settings()
