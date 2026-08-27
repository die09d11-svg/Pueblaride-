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


def _reverse_cache_key(lat: float, lng: float) -> str:
    return f"pueblaride:reverse:v1:{lat:.5f}:{lng:.5f}"


def _format_reverse_address(data: dict) -> str:
    address = data.get("address") or {}
    road = address.get("road") or address.get("pedestrian") or address.get("footway") or address.get("path")
    house = address.get("house_number")
    place = (
        address.get("neighbourhood")
        or address.get("suburb")
        or address.get("quarter")
        or address.get("village")
        or address.get("town")
        or address.get("city")
        or address.get("municipality")
    )
    municipality = address.get("municipality") or address.get("county")
    state = address.get("state")

    parts: list[str] = []
    street = " ".join(part for part in [road, house] if part)
    if street:
        parts.append(street)
    for value in [place, municipality, state]:
        if value and value not in parts:
            parts.append(value)
    if parts:
        return ", ".join(parts[:4])
    return data.get("display_name") or "Ubicación seleccionada"


def reverse_geocode(lat: float, lng: float) -> GeocodeResult | None:
    """Convierte una coordenada confirmable en una dirección legible.

    Se consulta una sola vez por candidato de ubicación y se cachea por coordenadas
    redondeadas, evitando usar el servicio como rastreador GPS continuo.
    """
    key = _reverse_cache_key(lat, lng)
    if settings.redis_url:
        try:
            import redis
            client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=1.0)
            raw = client.get(key)
            if raw:
                return GeocodeResult(**json.loads(raw))
        except Exception:
            pass

    params = {
        "lat": lat,
        "lon": lng,
        "format": "jsonv2",
        "addressdetails": 1,
        "zoom": 18,
    }
    headers = {"User-Agent": settings.geocoding_user_agent, "Accept-Language": "es-MX,es;q=0.9"}
    try:
        with httpx.Client(timeout=settings.geocoding_timeout_seconds, headers=headers) as client:
            response = client.get(f"{settings.geocoding_url.rstrip('/')}/reverse", params=params)
            response.raise_for_status()
            data = response.json()
    except Exception:
        return None

    result = GeocodeResult(
        label=_format_reverse_address(data),
        lat=float(data.get("lat", lat)),
        lng=float(data.get("lon", lng)),
        category=data.get("type") or data.get("category"),
    )
    if settings.redis_url:
        try:
            import redis
            client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=1.0)
            client.setex(key, 86400, json.dumps(asdict(result), ensure_ascii=False))
        except Exception:
            pass
    return result
