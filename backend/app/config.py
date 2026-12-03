"""Application settings, read once from environment variables (or backend/.env).

Everything tunable lives here so that limits and thresholds are documented in one
place and can be changed without touching the analysis code.
"""
import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


@dataclass
class Settings:
    # LLM
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "gemini").lower())
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-flash-latest"))
    gemini_fallback_models: list[str] = field(default_factory=lambda: [
        m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-flash-lite-latest,gemini-3.1-flash-lite").split(",") if m.strip()])
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", ""))
    groq_model: str = field(default_factory=lambda: os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"))
    llm_timeout: float = field(default_factory=lambda: _float("LLM_TIMEOUT_SECONDS", 30))
    llm_max_issues: int = field(default_factory=lambda: _int("LLM_MAX_ISSUES", 24))

    # Crawler
    max_pages: int = field(default_factory=lambda: _int("CRAWL_MAX_PAGES", 30))
    max_depth: int = field(default_factory=lambda: _int("CRAWL_MAX_DEPTH", 3))
    concurrency: int = field(default_factory=lambda: _int("CRAWL_CONCURRENCY", 3))
    crawl_delay: float = field(default_factory=lambda: _float("CRAWL_DELAY_SECONDS", 0.5))
    request_timeout: float = field(default_factory=lambda: _float("CRAWL_TIMEOUT_SECONDS", 12))
    link_check_limit: int = field(default_factory=lambda: _int("LINK_CHECK_LIMIT", 150))
    user_agent: str = "RSG-SEO-Audit-Bot/1.0 (+educational SEO audit)"

    # PageSpeed Insights (optional)
    enable_pagespeed: bool = field(default_factory=lambda: os.getenv("ENABLE_PAGESPEED", "false").lower() == "true")
    pagespeed_api_key: str = field(default_factory=lambda: os.getenv("PAGESPEED_API_KEY", ""))

    # Storage / web
    database_path: str = field(default_factory=lambda: os.getenv("DATABASE_PATH", "data/audits.db"))
    cors_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
    )


settings = Settings()
