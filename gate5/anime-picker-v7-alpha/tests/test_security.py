import pytest
from anime_picker.security import validate_feed_url


def test_allowed_https_host():
    assert validate_feed_url("https://nyaa.si/?page=rss")


@pytest.mark.parametrize("url", [
    "http://nyaa.si/rss", "https://127.0.0.1/admin",
    "https://example.com/rss", "https://user:pass@nyaa.si/rss",
    "https://nyaa.si:8443/rss",
])
def test_rejects_unsafe_or_unapproved_feed_urls(url):
    with pytest.raises(ValueError):
        validate_feed_url(url)
