"""Audit orchestration - the pipeline that connects all modules.

  validate URL -> preflight fetch -> crawl -> check links -> 5 metrics -> score
  -> issues + severity -> AI recommendations (+ fallback) -> before/after + impact
  -> projection -> action plan -> save to SQLite

Progress is kept in an in-memory dict so the frontend can poll it.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse

import httpx

from . import db
from .ai.action_plan import build_action_plan
from .ai.llm_client import provider_status
from .ai.recommendations import build_before_after_and_impact, generate_recommendations
from .config import settings
from .crawler import Fetcher, FetchResult, crawl
from .link_checker import check_links
from .metrics import broken_links, headings, image_alt, performance, titles_meta
from .models import SEVERITY_ORDER, AuditResult, CrawlFailure
from .projection import project
from .scoring import apply_contributions, compute_overall
from .url_validation import Resolver, default_resolver

log = logging.getLogger(__name__)

STAGES = ["validating", "crawling", "checking_links", "analyzing", "ai_recommendations", "finalizing", "completed"]
PROGRESS: dict[str, dict] = {}


class AuditError(Exception):
    def __init__(self, code: str, message: str, http_status: int):
        super().__init__(message)
        self.code, self.message, self.http_status = code, message, http_status


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def make_fetcher(resolver: Resolver = default_resolver, transport=None) -> Fetcher:
    return Fetcher(settings.crawl_delay, settings.concurrency, settings.request_timeout, resolver, transport)


async def preflight(url: str, fetcher: Fetcher) -> FetchResult:
    """Fetch the homepage first so unreachable sites fail fast with a clear error."""
    res = await fetcher.fetch(url)
    if res.error == "Timeout":
        raise AuditError("timeout", f"The website did not respond within {settings.request_timeout:.0f}s.", 504)
    if res.error and res.error.startswith("Blocked"):
        raise AuditError("blocked_host", res.error, 400)
    if res.error:
        raise AuditError("site_unreachable", f"Could not connect to the website ({res.error}).", 502)
    if res.status_code and res.status_code >= 400:
        raise AuditError("site_error", f"The homepage returned HTTP {res.status_code}; nothing to audit.", 502)
    if "html" not in (res.content_type or ""):
        raise AuditError("not_html", f"The URL did not return an HTML page ({res.content_type}).", 422)
    return res


def site_name_from(host: str, title: Optional[str]) -> str:
    if title:
        for sep in (" | ", " - ", " – ", " — ", ": "):
            if sep in title:
                parts = [p.strip() for p in title.split(sep) if p.strip()]
                return min(parts, key=len) if parts else title
        if len(title) <= 30:
            return title
    host = host[4:] if host.startswith("www.") else host
    return host.split(".")[0].capitalize()


async def pagespeed(url: str) -> Optional[dict]:
    """Optional: real Lighthouse data for the homepage via Google PageSpeed Insights."""
    if not settings.enable_pagespeed:
        return None
    params = {"url": url, "strategy": "mobile", "category": "performance"}
    if settings.pagespeed_api_key:
        params["key"] = settings.pagespeed_api_key
    try:
        async with httpx.AsyncClient(timeout=90) as c:
            r = await c.get("https://www.googleapis.com/pagespeedonline/v5/runPagespeed", params=params)
        if r.status_code != 200:
            return {"error": f"PageSpeed HTTP {r.status_code}"}
        lh = r.json()["lighthouseResult"]
        audits = lh["audits"]
        pick = lambda k: audits.get(k, {}).get("displayValue")
        return {"url": url, "strategy": "mobile", "performance_score": round(lh["categories"]["performance"]["score"] * 100),
                "lcp": pick("largest-contentful-paint"), "cls": pick("cumulative-layout-shift"),
                "tbt": pick("total-blocking-time"), "fcp": pick("first-contentful-paint"),
                "source": "Google PageSpeed Insights (Lighthouse lab data)"}
    except Exception as e:  # optional feature - never break the audit
        return {"error": f"PageSpeed unavailable: {type(e).__name__}"}


async def run_audit(audit_id: str, url: str, *, max_pages: int, max_depth: int, use_ai: bool,
                    fetcher: Fetcher, first: FetchResult, started_at: str, persist: bool = True) -> dict:
    prog = PROGRESS.setdefault(audit_id, {})

    def update(info: dict) -> None:
        prog.update(info)
        if "stage" in info:
            prog["stage_index"] = STAGES.index(info["stage"])

    try:
        update({"stage": "crawling", "message": "Crawling internal pages"})
        out = await crawl(url, fetcher, max_pages, max_depth, progress=update, preflight=first)

        update({"stage": "checking_links", "message": "Checking internal links"})
        link_results = await check_links(out.pages, fetcher, out.robots, settings.link_check_limit, progress=update)

        update({"stage": "analyzing", "message": "Computing the five SEO metrics"})
        ok_pages = [p for p in out.pages if p.ok]
        home = out.pages[0].url
        results = [
            titles_meta.analyze(ok_pages, home),
            broken_links.analyze(link_results, out.pages, home),
            performance.analyze(ok_pages, home),
            image_alt.analyze(ok_pages, home),
            headings.analyze(ok_pages, home),
        ]
        metrics = [m for m, _ in results]
        issues = [i for _, iss in results for i in iss]
        issues.sort(key=lambda i: (SEVERITY_ORDER[i.severity], i.metric, i.page_url))
        score = compute_overall(metrics)
        apply_contributions(metrics, score)

        update({"stage": "ai_recommendations", "message": "Generating AI recommendations"})
        ai_status = await generate_recommendations(issues, use_ai, settings.llm_max_issues)
        build_before_after_and_impact(issues, metrics)
        plan, plan_error = await build_action_plan(issues, metrics, use_ai and provider_status()["configured"],
                                                 usage=ai_status["models_used"])
        if plan_error:
            ai_status["errors"].append(f"Action plan: {plan_error}")

        update({"stage": "finalizing", "message": "Building the report"})
        psi = await pagespeed(out.pages[0].final_url or url)
        failures = [CrawlFailure(url=p.url, reason=p.error or "", status_code=p.status_code)
                    for p in out.pages if not p.ok]
        host = out.site_host
        result = AuditResult(
            id=audit_id, url=url, site_name=site_name_from(host, out.pages[0].title), domain=host,
            started_at=started_at, finished_at=now(),
            pages_discovered=len(out.discovered), pages_crawled=len(ok_pages), crawl_errors=failures,
            crawl_notes=out.notes, metrics=metrics, score=score, issues=issues,
            severity_counts={s: sum(1 for i in issues if i.severity == s) for s in SEVERITY_ORDER},
            projection=project(metrics, issues), action_plan=plan,
            ai={**provider_status(), **ai_status},
            pages=[{"url": p.url, "final_url": p.final_url, "status": p.status_code, "depth": p.depth,
                    "ttfb_ms": p.ttfb_ms, "title": p.title, "error": p.error} for p in out.pages],
            pagespeed=psi,
        ).model_dump()
        if persist:
            db.save_result(audit_id, result)
        update({"stage": "completed", "message": "Audit complete"})
        return result
    except Exception as e:
        log.exception("Audit %s failed", audit_id)
        update({"stage": "failed", "message": f"Audit failed: {type(e).__name__}: {e}"})
        if persist:
            db.save_failure(audit_id, f"{type(e).__name__}: {e}", now())
        raise
    finally:
        await fetcher.close()


async def start_audit(url: str, max_pages: Optional[int], max_depth: Optional[int], use_ai: bool,
                      background: bool, resolver: Resolver = default_resolver, transport=None) -> tuple[str, Optional[dict]]:
    """Runs the preflight synchronously (so errors map to HTTP codes), then either
    awaits the audit or schedules it as a background task."""
    fetcher = make_fetcher(resolver, transport)
    try:
        first = await preflight(url, fetcher)
    except Exception:
        await fetcher.close()
        raise
    audit_id = uuid.uuid4().hex[:12]
    started = now()
    domain = urlparse(first.final_url or url).hostname or ""
    db.insert_running(audit_id, url, domain, started)
    PROGRESS[audit_id] = {"stage": "validating", "stage_index": 0, "pages_discovered": 1, "pages_crawled": 0,
                          "message": "Starting", "url": url}
    kwargs = dict(max_pages=max_pages or settings.max_pages, max_depth=max_depth if max_depth is not None else settings.max_depth,
                  use_ai=use_ai, fetcher=fetcher, first=first, started_at=started)
    if background:
        task = asyncio.create_task(run_audit(audit_id, url, **kwargs))
        task.add_done_callback(lambda t: t.exception() if not t.cancelled() else None)  # avoid "never retrieved"
        _TASKS.add(task)
        task.add_done_callback(_TASKS.discard)
        return audit_id, None
    return audit_id, await run_audit(audit_id, url, **kwargs)


_TASKS: set[asyncio.Task] = set()
