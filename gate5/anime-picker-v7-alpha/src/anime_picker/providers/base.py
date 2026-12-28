from __future__ import annotations
from typing import Protocol, Any
import httpx
from ..domain import ProviderResult

class ProviderAdapter(Protocol):
    name: str
    async def search(self, query: str, **options: Any) -> ProviderResult: ...

class HttpProvider:
    name = "provider"
    def __init__(self, client: httpx.AsyncClient | None = None, timeout: float = 10.0):
        self._owns_client = client is None
        self.client = client or httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=min(timeout, 4.0)), follow_redirects=False,
                                                   headers={"User-Agent": "AnimePicker/7.0 (+provider-adapter)"})

    async def aclose(self) -> None:
        if self._owns_client:
            await self.client.aclose()

    @staticmethod
    def _retry_after(response: httpx.Response) -> float | None:
        value = response.headers.get("Retry-After")
        try: return max(0.0, float(value)) if value else None
        except ValueError: return None
