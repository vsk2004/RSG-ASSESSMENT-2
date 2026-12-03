"""Shared test fixtures: a fake website served through httpx.MockTransport.

No test touches the real internet or a paid LLM API.
"""
import os
import sys

import httpx
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import settings  # noqa: E402

settings.crawl_delay = 0  # no politeness delay against the fake site
settings.llm_provider = "none"


def public_resolver(host: str) -> list[str]:
    return ["93.184.216.34"]  # any public IP


GOOD_TITLE = "Acme Analytics - Product Analytics for Teams"  # 44 chars
GOOD_META = "Acme helps product teams understand user behaviour with simple dashboards and reports."  # 86 chars

HOME = f"""<html><head><title>{GOOD_TITLE}</title>
<meta name="description" content="{GOOD_META}"></head><body>
<h1>Product analytics</h1><h2>Features</h2><h3>Dashboards</h3>
<img src="/logo.png" alt="Acme logo"><img src="/hero.png"><img src="/spacer.gif" alt="">
<a href="/pricing">Pricing</a> <a href="/about">About</a> <a href="/missing">Old page</a>
<a href="/old-pricing">Old pricing</a> <a href="https://external.example.org/x">External</a>
<a href="/private/admin">Admin</a> <a href="mailto:hi@acme.test">Mail</a>
</body></html>"""

PRICING = """<html><head><title>Pricing</title></head><body>
<h1>Pricing</h1><h1>Plans</h1><h4>Enterprise</h4><a href="/">Home</a><a href="/missing">Broken again</a>
</body></html>"""

ABOUT = f"""<html><head><title>About Acme Analytics - Our Team and Mission</title>
<meta name="description" content="{GOOD_META}"></head><body><h2>No h1 here</h2></body></html>"""

ROBOTS = "User-agent: *\nDisallow: /private/\n"


def site_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    html = {"content-type": "text/html; charset=utf-8"}
    if path == "/robots.txt":
        return httpx.Response(200, text=ROBOTS, headers={"content-type": "text/plain"})
    if path == "/":
        return httpx.Response(200, text=HOME, headers=html)
    if path == "/pricing":
        return httpx.Response(200, text=PRICING, headers=html)
    if path == "/about":
        return httpx.Response(200, text=ABOUT, headers=html)
    if path == "/old-pricing":
        return httpx.Response(301, headers={"location": "/pricing"})
    return httpx.Response(404, text="Not found", headers=html)


@pytest.fixture
def transport():
    return httpx.MockTransport(site_handler)


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "test.db"))
    return settings.database_path
