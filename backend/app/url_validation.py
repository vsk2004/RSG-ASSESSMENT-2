"""URL validation, normalisation and SSRF protection.

Why: the server fetches URLs that users type in. Without checks, someone could make
it fetch http://localhost:8000/admin or a cloud metadata address (169.254.169.254).
So every URL - including every redirect hop - must resolve to a public IP address.
"""
from __future__ import annotations

import ipaddress
import re
import socket
from typing import Callable
from urllib.parse import urldefrag, urlparse, urlunparse

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {None, 80, 443}
BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "metadata.google.internal"}
# File types we never treat as crawlable HTML pages
NON_HTML_EXTENSIONS = (
    ".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".avif", ".ico", ".zip",
    ".gz", ".mp4", ".mp3", ".webm", ".mov", ".css", ".js", ".json", ".xml", ".txt",
    ".woff", ".woff2", ".ttf", ".dmg", ".exe", ".csv", ".xlsx", ".docx", ".pptx",
)


class URLValidationError(ValueError):
    """Raised with a user-facing message and a machine-readable code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


Resolver = Callable[[str], list[str]]


def default_resolver(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None)
    return list({info[4][0] for info in infos})


NAT64_PREFIX = ipaddress.ip_network("64:ff9b::/96")


def is_public_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    # IPv6 wrappers around an IPv4 address: judge the embedded IPv4 instead.
    # (DNS64/NAT64 networks return 64:ff9b::a.b.c.d for ordinary public sites.)
    if isinstance(addr, ipaddress.IPv6Address):
        if addr.ipv4_mapped:
            addr = addr.ipv4_mapped
        elif addr in NAT64_PREFIX:
            addr = ipaddress.IPv4Address(int(addr) & 0xFFFFFFFF)
    return not (
        addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast
        or addr.is_reserved or addr.is_unspecified
    )


def normalize_url(raw: str) -> str:
    """Canonical form used for de-duplication: lowercase scheme/host, no fragment,
    no default port, empty path -> '/'. Query strings are kept (they can be distinct pages)."""
    url, _ = urldefrag(raw.strip())
    p = urlparse(url)
    scheme = p.scheme.lower()
    host = (p.hostname or "").lower()
    port = p.port
    netloc = host if port in (None, 80 if scheme == "http" else 443) else f"{host}:{port}"
    path = p.path or "/"
    return urlunparse((scheme, netloc, path, "", p.query, ""))


def validate_url(raw: str | None, resolver: Resolver = default_resolver, resolve: bool = True) -> str:
    """Return the normalised URL or raise URLValidationError."""
    if raw is None or not str(raw).strip():
        raise URLValidationError("missing_url", "Please enter a website URL.")
    raw = str(raw).strip()
    if len(raw) > 2048:
        raise URLValidationError("invalid_url", "URL is too long (max 2048 characters).")
    if "://" not in raw:
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:(?!\d)", raw):  # e.g. javascript:, mailto:
            raise URLValidationError("unsupported_scheme", "Only http and https URLs are supported.")
        raw = "https://" + raw  # friendly: accept "example.com"

    p = urlparse(raw)
    if p.scheme.lower() not in ALLOWED_SCHEMES:
        raise URLValidationError("unsupported_scheme", f"Only http and https URLs are supported (got '{p.scheme}').")
    if p.username or p.password:
        raise URLValidationError("invalid_url", "URLs containing credentials are not allowed.")
    host = (p.hostname or "").lower()
    if not host:
        raise URLValidationError("invalid_url", "The URL has no host name.")
    try:
        port = p.port
    except ValueError:
        raise URLValidationError("invalid_url", "The URL has an invalid port.")
    if port not in ALLOWED_PORTS:
        raise URLValidationError("unsupported_port", "Only standard web ports (80/443) are allowed.")
    if host in BLOCKED_HOSTNAMES or host.endswith(".local") or host.endswith(".internal"):
        raise URLValidationError("blocked_host", "Local or internal addresses cannot be audited.")

    # A literal IP address must be public; a host name must contain a dot (a real domain).
    # (Parse first, judge outside the try: URLValidationError is itself a ValueError.)
    try:
        literal_ip = ipaddress.ip_address(host)
    except ValueError:
        literal_ip = None
    if literal_ip is not None:
        if not is_public_ip(host):
            raise URLValidationError("blocked_host", "Private, loopback or reserved IP addresses cannot be audited.")
    else:
        if "." not in host or host.startswith(".") or host.endswith("."):
            raise URLValidationError("invalid_url", f"'{host}' is not a valid domain name.")
        if resolve:
            try:
                ips = resolver(host)
            except OSError:
                raise URLValidationError("dns_failure", f"Could not resolve '{host}'. Check the domain name.")
            if not ips or not all(is_public_ip(ip) for ip in ips):
                raise URLValidationError("blocked_host", f"'{host}' resolves to a private or reserved address.")

    return normalize_url(raw)


def site_key(host: str) -> str:
    """'www.example.com' and 'example.com' are treated as the same site."""
    host = host.lower()
    return host[4:] if host.startswith("www.") else host


def is_internal(url: str, site_host: str) -> bool:
    p = urlparse(url)
    return p.scheme in ALLOWED_SCHEMES and site_key(p.hostname or "") == site_key(site_host)


def looks_like_html(url: str) -> bool:
    return not urlparse(url).path.lower().endswith(NON_HTML_EXTENSIONS)
