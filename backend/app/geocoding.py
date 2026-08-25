from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import httpx

from .config import settings


@dataclass
class GeocodeResult:
    label: str
    lat: float
    lng: float
    category: str | None = None


def _cache_key(query: str, limit: int) -> str:
    normalized = " ".join(query.casefold().split())
    return f"pueblaride:geocode:v1:{limit}:{normalized}"


def _cache_get(key: str) -> list[GeocodeResult] | None:
    if not settings.redis_url:
        return None
    try:
        import redis

        client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=1.0)
        raw = client.get(key)
        if not raw:
            return None
        return [GeocodeResult(**item) for item in json.loads(raw)]
    except Exception:
        return None


def _cache_set(key: str, results: list[GeocodeResult]) -> None:
    if not settings.redis_url:
        return
    try:
        import redis

        client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=1.0)
        client.setex(key, 86400, json.dumps([asdict(item) for item in results], ensure_ascii=False))
    except Exception:
        pass


def search_addresses(query: str, limit: int = 6) -> list[GeocodeResult]:
    """Búsqueda explícita de direcciones con caché.

    El frontend sólo llama esta función cuando el usuario pulsa Buscar/Enter; no se usa
    como autocompletado por pulsación. Esto permite operar un piloto de bajo volumen
    respetando mejor las restricciones del Nominatim público. Para producción comercial
    sostenida debe configurarse un geocodificador propio o un proveedor con SLA.
    """
    q = query.strip()
    if len(q) < 3:
        return []

    limit = min(max(limit, 1), 8)
    key = _cache_key(q, limit)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    params = {
        "q": q,
        "format": "jsonv2",
        "addressdetails": 1,
        "limit": limit,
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

    _cache_set(key, results)
    return results
