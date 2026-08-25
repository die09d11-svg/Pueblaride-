from math import asin, cos, radians, sin, sqrt


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius_km = 6371.0088
    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * radius_km * asin(sqrt(a))


def should_mark_driver_arrived(
    distance_m: float,
    accuracy_m: float | None,
    radius_m: float,
    max_accuracy_m: float,
) -> bool:
    return distance_m <= radius_m and (accuracy_m is None or accuracy_m <= max_accuracy_m)
