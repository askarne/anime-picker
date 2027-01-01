"""Optional Tenrai MAL-derived metadata; not independent MAL evidence."""
from .jikan import JikanProvider

class TenraiProvider(JikanProvider):
    name = "tenrai"
    BASE = "https://api.tenrai.org/v1"
