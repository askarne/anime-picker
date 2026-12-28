"""Conservative TokyoInsider probe. Does not circumvent Cloudflare challenges."""
import httpx
from ..domain import ProviderStatus, ProviderResult
from .base import HttpProvider

class TokyoInsiderProvider(HttpProvider):
    name = "tokyoinsider"
    URL = "https://www.tokyoinsider.com/"
    async def search(self, query: str, *, limit: int = 30, **options) -> ProviderResult:
        try:
            response = await self.client.get(self.URL, headers={"Accept":"text/html"})
            if response.status_code == 403:
                return ProviderResult(self.name, ProviderStatus.DISABLED,
                    error=f"TokyoInsider access unavailable (HTTP {response.status_code})",
                    warnings=["Provider disabled for this search; no challenge bypass attempted."])
            if response.status_code == 401:
                return ProviderResult(self.name, ProviderStatus.AUTH_REQUIRED,
                    error="TokyoInsider requires an authenticated session")
            if response.status_code == 429:
                return ProviderResult(self.name, ProviderStatus.RATE_LIMITED,
                    retry_after_seconds=self._retry_after(response))
            if response.status_code == 503:
                return ProviderResult(self.name, ProviderStatus.DISABLED,
                    error="TokyoInsider disabled: service returned HTTP 503")
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").casefold()
            if "html" not in content_type or not response.text.strip():
                return ProviderResult(self.name, ProviderStatus.INVALID_SCHEMA,
                    error="TokyoInsider returned no usable HTML")
            # Site's search contract is not verified. Do not invent a query route
            # or scrape arbitrary links and misrepresent them as releases.
            return ProviderResult(self.name, ProviderStatus.DISABLED,
                warnings=["Site reachable, but no supported search/API contract is verified; adapter remains disabled."])
        except httpx.HTTPError:
            return ProviderResult(self.name, ProviderStatus.DISABLED,
                error="TokyoInsider disabled: server did not respond",
                warnings=["Provider disabled for this search; other sources continue."])
