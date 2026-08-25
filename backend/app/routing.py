from dataclasses import dataclass

import httpx

from .config import settings
from .services import haversine_km


@dataclass
class RouteResult:
    distance_km: float
    duration_minutes: int
    points: list[list[float]]
    source: str


def fallback_route(lat1: float, lng1: float, lat2: float, lng2: float) -> RouteResult:
    straight_km = haversine_km(lat1, lng1, lat2, lng2)
    road_km = max(straight_km * 1.22, 0.5)
    minutes = max(2, round(road_km / 32.0 * 60))
    return RouteResult(round(road_km, 2), minutes, [[lat1, lng1], [lat2, lng2]], "fallback")


def get_route(lat1: float, lng1: float, lat2: float, lng2: float) -> RouteResult:
    if not settings.routing_url:
        return fallback_route(lat1, lng1, lat2, lng2)

    base = settings.routing_url.rstrip("/")
    url = f"{base}/route/v1/driving/{lng1},{lat1};{lng2},{lat2}"
    params = {"overview": "full", "geometries": "geojson", "steps": "false"}
    try:
        with httpx.Client(timeout=settings.routing_timeout_seconds) as client:
            response = client.get(url, params=params)
            response.raise_for_status()
            payload = response.json()
        routes = payload.get("routes") or []
        if not routes:
            return fallback_route(lat1, lng1, lat2, lng2)
        route = routes[0]
        coords = route.get("geometry", {}).get("coordinates") or []
        points = [[float(lat), float(lng)] for lng, lat in coords]
        if len(points) < 2:
            points = [[lat1, lng1], [lat2, lng2]]
        return RouteResult(
            distance_km=round(float(route["distance"]) / 1000.0, 2),
            duration_minutes=max(1, round(float(route["duration"]) / 60.0)),
            points=points,
            source="osrm",
        )
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return fallback_route(lat1, lng1, lat2, lng2)
