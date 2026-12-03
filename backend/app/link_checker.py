"""Checks every unique internal link found on crawled pages.

Rules (documented in DECISIONS.md):
- Status already known from the crawl is reused (no second request).
- Otherwise send HEAD; any HEAD error (4xx/5xx) is re-checked with GET, because some
  servers answer HEAD with 404 while GET works.
- A link is BROKEN only on a confirmed HTTP 4xx/5xx final status. 5xx is retried
  once before being confirmed, because 5xx can be temporary.
- 429 (rate limited), timeouts and network errors are UNVERIFIED, never "broken".
- Links that redirect to a working page are REDIRECT (reported, not broken).
- Links disallowed by robots.txt or beyond LINK_CHECK_LIMIT are SKIPPED.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from .crawler import Fetcher, RobotsRules
from .models import LinkCheck, PageData


def _classify(status: Optional[int], redirected: bool) -> str:
    if status is None:
        return "unverified"
    if status == 429:
        return "unverified"
    if status >= 400:
        return "broken"
    return "redirect" if redirected else "ok"


async def _check_one(fetcher: Fetcher, url: str) -> LinkCheck:
    res = await fetcher.fetch(url, method="HEAD", read_body=False)
    # Never trust an error from HEAD alone: some servers answer HEAD with 404/405 while
    # GET returns 200 (found on notion.com for URLs with query strings). Confirm with GET.
    if (res.status_code and res.status_code >= 400) or (res.error and "Timeout" not in res.error and "Blocked" not in res.error):
        res = await fetcher.fetch(url, method="GET", read_body=False)
    if res.status_code and res.status_code >= 500:
        await asyncio.sleep(1.0)
        res = await fetcher.fetch(url, method="GET", read_body=False)  # confirm 5xx
    if res.error:
        return LinkCheck(url=url, outcome="unverified", note=res.error)
    redirected = bool(res.redirect_chain)
    outcome = _classify(res.status_code, redirected)
    note = "Rate limited (HTTP 429) - could not verify" if res.status_code == 429 else ""
    return LinkCheck(url=url, status_code=res.status_code, final_url=res.final_url,
                     redirected=redirected, outcome=outcome, note=note)


async def check_links(pages: list[PageData], fetcher: Fetcher, robots: Optional[RobotsRules],
                      limit: int, progress=None) -> list[LinkCheck]:
    found_on: dict[str, list[str]] = {}
    for page in pages:
        for link in page.internal_links:
            found_on.setdefault(link.url, []).append(page.url)

    # Reuse what the crawl already learned
    known: dict[str, PageData] = {}
    for p in pages:
        if p.status_code is not None or p.error:
            known[p.url] = p

    results: list[LinkCheck] = []
    to_check: list[str] = []
    for url in found_on:
        p = known.get(url)
        if p is not None and p.status_code is not None:
            outcome = _classify(p.status_code, bool(p.redirect_chain))
            if outcome == "broken" and p.status_code >= 500:
                to_check.append(url)  # re-verify 5xx seen during crawl
                continue
            results.append(LinkCheck(url=url, status_code=p.status_code, final_url=p.final_url,
                                     redirected=bool(p.redirect_chain), outcome=outcome,
                                     note="Status observed during crawl"))
        elif robots is not None and not robots.allowed(url):
            results.append(LinkCheck(url=url, outcome="skipped", note="Disallowed by robots.txt"))
        else:
            to_check.append(url)

    for url in to_check[limit:]:
        results.append(LinkCheck(url=url, outcome="skipped", note=f"Beyond link-check limit ({limit})"))
    to_check = to_check[:limit]

    done = 0
    async def run(u: str) -> LinkCheck:
        nonlocal done
        r = await _check_one(fetcher, u)
        done += 1
        if progress and done % 10 == 0:
            res = progress({"stage": "checking_links", "links_checked": done, "links_total": len(to_check)})
            if asyncio.iscoroutine(res):
                await res
        return r

    results.extend(await asyncio.gather(*(run(u) for u in to_check)))
    for r in results:
        r.found_on = found_on.get(r.url, [])
    return results
