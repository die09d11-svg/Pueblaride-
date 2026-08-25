import json

from .models import Ride, User


def person_summary(user: User | None):
    if user is None:
        return None
    location = user.location
    return {
        "id": user.id,
        "name": user.name,
        "phone": user.phone,
        "lat": location.lat if location else None,
        "lng": location.lng if location else None,
    }


def driver_summary(user: User | None):
    if user is None:
        return None
    profile = user.driver_profile
    base = person_summary(user)
    base.update(
        {
            "vehicle": f"{profile.vehicle_make} {profile.vehicle_model} {profile.vehicle_color}" if profile else None,
            "plate": profile.plate if profile else None,
            "is_verified": profile.is_verified if profile else None,
            "rating": profile.rating if profile else None,
        }
    )
    return base


def ride_to_dict(ride: Ride):
    try:
        points = json.loads(ride.route_geometry) if ride.route_geometry else []
    except (TypeError, json.JSONDecodeError):
        points = []
    if not points:
        points = [[ride.origin_lat, ride.origin_lng], [ride.destination_lat, ride.destination_lng]]
    return {
        "id": ride.id,
        "status": ride.status,
        "origin_lat": ride.origin_lat,
        "origin_lng": ride.origin_lng,
        "origin_address": ride.origin_address,
        "destination_lat": ride.destination_lat,
        "destination_lng": ride.destination_lng,
        "destination_address": ride.destination_address,
        "distance_km": ride.distance_km,
        "estimated_minutes": ride.estimated_minutes,
        "estimated_fare": ride.estimated_fare,
        "final_fare": ride.final_fare,
        "platform_fee": ride.platform_fee,
        "driver_payout": ride.driver_payout,
        "surge_multiplier": ride.surge_multiplier,
        "origin_zone": ride.origin_zone,
        "destination_zone": ride.destination_zone,
        "fare_type": ride.fare_type,
        "routing_source": ride.routing_source,
        "route_points": points,
        "assigned_by": ride.assigned_by,
        "payment_method": ride.payment_method,
        "payment_status": ride.payment_status,
        "scheduled_for": ride.scheduled_for,
        "passenger_count": ride.passenger_count,
        "trip_notes": ride.trip_notes,
        "share_token": ride.share_token,
        "created_at": ride.created_at,
        "accepted_at": ride.accepted_at,
        "arrived_at": ride.arrived_at,
        "started_at": ride.started_at,
        "completed_at": ride.completed_at,
        "cancelled_at": ride.cancelled_at,
        "client": person_summary(ride.client),
        "driver": driver_summary(ride.driver),
    }
