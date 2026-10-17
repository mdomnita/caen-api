"""Geocoding provider abstraction.

Extracted from scripts/geocode_companies.py so both the bulk company-geocoding
script and any future API endpoint (e.g. /coduripostale/rezolvare) share the
same ArcGIS client and proxy-rotation logic instead of duplicating it.
"""
import itertools
import sys
import threading
from pathlib import Path
from typing import Protocol

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests
from pydantic import BaseModel

from scripts.proxies import get_requests_proxy, proxy_list

ARCGIS_URL = "https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates"


class GeocodeResult(BaseModel):
    lat: float
    lon: float
    score: float
    formatted_address: str
    provider: str


class GeocodingProvider(Protocol):
    def geocode(self, address: str) -> GeocodeResult | None: ...

class ArcGisProvider:
    """Thread-safe ArcGIS geocoding client with proxy rotation."""

    def __init__(
        self,
        use_proxy: bool = True,
        timeout: float = 15.0,
        connect_timeout: float = 5.0,
    ):
        self._use_proxy = use_proxy and bool(proxy_list)
        self._timeout = timeout
        self._connect_timeout = connect_timeout

        self._proxy_cycle = (
            itertools.cycle(proxy_list) if self._use_proxy else None
        )
        self._proxy_lock = threading.Lock()
        self._local = threading.local()

    def _next_proxy(self) -> dict[str, str] | None:
        if self._proxy_cycle is None:
            return None

        with self._proxy_lock:
            proxy = next(self._proxy_cycle)

        return get_requests_proxy(proxy)

    def _get_session(self) -> requests.Session:
        session = getattr(self._local, "session", None)

        if session is None:
            session = requests.Session()
            session.trust_env = False

            adapter = requests.adapters.HTTPAdapter(
                pool_connections=16,
                pool_maxsize=16,
                pool_block=True,
                max_retries=0,
            )
            session.mount("http://", adapter)
            session.mount("https://", adapter)

            self._local.session = session

        return session

    def geocode(self, address: str) -> GeocodeResult | None:
        if not address or not address.strip():
            return None

        session = self._get_session()
        proxies = self._next_proxy()

        response = session.get(
            ARCGIS_URL,
            params={
                "SingleLine": address.strip(),
                "f": "json",
                "outFields": "Score",
                "maxLocations": 1,
            },
            proxies=proxies,
            timeout=(self._connect_timeout, self._timeout),
        )

        response.raise_for_status()

        try:
            data = response.json()
        except ValueError as exc:
            raise requests.RequestException(
                "ArcGIS returned invalid JSON"
            ) from exc

        if "error" in data:
            raise requests.RequestException(
                f"ArcGIS API error: {data['error']}"
            )

        candidates = data.get("candidates") or []
        if not candidates:
            return None

        best = candidates[0]
        location = best.get("location")

        if not location:
            raise requests.RequestException(
                "ArcGIS candidate missing location"
            )

        try:
            return GeocodeResult(
                lat=float(location["y"]),
                lon=float(location["x"]),
                score=float(best.get("score") or 0),
                formatted_address=best.get("address", ""),
                provider="arcgis",
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise requests.RequestException(
                f"Invalid ArcGIS response: {exc}"
            ) from exc

def get_geocoding_provider() -> GeocodingProvider:
    """Shared FastAPI dependency: default geocoding provider for any router
    (routers/coduripostale.py, routers/companies.py, ...) that needs one.
    """
    return ArcGisProvider()
