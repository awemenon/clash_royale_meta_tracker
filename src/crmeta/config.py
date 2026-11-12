"""Runtime configuration, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_API_BASE_URL = "https://api.clashroyale.com/v1"


@dataclass(frozen=True)
class Settings:
    api_token: str
    database_url: str
    api_base_url: str = DEFAULT_API_BASE_URL
    # "pathoflegend" (ranked ladder, recommended) or "trophies" (trophy road).
    ranking_source: str = "pathoflegend"
    location_id: str = "global"
    top_n: int = 1000
    concurrency: int = 8
    max_requests_per_second: float = 15.0
    request_timeout_s: float = 20.0
    max_retries: int = 5

    @classmethod
    def from_env(cls) -> "Settings":
        token = os.environ.get("CR_API_TOKEN", "")
        db = os.environ.get("DATABASE_URL", "")
        if not token:
            raise RuntimeError("CR_API_TOKEN is not set")
        if not db:
            raise RuntimeError("DATABASE_URL is not set")
        return cls(
            api_token=token,
            database_url=db,
            api_base_url=os.environ.get("CR_API_BASE_URL", DEFAULT_API_BASE_URL).rstrip("/"),
            ranking_source=os.environ.get("CR_RANKING_SOURCE", "pathoflegend"),
            location_id=os.environ.get("CR_LOCATION_ID", "global"),
            top_n=int(os.environ.get("CR_TOP_N", "1000")),
            concurrency=int(os.environ.get("CR_CONCURRENCY", "8")),
            max_requests_per_second=float(os.environ.get("CR_MAX_RPS", "15")),
        )
