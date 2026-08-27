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


def test_live_tracking_to_pickup_uses_driver_position(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from app.models import RideStatus
    from app.routing import RouteResult
    import app.tracking as tracking

    monkeypatch.setattr(
        tracking,
        "get_route",
        lambda *_args: RouteResult(3.2, 8, [[19.05, -98.21], [19.04, -98.20]], "test"),
    )
    now = datetime(2026, 8, 27, 16, 0, tzinfo=timezone.utc)
    ride = SimpleNamespace(
        id=10,
        status=RideStatus.ACCEPTED,
        origin_lat=19.04,
        origin_lng=-98.20,
        destination_lat=18.91,
        destination_lng=-98.43,
        estimated_minutes=25,
        routing_source="osrm",
        arrived_at=None,
        driver_id=2,
        driver=SimpleNamespace(location=SimpleNamespace(lat=19.05, lng=-98.21, accuracy_m=14, updated_at=now.replace(tzinfo=None))),
        client=SimpleNamespace(location=SimpleNamespace(lat=19.0401, lng=-98.2001, accuracy_m=18, updated_at=now.replace(tzinfo=None))),
    )
    live = tracking.build_live_tracking(ride, now=now)
    assert live["active_leg"] == "TO_PICKUP"
    assert live["pickup_eta_minutes"] == 8
    assert live["driver_distance_to_pickup_km"] == 3.2
    assert live["destination_eta_minutes"] == 8 + 2 + 25
    assert live["route_points"][0] == [19.05, -98.21]
    assert live["client_distance_to_pickup_m"] < 100
    assert live["driver_accuracy_m"] == 14
    assert live["client_accuracy_m"] == 18


def test_live_tracking_in_progress_recalculates_destination(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from app.models import RideStatus
    from app.routing import RouteResult
    import app.tracking as tracking

    monkeypatch.setattr(
        tracking,
        "get_route",
        lambda *_args: RouteResult(12.4, 19, [[19.02, -98.22], [18.91, -98.43]], "test"),
    )
    now = datetime(2026, 8, 27, 16, 0, tzinfo=timezone.utc)
    ride = SimpleNamespace(
        id=11,
        status=RideStatus.IN_PROGRESS,
        origin_lat=19.04,
        origin_lng=-98.20,
        destination_lat=18.91,
        destination_lng=-98.43,
        estimated_minutes=30,
        routing_source="osrm",
        arrived_at=None,
        driver_id=2,
        driver=SimpleNamespace(location=SimpleNamespace(lat=19.02, lng=-98.22, accuracy_m=12, updated_at=now.replace(tzinfo=None))),
        client=SimpleNamespace(location=SimpleNamespace(lat=19.02, lng=-98.22, accuracy_m=12, updated_at=now.replace(tzinfo=None))),
    )
    live = tracking.build_live_tracking(ride, now=now)
    assert live["active_leg"] == "TO_DESTINATION"
    assert live["destination_eta_minutes"] == 19
    assert live["driver_distance_to_destination_km"] == 12.4
    assert live["pickup_eta_minutes"] is None


def test_location_operational_requires_recent_accurate_sample():
    from datetime import datetime, timedelta
    from app.services import is_location_operational

    now = datetime(2026, 8, 27, 16, 0, 0)
    assert is_location_operational(now - timedelta(seconds=20), 18, now=now, max_age_seconds=90, max_accuracy_m=200)
    assert not is_location_operational(now - timedelta(seconds=120), 18, now=now, max_age_seconds=90, max_accuracy_m=200)
    assert not is_location_operational(now - timedelta(seconds=20), 900, now=now, max_age_seconds=90, max_accuracy_m=200)
    assert not is_location_operational(now - timedelta(seconds=20), None, now=now, max_age_seconds=90, max_accuracy_m=200)


def test_live_tracking_hides_stale_driver_position():
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    from app.models import RideStatus
    import app.tracking as tracking

    now = datetime(2026, 8, 27, 16, 0, tzinfo=timezone.utc)
    old = (now - timedelta(minutes=5)).replace(tzinfo=None)
    ride = SimpleNamespace(
        id=12,
        status=RideStatus.ACCEPTED,
        origin_lat=19.04,
        origin_lng=-98.20,
        destination_lat=18.91,
        destination_lng=-98.43,
        estimated_minutes=30,
        routing_source="osrm",
        arrived_at=None,
        driver_id=2,
        driver=SimpleNamespace(location=SimpleNamespace(lat=19.02, lng=-98.22, accuracy_m=20, updated_at=old)),
        client=SimpleNamespace(location=None),
    )
    live = tracking.build_live_tracking(ride, now=now)
    assert live["driver_lat"] is None
    assert live["driver_lng"] is None
    assert live["active_leg"] == "WAITING_DRIVER"
