-- Puebla Ride v2: esquema de referencia. SQLAlchemy crea estas tablas automáticamente en una base nueva.
CREATE TYPE user_role AS ENUM ('CLIENT', 'DRIVER', 'ADMIN');
CREATE TYPE ride_status AS ENUM ('REQUESTED', 'ACCEPTED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED');

CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    phone VARCHAR(30) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role user_role NOT NULL,
    is_online BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE driver_profiles (
    id SERIAL PRIMARY KEY,
    user_id INTEGER UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    vehicle_make VARCHAR(80) NOT NULL,
    vehicle_model VARCHAR(80) NOT NULL,
    vehicle_color VARCHAR(40) NOT NULL,
    vehicle_year INTEGER NOT NULL,
    plate VARCHAR(20) UNIQUE NOT NULL,
    license_number VARCHAR(50) UNIQUE NOT NULL,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    rating DOUBLE PRECISION NOT NULL DEFAULT 5.0
);

CREATE TABLE user_locations (
    id SERIAL PRIMARY KEY,
    user_id INTEGER UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    lat DOUBLE PRECISION NOT NULL,
    lng DOUBLE PRECISION NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE service_areas (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL,
    center_lat DOUBLE PRECISION NOT NULL,
    center_lng DOUBLE PRECISION NOT NULL,
    radius_km DOUBLE PRECISION NOT NULL,
    base_fare DOUBLE PRECISION NOT NULL,
    per_km DOUBLE PRECISION NOT NULL,
    minimum_fare DOUBLE PRECISION NOT NULL,
    intercity_surcharge DOUBLE PRECISION NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE rides (
    id SERIAL PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES users(id),
    driver_id INTEGER REFERENCES users(id),
    origin_lat DOUBLE PRECISION NOT NULL,
    origin_lng DOUBLE PRECISION NOT NULL,
    origin_address VARCHAR(255) NOT NULL,
    destination_lat DOUBLE PRECISION NOT NULL,
    destination_lng DOUBLE PRECISION NOT NULL,
    destination_address VARCHAR(255) NOT NULL,
    status ride_status NOT NULL DEFAULT 'REQUESTED',
    distance_km DOUBLE PRECISION NOT NULL,
    estimated_minutes INTEGER NOT NULL DEFAULT 0,
    estimated_fare DOUBLE PRECISION NOT NULL,
    final_fare DOUBLE PRECISION,
    origin_zone VARCHAR(100) NOT NULL,
    destination_zone VARCHAR(100) NOT NULL,
    fare_type VARCHAR(30) NOT NULL,
    routing_source VARCHAR(30) NOT NULL,
    route_geometry TEXT,
    assigned_by VARCHAR(30),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    accepted_at TIMESTAMP,
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    cancelled_at TIMESTAMP
);

CREATE TABLE location_pings (
    id SERIAL PRIMARY KEY,
    ride_id INTEGER NOT NULL REFERENCES rides(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    lat DOUBLE PRECISION NOT NULL,
    lng DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE ride_events (
    id SERIAL PRIMARY KEY,
    ride_id INTEGER NOT NULL REFERENCES rides(id) ON DELETE CASCADE,
    actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    event_type VARCHAR(50) NOT NULL,
    detail VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_users_email ON users(email);
CREATE INDEX ix_rides_client_id ON rides(client_id);
CREATE INDEX ix_rides_driver_id ON rides(driver_id);
CREATE INDEX ix_rides_status ON rides(status);
CREATE INDEX ix_location_pings_ride_id ON location_pings(ride_id);
CREATE INDEX ix_ride_events_ride_id ON ride_events(ride_id);
CREATE UNIQUE INDEX uq_active_driver_ride ON rides(driver_id)
    WHERE driver_id IS NOT NULL AND status IN ('ACCEPTED','IN_PROGRESS');
CREATE UNIQUE INDEX uq_active_client_ride ON rides(client_id)
    WHERE status IN ('REQUESTED','ACCEPTED','IN_PROGRESS');
