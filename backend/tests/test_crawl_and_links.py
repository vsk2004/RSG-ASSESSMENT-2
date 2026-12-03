"""Crawler + broken link detection against a fake website (httpx.MockTransport)."""
import asyncio

import httpx

from app.crawler import Fetcher, crawl
from app.link_checker import check_links
from app.metrics import broken_links
from tests.conftest import public_resolver


def run_crawl(transport, max_pages=10, max_depth=3):
    async def go():
        f = Fetcher(0, 2, 5, public_resolver, transport)
        out = await crawl("https://acme.test/", f, max_pages, max_depth)
        links = await check_links(out.pages, f, out.robots, 100)
        await f.close()
        return out, links
    return asyncio.run(go())


def test_crawl_discovers_internal_pages_only_and_respects_robots(transport):
    out, _ = run_crawl(transport)
    crawled = {p.url for p in out.pages}
    assert "https://acme.test/pricing" in crawled and "https://acme.test/about" in crawled
    assert not any("external.example.org" in u for u in crawled)
    assert "https://acme.test/private/admin" in out.robots_blocked
    # /old-pricing redirects to /pricing: counted once, not as a second page
    assert sum(1 for p in out.pages if (p.final_url or "").endswith("/pricing")) == 1


def test_broken_internal_link_detected_with_source_pages(transport):
    out, links = run_crawl(transport)
    by_url = {l.url: l for l in links}
    missing = by_url["https://acme.test/missing"]
    assert missing.outcome == "broken" and missing.status_code == 404
    assert set(missing.found_on) == {"https://acme.test/", "https://acme.test/pricing"}
    assert by_url["https://acme.test/old-pricing"].outcome == "redirect"  # redirect is not broken
    assert by_url["https://acme.test/private/admin"].outcome == "skipped"

    metric, issues = broken_links.analyze(links, out.pages, out.pages[0].url)
    assert metric.status == "fail" and metric.score == 80.0  # 100 - 20 per broken URL
    broken = [i for i in issues if i.type == "broken_link"]
    assert len(broken) == 1 and broken[0].severity == "critical"  # linked from the homepage
    assert broken[0].evidence[0].http_status == 404


def test_timeouts_and_429_are_unverified_not_broken():
    def handler(request):
        if request.url.path == "/":
            return httpx.Response(200, headers={"content-type": "text/html"},
                                  text="<title>x</title><a href='/slow'>s</a><a href='/limited'>l</a>")
        if request.url.path == "/slow":
            raise httpx.ReadTimeout("timeout", request=request)
        if request.url.path == "/limited":
            return httpx.Response(429)
        return httpx.Response(404)
    out, links = run_crawl(httpx.MockTransport(handler))
    outcomes = {l.url.rsplit("/", 1)[1]: l.outcome for l in links}
    assert outcomes == {"slow": "unverified", "limited": "unverified"}


def test_redirect_to_private_ip_is_blocked():
    def handler(request):
        return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})
    async def go():
        f = Fetcher(0, 1, 5, public_resolver, httpx.MockTransport(handler))
        res = await f.fetch("https://acme.test/")
        await f.close()
        return res
    res = asyncio.run(go())
    assert res.error and res.error.startswith("Blocked")


def test_head_404_but_get_200_is_not_broken():
    # Regression: notion.com answered HEAD with 404 but GET with 200 for some URLs.
    def handler(request):
        if request.url.path == "/":
            return httpx.Response(200, headers={"content-type": "text/html"},
                                  text="<title>x</title><a href='/features?view=grid'>f</a>")
        if request.url.path == "/features":
            return httpx.Response(404 if request.method == "HEAD" else 200, headers={"content-type": "text/html"})
        return httpx.Response(404)
    # max_depth=0 so /features is only link-checked, not crawled
    async def go():
        f = Fetcher(0, 2, 5, public_resolver, httpx.MockTransport(handler))
        out = await crawl("https://acme.test/", f, 10, 0)
        links = await check_links(out.pages, f, out.robots, 100)
        await f.close()
        return links
    links = asyncio.run(go())
    assert links[0].outcome == "ok" and links[0].status_code == 200
