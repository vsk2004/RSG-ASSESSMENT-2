import pytest

from app.url_validation import URLValidationError, is_internal, is_public_ip, normalize_url, validate_url
from tests.conftest import public_resolver


def test_valid_url_is_normalised():
    assert validate_url("https://WWW.Example.com:443/path#section", resolver=public_resolver) == "https://www.example.com/path"


def test_bare_domain_gets_https():
    assert validate_url("example.com", resolver=public_resolver) == "https://example.com/"


@pytest.mark.parametrize("raw, code", [
    (None, "missing_url"),
    ("   ", "missing_url"),
    ("ftp://example.com", "unsupported_scheme"),
    ("javascript:alert(1)", "unsupported_scheme"),
    ("https://notadomain", "invalid_url"),
    ("https://user:pass@example.com", "invalid_url"),
    ("http://localhost:8000", "unsupported_port"),
    ("http://localhost/", "blocked_host"),
    ("http://127.0.0.1/", "blocked_host"),
    ("http://169.254.169.254/latest/meta-data", "blocked_host"),
    ("http://10.0.0.5/", "blocked_host"),
])
def test_invalid_and_unsafe_urls_rejected(raw, code):
    with pytest.raises(URLValidationError) as exc:
        validate_url(raw, resolver=public_resolver)
    assert exc.value.code == code


def test_domain_resolving_to_private_ip_is_blocked():
    with pytest.raises(URLValidationError) as exc:
        validate_url("https://internal.example.com", resolver=lambda h: ["192.168.1.10"])
    assert exc.value.code == "blocked_host"


def test_nat64_address_of_public_ip_is_allowed():
    # Edge case found while testing on a DNS64 network: 64:ff9b::/96 wraps a public IPv4.
    assert is_public_ip("64:ff9b::23d3:7a6d")       # 35.211.122.109
    assert not is_public_ip("64:ff9b::7f00:1")      # 127.0.0.1 wrapped
    assert not is_public_ip("::ffff:10.0.0.1")      # IPv4-mapped private


def test_internal_link_detection_treats_www_as_same_site():
    assert is_internal("https://example.com/a", "www.example.com")
    assert not is_internal("https://blog.other.com/a", "www.example.com")
    assert normalize_url("HTTPS://Example.com") == "https://example.com/"
