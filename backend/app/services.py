from math import asin, cos, radians, sin, sqrt


BASE_FARE_MXN = 28.0
PER_KM_MXN = 10.5
MINIMUM_FARE_MXN = 45.0
AVERAGE_SPEED_KMH = 32.0


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius_km = 6371.0088
    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * radius_km * asin(sqrt(a))


def estimate_ride(lat1: float, lng1: float, lat2: float, lng2: float) -> tuple[float, float, int]:
    straight_km = haversine_km(lat1, lng1, lat2, lng2)
    # Factor simple para aproximar calles cuando no se dispone de un motor de ruteo.
    road_km = max(straight_km * 1.22, 0.5)
    fare = max(MINIMUM_FARE_MXN, BASE_FARE_MXN + road_km * PER_KM_MXN)
    minutes = max(2, round(road_km / AVERAGE_SPEED_KMH * 60))
    return round(road_km, 2), round(fare, 2), minutes
