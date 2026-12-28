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
            if response.status_code in (401, 429, 503):
                return ProviderResult(self.name, ProviderStatus.UNAVAILABLE,
                    error=f"TokyoInsider unavailable (HTTP {response.status_code})")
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
            return ProviderResult(self.name, ProviderStatus.UNAVAILABLE,
                error="TokyoInsider server unavailable",
                warnings=["Provider disabled for this search; other sources continue."])
