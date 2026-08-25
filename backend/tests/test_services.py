from app.services import estimate_ride, haversine_km


def test_haversine_same_point():
    assert haversine_km(19.0414, -98.2063, 19.0414, -98.2063) == 0


def test_estimate_is_positive():
    distance, fare, minutes = estimate_ride(19.0414, -98.2063, 19.0641, -98.3035)
    assert distance > 0
    assert fare >= 45
    assert minutes >= 2
