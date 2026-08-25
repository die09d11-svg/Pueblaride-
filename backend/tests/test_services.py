from app.routing import fallback_route
from app.security import create_access_token, decode_access_token, hash_password, verify_password
from app.services import haversine_km, should_mark_driver_arrived


def test_haversine_same_point():
    assert haversine_km(19.0414, -98.2063, 19.0414, -98.2063) == 0


def test_fallback_route_is_positive():
    route = fallback_route(19.0414, -98.2063, 19.0641, -98.3035)
    assert route.distance_km > 0
    assert route.duration_minutes >= 2
    assert route.source == "fallback"
    assert len(route.points) == 2


def test_password_hashing():
    hashed = hash_password("Demo1234")
    assert verify_password("Demo1234", hashed)
    assert not verify_password("Incorrecta", hashed)


def test_jwt_round_trip():
    token = create_access_token(42)
    assert decode_access_token(token) == 42


def test_driver_arrival_geofence():
    assert should_mark_driver_arrived(35, 12, 70, 120)
    assert should_mark_driver_arrived(35, None, 70, 120)
    assert not should_mark_driver_arrived(95, 12, 70, 120)
    assert not should_mark_driver_arrived(35, 300, 70, 120)
