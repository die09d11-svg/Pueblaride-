-- Puebla Ride v3.5: esquema de referencia PostgreSQL.
-- En una base nueva SQLAlchemy crea las tablas automáticamente al iniciar la API.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE TYPE user_role AS ENUM ('CLIENT', 'DRIVER', 'ADMIN');
CREATE TYPE ride_status AS ENUM ('SCHEDULED', 'REQUESTED', 'ACCEPTED', 'DRIVER_ARRIVED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED');
CREATE TYPE payment_method AS ENUM ('CASH', 'TRANSFER', 'CARD');
CREATE TYPE payment_status AS ENUM ('PENDING', 'PAID', 'FAILED', 'REFUNDED');
CREATE TYPE document_status AS ENUM ('PENDING', 'VERIFIED', 'REJECTED');
CREATE TYPE emergency_status AS ENUM ('OPEN', 'ACKNOWLEDGED', 'RESOLVED');
CREATE TYPE payment_record_method AS ENUM ('CASH', 'TRANSFER', 'CARD');
CREATE TYPE payment_record_status AS ENUM ('PENDING', 'PAID', 'FAILED', 'REFUNDED');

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
    accuracy_m DOUBLE PRECISION,
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_user_locations_geography
ON user_locations USING GIST
((ST_SetSRID(ST_MakePoint(lng, lat), 4326)::geography));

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
    platform_fee DOUBLE PRECISION,
    driver_payout DOUBLE PRECISION,
    surge_multiplier DOUBLE PRECISION NOT NULL DEFAULT 1.0,
    origin_zone VARCHAR(100) NOT NULL,
    destination_zone VARCHAR(100) NOT NULL,
    fare_type VARCHAR(30) NOT NULL,
    routing_source VARCHAR(30) NOT NULL,
    route_geometry TEXT,
    assigned_by VARCHAR(30),
    payment_method payment_method NOT NULL DEFAULT 'CASH',
    payment_status payment_status NOT NULL DEFAULT 'PENDING',
    scheduled_for TIMESTAMP,
    passenger_count INTEGER NOT NULL DEFAULT 1,
    trip_notes VARCHAR(500),
    share_token VARCHAR(64) UNIQUE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    accepted_at TIMESTAMP,
    arrived_at TIMESTAMP,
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

CREATE TABLE emergency_contacts (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    phone VARCHAR(30) NOT NULL,
    relationship_name VARCHAR(80),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_emergency_contact_user_phone UNIQUE(user_id, phone)
);

CREATE TABLE emergency_events (
    id SERIAL PRIMARY KEY,
    ride_id INTEGER NOT NULL REFERENCES rides(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    lat DOUBLE PRECISION,
    lng DOUBLE PRECISION,
    status emergency_status NOT NULL DEFAULT 'OPEN',
    note VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMP
);

CREATE TABLE ratings (
    id SERIAL PRIMARY KEY,
    ride_id INTEGER NOT NULL REFERENCES rides(id) ON DELETE CASCADE,
    author_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    score INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
    comment VARCHAR(500),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_rating_ride_author UNIQUE(ride_id, author_id)
);

CREATE TABLE chat_messages (
    id SERIAL PRIMARY KEY,
    ride_id INTEGER NOT NULL REFERENCES rides(id) ON DELETE CASCADE,
    sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body VARCHAR(1000) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE driver_documents (
    id SERIAL PRIMARY KEY,
    driver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    document_type VARCHAR(50) NOT NULL,
    original_name VARCHAR(255) NOT NULL,
    stored_name VARCHAR(255) NOT NULL,
    content_type VARCHAR(120) NOT NULL,
    status document_status NOT NULL DEFAULT 'PENDING',
    review_note VARCHAR(255),
    uploaded_at TIMESTAMP NOT NULL DEFAULT NOW(),
    reviewed_at TIMESTAMP,
    CONSTRAINT uq_driver_document_type UNIQUE(driver_id, document_type)
);

CREATE TABLE payment_records (
    id SERIAL PRIMARY KEY,
    ride_id INTEGER UNIQUE NOT NULL REFERENCES rides(id) ON DELETE CASCADE,
    method payment_record_method NOT NULL,
    status payment_record_status NOT NULL DEFAULT 'PENDING',
    amount_mxn DOUBLE PRECISION NOT NULL,
    provider VARCHAR(50) NOT NULL DEFAULT 'manual',
    provider_reference VARCHAR(120),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    paid_at TIMESTAMP
);

CREATE TABLE notifications (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ride_id INTEGER REFERENCES rides(id) ON DELETE CASCADE,
    notification_type VARCHAR(60) NOT NULL,
    title VARCHAR(140) NOT NULL,
    body VARCHAR(500) NOT NULL,
    data_json TEXT,
    read_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE push_subscriptions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    endpoint TEXT UNIQUE NOT NULL,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    expiration_time DOUBLE PRECISION,
    user_agent VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_users_email ON users(email);
CREATE INDEX ix_rides_client_id ON rides(client_id);
CREATE INDEX ix_rides_driver_id ON rides(driver_id);
CREATE INDEX ix_rides_status ON rides(status);
CREATE INDEX ix_rides_scheduled_for ON rides(scheduled_for);
CREATE INDEX ix_location_pings_ride_id ON location_pings(ride_id);
CREATE INDEX ix_ride_events_ride_id ON ride_events(ride_id);
CREATE INDEX ix_emergency_events_ride_id ON emergency_events(ride_id);
CREATE INDEX ix_chat_messages_ride_id ON chat_messages(ride_id);
CREATE INDEX ix_driver_documents_driver_id ON driver_documents(driver_id);
CREATE INDEX ix_notifications_user_id ON notifications(user_id);
CREATE INDEX ix_notifications_created_at ON notifications(created_at);
CREATE INDEX ix_push_subscriptions_user_id ON push_subscriptions(user_id);
CREATE UNIQUE INDEX uq_active_driver_ride ON rides(driver_id)
    WHERE driver_id IS NOT NULL AND status IN ('ACCEPTED','DRIVER_ARRIVED','IN_PROGRESS');
CREATE UNIQUE INDEX uq_active_client_ride ON rides(client_id)
    WHERE status IN ('REQUESTED','ACCEPTED','DRIVER_ARRIVED','IN_PROGRESS');
