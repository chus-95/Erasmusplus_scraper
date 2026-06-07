from __future__ import annotations

import json
import ssl
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


class ErasmusClient:
    def __init__(
        self,
        search_base_url: str = "https://ec.europa.eu/programmes/service/search",
        alfresco_base_url: str = "https://ec.europa.eu/programmes/service/es",
        index: str = "eplus2021",
        timeout: int = 60,
        rate_limit_seconds: float = 0.2,
    ) -> None:
        self.search_base_url = search_base_url.rstrip("/")
        self.alfresco_base_url = alfresco_base_url.rstrip("/")
        self.index = index
        self.timeout = timeout
        self.rate_limit_seconds = rate_limit_seconds
        self.ssl_context = _create_ssl_context()

    def build_search_payload(
        self,
        call_year: str | None = None,
        status: str | None = None,
        from_offset: int = 0,
        size: int = 100,
        sort: str = "",
        keyword: str = "",
        with_aggregations: bool = True,
        extra_project_filters: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        project: dict[str, Any] = {}
        if status:
            project["projectStatus"] = status
        if call_year:
            project["projectCallYear"] = call_year
        if extra_project_filters:
            project.update({key: value for key, value in extra_project_filters.items() if value not in (None, "")})
        return {
            "from": from_offset,
            "index": self.index,
            "keyword": keyword,
            "matchAllCountries": False,
            "project": project,
            "size": size,
            "sort": sort,
            "withAggregations": with_aggregations,
        }

    def search_projects(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._post_json(f"{self.search_base_url}/project/search", payload)

    def iter_search_pages(self, payload: dict[str, Any], max_pages: int | None = None):
        size = int(payload.get("size") or 100)
        page = 0
        while True:
            page_payload = dict(payload)
            page_payload["from"] = page * size
            data = self.search_projects(page_payload)
            documents = data.get("projectDocuments") or []
            yield data
            page += 1
            if not documents or page * size >= int(data.get("total") or 0):
                break
            if max_pages is not None and page >= max_pages:
                break
            time.sleep(self.rate_limit_seconds)

    def get_project_by_reference(self, reference: str) -> dict[str, Any]:
        url = f"{self.search_base_url}/projectByReference/{self.index}/{urllib.parse.quote(reference)}"
        return self._get_json(url)

    def get_project_card(self, project_id: str) -> dict[str, Any]:
        project_ref = f"workspace://SpacesStore/{project_id}"
        url = f"{self.alfresco_base_url}/project/projectCard?{urllib.parse.urlencode({'projectId': project_ref})}"
        return self._get_json(url)

    def build_pdf_url(self, node_ref: str, project_name: str) -> str:
        query = urllib.parse.urlencode({"nodeRef": node_ref, "projectName": project_name})
        return f"{self.search_base_url}/exportPDF?{query}"

    def download_project_pdf(self, node_ref: str, project_name: str, destination: Path) -> int:
        destination.parent.mkdir(parents=True, exist_ok=True)
        url = self.build_pdf_url(node_ref, project_name)
        request = urllib.request.Request(url, headers={"Accept": "application/pdf"})
        with urllib.request.urlopen(request, timeout=self.timeout, context=self.ssl_context) as response:
            content_type = response.headers.get("content-type", "")
            if "application/pdf" not in content_type:
                raise ValueError(f"Expected PDF response, got {content_type}")
            data = response.read()
        destination.write_bytes(data)
        return len(data)

    def _post_json(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout, context=self.ssl_context) as response:
            return json.loads(response.read().decode("utf-8"))

    def _get_json(self, url: str) -> dict[str, Any]:
        request = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(request, timeout=self.timeout, context=self.ssl_context) as response:
            return json.loads(response.read().decode("utf-8"))


def _create_ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())
