"""Consultas espaciales optimizadas para PostgreSQL + PostGIS.

El modelo conserva lat/lng como columnas simples para mantener portabilidad de
pruebas. En producción, PostGIS filtra candidatos con ST_DWithin sobre
``geography`` y calcula la distancia real sobre la esfera dentro de SQL.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session


_NEARBY_DRIVERS_SQL = text(
    """
    WITH origin AS (
        SELECT ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography AS geog
    )
    SELECT
        u.id AS driver_id,
        ST_Distance(
            ST_SetSRID(ST_MakePoint(ul.lng, ul.lat), 4326)::geography,
            origin.geog
        ) / 1000.0 AS distance_km
    FROM users AS u
    JOIN user_locations AS ul ON ul.user_id = u.id
    JOIN driver_profiles AS dp ON dp.user_id = u.id
    CROSS JOIN origin
    WHERE u.role = 'DRIVER'
      AND u.is_online IS TRUE
      AND dp.is_verified IS TRUE
      AND ul.accuracy_m IS NOT NULL
      AND ul.accuracy_m <= :max_accuracy_m
      AND ul.updated_at >= CURRENT_TIMESTAMP - (:max_age_seconds * INTERVAL '1 second')
      AND ST_DWithin(
            ST_SetSRID(ST_MakePoint(ul.lng, ul.lat), 4326)::geography,
            origin.geog,
            :radius_m
          )
    ORDER BY distance_km ASC
    """
)


def nearby_verified_driver_distances(
    db: Session,
    lat: float,
    lng: float,
    radius_km: float,
    *,
    max_age_seconds: int = 90,
    max_accuracy_m: float = 200.0,
) -> list[tuple[int, float]] | None:
    """Devuelve ``(driver_id, distance_km)`` o ``None`` fuera de PostgreSQL."""
    if db.get_bind().dialect.name != "postgresql":
        return None

    rows = db.execute(
        _NEARBY_DRIVERS_SQL,
        {
            "lat": lat, "lng": lng, "radius_m": radius_km * 1000.0,
            "max_age_seconds": max_age_seconds, "max_accuracy_m": max_accuracy_m,
        },
    ).all()
    return [(int(row.driver_id), float(row.distance_km)) for row in rows]
