from dataclasses import dataclass

import httpx

from .config import settings


@dataclass
class GeocodeResult:
    label: str
    lat: float
    lng: float
    category: str | None = None


def search_addresses(query: str, limit: int = 6) -> list[GeocodeResult]:
    q = query.strip()
    if len(q) < 3:
        return []

    params = {
        "q": q,
        "format": "jsonv2",
        "addressdetails": 1,
        "limit": min(max(limit, 1), 8),
        "countrycodes": "mx",
        "viewbox": "-99.0,20.9,-96.4,17.7",
        "bounded": 0,
    }
    headers = {"User-Agent": settings.geocoding_user_agent, "Accept-Language": "es-MX,es;q=0.9"}
    try:
        with httpx.Client(timeout=settings.geocoding_timeout_seconds, headers=headers) as client:
            response = client.get(f"{settings.geocoding_url.rstrip('/')}/search", params=params)
            response.raise_for_status()
            data = response.json()
    except Exception:
        return []

    results: list[GeocodeResult] = []
    for item in data:
        try:
            results.append(
                GeocodeResult(
                    label=item.get("display_name") or q,
                    lat=float(item["lat"]),
                    lng=float(item["lon"]),
                    category=item.get("type") or item.get("category"),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return results
