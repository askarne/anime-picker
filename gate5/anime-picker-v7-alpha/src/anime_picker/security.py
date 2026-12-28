from __future__ import annotations
from urllib.parse import urlsplit

ALLOWED_FEED_HOSTS = frozenset({"nyaa.si", "www.tokyotosho.info"})


def validate_feed_url(url: str, *, allowed_hosts: frozenset[str] = ALLOWED_FEED_HOSTS) -> str:
    """Validate a configured feed URL. Callers must not accept arbitrary user URLs."""
    parsed = urlsplit(url)
    if parsed.scheme != "https":
        raise ValueError("feed URL must use HTTPS")
    if not parsed.hostname or parsed.hostname.lower() not in allowed_hosts:
        raise ValueError("feed host is not allowlisted")
    if parsed.username or parsed.password:
        raise ValueError("credentials are not allowed in feed URLs")
    if parsed.port not in (None, 443):
        raise ValueError("non-standard feed URL port is not allowed")
    return url
