"""Website crawler.

How it works (breadth-first search):
1. Start at the homepage (depth 0).
2. Fetch the page, extract its internal links, queue the unseen ones at depth + 1.
3. Stop when `max_pages` pages are fetched or no URLs remain within `max_depth`.

Politeness and safety:
- robots.txt is respected (including Crawl-delay, capped at 5s).
- A global rate limiter spaces requests by `crawl_delay` seconds; at most
  `concurrency` requests are in flight.
- Redirects are followed manually so every hop is re-checked against the SSRF rules.
- Each request has a timeout; response bodies are capped at 5 MB.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from .config import settings
from .extractor import extract_page
from .models import PageData
from .url_validation import (
    Resolver, URLValidationError, default_resolver, is_internal, normalize_url, validate_url,
)

MAX_BODY_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 5

ProgressFn = Callable[[dict], Awaitable[None] | None]


@dataclass
class FetchResult:
    url: str
    status_code: Optional[int] = None
    final_url: Optional[str] = None
    redirect_chain: list[str] = field(default_factory=list)
    content_type: str = ""
    body: str = ""
    ttfb_ms: Optional[float] = None
    total_ms: Optional[float] = None
    error: Optional[str] = None


class Fetcher:
    """Shared HTTP client with rate limiting, SSRF-checked redirects and timing."""

    def __init__(self, delay: float, concurrency: int, timeout: float,
                 resolver: Resolver = default_resolver, transport: httpx.AsyncBaseTransport | None = None):
        self.delay = delay
        self.resolver = resolver
        self._sem = asyncio.Semaphore(max(1, concurrency))
        self._lock = asyncio.Lock()
        self._next_slot = 0.0
        self.client = httpx.AsyncClient(
            follow_redirects=False,
            timeout=httpx.Timeout(timeout),
            headers={"User-Agent": settings.user_agent, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"},
            transport=transport,
        )

    async def close(self) -> None:
        await self.client.aclose()

    async def _wait_turn(self) -> None:
        async with self._lock:
            now = time.monotonic()
            wait = self._next_slot - now
            self._next_slot = max(now, self._next_slot) + self.delay
        if wait > 0:
            await asyncio.sleep(wait)

    async def fetch(self, url: str, method: str = "GET", read_body: bool = True) -> FetchResult:
        result = FetchResult(url=url)
        current = url
        elapsed_before = 0.0  # time spent on earlier redirect hops
        async with self._sem:
            for _ in range(MAX_REDIRECTS + 1):
                try:
                    validate_url(current, resolver=self.resolver)
                except URLValidationError as e:
                    result.error = f"Blocked: {e.message}"
                    return result
                await self._wait_turn()
                start = time.perf_counter()
                try:
                    async with self.client.stream(method, current) as resp:
                        ttfb = (time.perf_counter() - start) * 1000
                        if resp.is_redirect and "location" in resp.headers:
                            await resp.aclose()
                            hop_total = (time.perf_counter() - start) * 1000
                            result.redirect_chain.append(f"{resp.status_code} {current}")
                            current = normalize_url(urljoin(current, resp.headers["location"]))
                            elapsed_before += hop_total
                            continue
                        result.status_code = resp.status_code
                        result.final_url = current
                        result.content_type = resp.headers.get("content-type", "")
                        result.ttfb_ms = round(elapsed_before + ttfb, 1)
                        if read_body and ("html" in result.content_type or "text/" in result.content_type):
                            chunks, size = [], 0
                            async for chunk in resp.aiter_bytes():
                                chunks.append(chunk)
                                size += len(chunk)
                                if size > MAX_BODY_BYTES:
                                    break
                            raw = b"".join(chunks)
                            result.body = raw.decode(resp.encoding or "utf-8", errors="replace")
                        result.total_ms = round(elapsed_before + (time.perf_counter() - start) * 1000, 1)
                        return result
                except httpx.TimeoutException:
                    result.error = "Timeout"
                    return result
                except httpx.HTTPError as e:
                    result.error = f"Network error: {type(e).__name__}"
                    return result
            result.error = f"Too many redirects (> {MAX_REDIRECTS})"
            return result


class RobotsRules:
    def __init__(self, parser: Optional[RobotFileParser], user_agent: str):
        self.parser = parser
        self.ua = user_agent

    def allowed(self, url: str) -> bool:
        return True if self.parser is None else self.parser.can_fetch(self.ua, url)

    def crawl_delay(self) -> Optional[float]:
        if self.parser is None:
            return None
        d = self.parser.crawl_delay(self.ua)
        return float(d) if d else None


async def load_robots(fetcher: Fetcher, base_url: str) -> tuple[RobotsRules, str]:
    p = urlparse(base_url)
    robots_url = f"{p.scheme}://{p.netloc}/robots.txt"
    res = await fetcher.fetch(robots_url)
    if res.error or res.status_code is None or res.status_code >= 400 or not res.body.strip():
        return RobotsRules(None, settings.user_agent), "No robots.txt found - all paths treated as allowed."
    parser = RobotFileParser()
    parser.parse(res.body.splitlines())
    return RobotsRules(parser, settings.user_agent), "robots.txt loaded and respected."


@dataclass
class CrawlOutput:
    start_url: str
    site_host: str
    pages: list[PageData]
    discovered: set[str]
    robots_blocked: list[str]
    notes: list[str]
    robots: Optional[RobotsRules] = None


async def crawl(start_url: str, fetcher: Fetcher, max_pages: int, max_depth: int,
                progress: Optional[ProgressFn] = None, preflight: FetchResult | None = None) -> CrawlOutput:
    """Breadth-first crawl of internal pages. `preflight` is the already-fetched homepage."""
    first = preflight or await fetcher.fetch(start_url)
    # If the homepage redirects to another host (example.com -> www.example.com), use the final host.
    site_host = urlparse(first.final_url or start_url).hostname or ""
    notes: list[str] = []
    if first.final_url and first.final_url != start_url:
        notes.append(f"Start URL redirected to {first.final_url}.")

    robots, robots_note = await load_robots(fetcher, first.final_url or start_url)
    notes.append(robots_note)
    if (cd := robots.crawl_delay()) and cd > fetcher.delay:
        fetcher.delay = min(cd, 5.0)
        notes.append(f"robots.txt Crawl-delay applied: {fetcher.delay}s between requests.")

    pages: list[PageData] = []
    discovered: set[str] = {start_url}
    robots_blocked: list[str] = []
    queue: list[tuple[str, int]] = []

    async def report(stage: str, current: str = "") -> None:
        if progress:
            r = progress({"stage": stage, "pages_discovered": len(discovered), "pages_crawled": len(pages),
                          "current_url": current})
            if asyncio.iscoroutine(r):
                await r

    def to_page(url: str, depth: int, res: FetchResult) -> PageData:
        page = PageData(url=url, final_url=res.final_url, depth=depth, status_code=res.status_code,
                        redirect_chain=res.redirect_chain, content_type=res.content_type,
                        ttfb_ms=res.ttfb_ms, response_time_ms=res.total_ms,
                        size_bytes=len(res.body.encode()) if res.body else None, error=res.error)
        if res.error:
            return page
        if res.status_code and res.status_code >= 400:
            page.error = f"HTTP {res.status_code}"
            return page
        if "html" not in (res.content_type or ""):
            page.error = f"Not an HTML page ({res.content_type or 'unknown type'})"
            return page
        if res.final_url and not is_internal(res.final_url, site_host):
            page.error = f"Redirected off-site to {res.final_url}"
            return page
        facts = extract_page(res.body, res.final_url or url, site_host)
        links = facts.pop("crawlable_links")
        for k, v in facts.items():
            setattr(page, k, v)
        if depth < max_depth:
            for link in links:
                if link not in discovered:
                    discovered.add(link)
                    queue.append((link, depth + 1))
        return page

    pages.append(to_page(start_url, 0, first))
    if first.final_url:
        discovered.add(first.final_url)
    await report("crawling", start_url)

    seen_final = {first.final_url or start_url}
    while queue and len(pages) < max_pages:
        batch: list[tuple[str, int]] = []
        while queue and len(batch) < max_pages - len(pages):
            url, depth = queue.pop(0)
            if not robots.allowed(url):
                robots_blocked.append(url)
                continue
            batch.append((url, depth))
        if not batch:
            break
        results = await asyncio.gather(*(fetcher.fetch(u) for u, _ in batch))
        for (url, depth), res in zip(batch, results):
            # Two different links that redirect to the same final page count once.
            if res.final_url and res.final_url in seen_final and res.final_url != url:
                continue
            if res.final_url:
                seen_final.add(res.final_url)
            pages.append(to_page(url, depth, res))
        await report("crawling", batch[-1][0])

    if queue:
        notes.append(f"Page limit of {max_pages} reached; {len(queue)} discovered URLs were not crawled.")
    if robots_blocked:
        notes.append(f"{len(robots_blocked)} URLs skipped because robots.txt disallows them.")
    return CrawlOutput(start_url, site_host, pages, discovered, robots_blocked, notes, robots)
