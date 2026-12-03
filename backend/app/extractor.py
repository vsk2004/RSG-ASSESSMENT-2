"""HTML extraction: turns raw HTML into the facts our metrics need.

Uses BeautifulSoup with Python's built-in "html.parser", which tolerates malformed
HTML (unclosed tags etc.) instead of crashing.

Limitation: we read the server-rendered HTML only. Content injected later by
JavaScript (common on React/Next.js sites) is not visible to this crawler.
"""
from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from .models import HeadingInfo, ImageInfo, LinkInfo
from .url_validation import is_internal, looks_like_html, normalize_url

_WS = re.compile(r"\s+")


def clean_text(s: str | None) -> str:
    return _WS.sub(" ", s or "").strip()


def snippet(tag: Tag, limit: int = 220) -> str:
    """Opening tag only (children removed) so evidence stays short and readable."""
    attrs = " ".join(
        f'{k}="{" ".join(v) if isinstance(v, list) else v}"' for k, v in tag.attrs.items()
    )
    s = f"<{tag.name}{' ' + attrs if attrs else ''}>"
    if tag.name not in ("img", "meta", "link"):
        text = clean_text(tag.get_text())[:80]
        s += f"{text}</{tag.name}>"
    return s if len(s) <= limit else s[: limit - 1] + "…"


def _is_decorative(img: Tag) -> bool:
    if img.get("alt") == "":
        return True
    if img.get("role") in ("presentation", "none") or img.get("aria-hidden") == "true":
        return True
    # 1x1 tracking pixels are not content
    return str(img.get("width")) == "1" and str(img.get("height")) == "1"


def extract_page(html: str, page_url: str, site_host: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    titles = soup.find_all("title")
    # <title> inside inline <svg> is not the page title
    titles = [t for t in titles if not t.find_parent("svg")]
    title = clean_text(titles[0].get_text()) if titles else None

    metas = [m for m in soup.find_all("meta") if str(m.get("name", "")).lower() == "description"]
    meta_desc = clean_text(metas[0].get("content")) if metas else None

    headings = [
        HeadingInfo(level=int(h.name[1]), text=clean_text(h.get_text())[:200])
        for h in soup.find_all(re.compile(r"^h[1-6]$"))
    ]

    images: list[ImageInfo] = []
    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src") or ""
        alt = img.get("alt")
        images.append(ImageInfo(
            src=urljoin(page_url, src) if src else "(no src)",
            alt=clean_text(alt) if alt is not None else None,
            decorative=_is_decorative(img),
            snippet=snippet(img),
        ))

    base = soup.find("base", href=True)
    base_url = urljoin(page_url, base["href"]) if base else page_url
    seen: set[str] = set()
    links: list[LinkInfo] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
            continue
        absolute = normalize_url(urljoin(base_url, href))
        if absolute in seen or not is_internal(absolute, site_host):
            continue
        seen.add(absolute)
        links.append(LinkInfo(url=absolute, anchor_text=clean_text(a.get_text())[:100], snippet=snippet(a)))

    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    body = soup.body or soup
    excerpt = clean_text(body.get_text(" "))[:400]

    return {
        "title": title,
        "title_count": len(titles),
        "meta_description": meta_desc,
        "meta_description_count": len(metas),
        "headings": headings,
        "images": images,
        "internal_links": links,
        "text_excerpt": excerpt,
        "crawlable_links": [l.url for l in links if looks_like_html(l.url)],
    }
