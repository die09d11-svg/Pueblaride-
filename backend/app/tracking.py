from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .config import settings
from .models import Ride, RideStatus
from .routing import get_route
from .services import haversine_km


def _round_meters(value_km: float) -> float:
    return round(value_km * 1000.0, 1)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def build_live_tracking(ride: Ride, now: datetime | None = None) -> dict:
    """Calcula seguimiento/ETA desde las posiciones persistidas más recientes.

    El punto de recogida confirmado permanece fijo. La posición del cliente se
    utiliza para indicar si sigue cerca de ese punto; la ruta del chofer se
    recalcula contra el punto operativo correspondiente.
    """
    now = _utc(now) or datetime.now(timezone.utc)
    driver_location = ride.driver.location if ride.driver else None
    client_location = ride.client.location if ride.client else None

    # Nunca presentar una posición antigua/imprecisa como "en tiempo real".
    if driver_location:
        driver_updated = _utc(driver_location.updated_at)
        driver_accuracy = getattr(driver_location, "accuracy_m", None)
        if (
            driver_updated is None
            or driver_accuracy is None
            or driver_accuracy > settings.driver_online_max_accuracy_m
            or driver_updated < now - timedelta(seconds=settings.driver_location_max_age_seconds)
        ):
            driver_location = None

    result = {
        "ride_id": ride.id,
        "status": ride.status,
        "active_leg": "WAITING_DRIVER",
        "driver_lat": driver_location.lat if driver_location else None,
        "driver_lng": driver_location.lng if driver_location else None,
        "driver_accuracy_m": getattr(driver_location, "accuracy_m", None) if driver_location else None,
        "driver_location_updated_at": _utc(driver_location.updated_at) if driver_location else None,
        "client_lat": client_location.lat if client_location else None,
        "client_lng": client_location.lng if client_location else None,
        "client_accuracy_m": getattr(client_location, "accuracy_m", None) if client_location else None,
        "client_location_updated_at": _utc(client_location.updated_at) if client_location else None,
        "client_distance_to_pickup_m": None,
        "driver_distance_to_pickup_km": None,
        "driver_distance_to_destination_km": None,
        "pickup_eta_minutes": None,
        "pickup_eta_at": None,
        "destination_eta_minutes": None,
        "destination_eta_at": None,
        "routing_source": None,
        "route_points": [],
        "generated_at": now,
    }

    if client_location:
        result["client_distance_to_pickup_m"] = _round_meters(
            haversine_km(client_location.lat, client_location.lng, ride.origin_lat, ride.origin_lng)
        )

    if not driver_location or not ride.driver_id:
        return result

    if ride.status == RideStatus.ACCEPTED:
        route = get_route(driver_location.lat, driver_location.lng, ride.origin_lat, ride.origin_lng)
        pickup_minutes = route.duration_minutes
        total_to_destination = pickup_minutes + settings.pickup_boarding_buffer_minutes + ride.estimated_minutes
        result.update(
            active_leg="TO_PICKUP",
            driver_distance_to_pickup_km=route.distance_km,
            pickup_eta_minutes=pickup_minutes,
            pickup_eta_at=now + timedelta(minutes=pickup_minutes),
            destination_eta_minutes=total_to_destination,
            destination_eta_at=now + timedelta(minutes=total_to_destination),
            routing_source=route.source,
            route_points=route.points,
        )
        return result

    if ride.status == RideStatus.DRIVER_ARRIVED:
        total_to_destination = settings.pickup_boarding_buffer_minutes + ride.estimated_minutes
        result.update(
            active_leg="AT_PICKUP",
            driver_distance_to_pickup_km=0.0,
            pickup_eta_minutes=0,
            pickup_eta_at=_utc(ride.arrived_at) or now,
            destination_eta_minutes=total_to_destination,
            destination_eta_at=now + timedelta(minutes=total_to_destination),
            routing_source=ride.routing_source,
            route_points=[[driver_location.lat, driver_location.lng], [ride.origin_lat, ride.origin_lng]],
        )
        return result

    if ride.status == RideStatus.IN_PROGRESS:
        route = get_route(driver_location.lat, driver_location.lng, ride.destination_lat, ride.destination_lng)
        destination_minutes = route.duration_minutes
        result.update(
            active_leg="TO_DESTINATION",
            driver_distance_to_destination_km=route.distance_km,
            destination_eta_minutes=destination_minutes,
            destination_eta_at=now + timedelta(minutes=destination_minutes),
            routing_source=route.source,
            route_points=route.points,
        )
        return result

    if ride.status == RideStatus.COMPLETED:
        result["active_leg"] = "COMPLETED"
    elif ride.status == RideStatus.CANCELLED:
        result["active_leg"] = "CANCELLED"
    elif ride.status == RideStatus.SCHEDULED:
        result["active_leg"] = "SCHEDULED"
    return result
