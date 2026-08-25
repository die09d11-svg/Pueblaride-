from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import ServiceArea
from .services import haversine_km


@dataclass
class FareResult:
    fare: float
    origin_zone: str
    destination_zone: str
    fare_type: str


def locate_service_area(db: Session, lat: float, lng: float) -> ServiceArea | None:
    areas = db.scalars(select(ServiceArea).where(ServiceArea.active.is_(True))).all()
    candidates: list[tuple[float, ServiceArea]] = []
    for area in areas:
        distance = haversine_km(lat, lng, area.center_lat, area.center_lng)
        if distance <= area.radius_km:
            candidates.append((distance, area))
    return min(candidates, key=lambda item: item[0])[1] if candidates else None


def calculate_fare(db: Session, distance_km: float, origin_lat: float, origin_lng: float, destination_lat: float, destination_lng: float) -> FareResult:
    origin = locate_service_area(db, origin_lat, origin_lng)
    destination = locate_service_area(db, destination_lat, destination_lng)

    origin_name = origin.name if origin else "Fuera de zona"
    destination_name = destination.name if destination else "Fuera de zona"

    if origin and destination and origin.id == destination.id:
        fare = max(origin.minimum_fare, origin.base_fare + distance_km * origin.per_km)
        return FareResult(round(fare, 2), origin_name, destination_name, "LOCAL")

    surcharge = 35.0
    if origin and destination:
        surcharge = max(origin.intercity_surcharge, destination.intercity_surcharge)
    elif origin:
        surcharge = origin.intercity_surcharge
    elif destination:
        surcharge = destination.intercity_surcharge

    fare = max(
        settings.intercity_minimum_fare_mxn,
        surcharge + distance_km * settings.intercity_per_km_mxn,
    )
    return FareResult(round(fare, 2), origin_name, destination_name, "INTERMUNICIPAL")
