"""Environment-driven configuration. Every value has a safe default for tests."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Config:
    table_live: str
    table_forecast: str
    table_tracked: str
    table_subs: str
    table_timetable: str
    table_ledger: str
    bucket: str
    model_version: str
    deploy_commit: str
    railradar_param: str
    railradar_base_url: str
    railradar_plan: str  # free | developer
    railradar_monthly_limit: int
    railradar_daily_limit: int  # developer plan daily cap; free tier derives it
    email_salt_param: str
    web_base_url: str
    topic_prefix: str
    poller_function: str
    bedrock_model_id: str
    bedrock_region: str
    alerts_enabled: bool
    region: str

    @classmethod
    def load(cls) -> "Config":
        return cls(
            table_live=_env("TABLE_LIVE", "fog-live-status"),
            table_forecast=_env("TABLE_FORECAST", "fog-forecast-cache"),
            table_tracked=_env("TABLE_TRACKED", "fog-tracked-trains"),
            table_subs=_env("TABLE_SUBS", "fog-subscriptions"),
            table_timetable=_env("TABLE_TIMETABLE", "fog-timetable"),
            table_ledger=_env("TABLE_LEDGER", "fog-ledger"),
            bucket=_env("BUCKET", "fog-mode-data"),
            model_version=_env("MODEL_VERSION", "baseline-v1"),
            deploy_commit=_env("DEPLOY_COMMIT", "dev"),
            railradar_param=_env("RAILRADAR_PARAM", "/fog-mode/railradar/api-key"),
            railradar_base_url=_env("RAILRADAR_BASE_URL", "https://api.railradar.in"),
            railradar_plan=_env("RAILRADAR_PLAN", "free"),
            railradar_monthly_limit=int(_env("RAILRADAR_MONTHLY_LIMIT", "500")),
            railradar_daily_limit=int(_env("RAILRADAR_DAILY_LIMIT", "0")),
            email_salt_param=_env("EMAIL_SALT_PARAM", "/fog-mode/app-secret"),
            web_base_url=_env("WEB_BASE_URL", "http://localhost:3000").rstrip("/"),
            topic_prefix=_env("TOPIC_PREFIX", "fog-"),
            poller_function=_env("POLLER_FUNCTION", ""),
            bedrock_model_id=_env("BEDROCK_MODEL_ID", ""),
            bedrock_region=_env("BEDROCK_REGION", _env("AWS_REGION", "ap-south-1")),
            alerts_enabled=_env("ALERTS_ENABLED", "true").lower() == "true",
            region=_env("AWS_REGION", "ap-south-1"),
        )
