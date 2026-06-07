from __future__ import annotations

import ssl
import time
import urllib.parse
import urllib.request

from app.erasmus.client import _create_ssl_context
from app.salto.models import SaltoSearchFilters, TrainingOffer, TrainingPage
from app.salto.parser import parse_training_detail, parse_training_list


class SaltoClient:
    def __init__(
        self,
        base_url: str = "https://www.salto-youth.net",
        timeout: int = 60,
        rate_limit_seconds: float = 0.5,
        ssl_context: ssl.SSLContext | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.rate_limit_seconds = rate_limit_seconds
        self.ssl_context = ssl_context or _create_ssl_context()

    def build_browse_url(self, filters: SaltoSearchFilters | None = None, offset: int = 0, limit: int = 10) -> str:
        values = (filters or SaltoSearchFilters()).to_query(offset=offset, limit=limit)
        query = urllib.parse.urlencode(values, doseq=True)
        return f"{self.base_url}/tools/european-training-calendar/browse/?{query}"

    def get_training_page(
        self,
        filters: SaltoSearchFilters | None = None,
        offset: int = 0,
        limit: int = 10,
    ) -> TrainingPage:
        url = self.build_browse_url(filters, offset=offset, limit=limit)
        return parse_training_list(self._get_text(url), base_url=self.base_url)

    def iter_training_pages(
        self,
        filters: SaltoSearchFilters | None = None,
        max_pages: int | None = 1,
        page_size: int = 10,
    ):
        offset = 0
        page = 0
        while True:
            data = self.get_training_page(filters, offset=offset, limit=page_size)
            yield data
            page += 1
            if data.next_offset is None or not data.offers:
                break
            if max_pages is not None and page >= max_pages:
                break
            offset = data.next_offset
            time.sleep(self.rate_limit_seconds)

    def get_training_detail(self, offer: TrainingOffer) -> TrainingOffer:
        if not offer.canonical_url:
            return offer
        detail = parse_training_detail(self._get_text(offer.canonical_url), url=offer.canonical_url)
        return offer.merged_with(detail)

    def _get_text(self, url: str) -> str:
        request = urllib.request.Request(url, headers={"Accept": "text/html", "User-Agent": "PuenteErasmus/1.0"})
        with urllib.request.urlopen(request, timeout=self.timeout, context=self.ssl_context) as response:
            return response.read().decode("utf-8", "ignore")
