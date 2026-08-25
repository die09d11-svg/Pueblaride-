import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import MapPicker from "./MapPicker";

const fallback = { lat: 19.0520, lng: -98.2130 };

export default function DriverDashboard({ user, onUserChange }) {
  const [location, setLocation] = useState(null);
  const [currentRide, setCurrentRide] = useState(null);
  const [available, setAvailable] = useState([]);
  const [error, setError] = useState("");

  async function refresh() {
    try {
      const current = await api("/rides/current");
      setCurrentRide(current);
      if (!current && user.is_online) setAvailable(await api("/rides/available"));
      else setAvailable([]);
    } catch (e) {
      setError(e.message);
    }
  }

  async function sendLocation(point) {
    setLocation(point);
    try {
      await api("/location", { method: "PUT", body: JSON.stringify(point) });
    } catch (_) {}
  }

  function locate() {
    if (!navigator.geolocation) return sendLocation(fallback);
    navigator.geolocation.getCurrentPosition(
      (pos) => sendLocation({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
      () => sendLocation(fallback),
      { enableHighAccuracy: true, timeout: 8000 }
    );
  }

  useEffect(() => {
    locate();
    refresh();
    const timer = setInterval(() => {
      locate();
      refresh();
    }, 3000);
    return () => clearInterval(timer);
  }, [user.is_online]);

  async function toggleOnline() {
    try {
      await api("/driver/online", { method: "PUT", body: JSON.stringify({ is_online: !user.is_online }) });
      onUserChange({ ...user, is_online: !user.is_online });
    } catch (e) {
      setError(e.message);
    }
  }

  async function action(rideId, name) {
    try {
      const ride = await api(`/rides/${rideId}/${name}`, { method: "POST" });
      setCurrentRide(name === "complete" || name === "cancel" ? null : ride);
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  const mapOrigin = currentRide ? { lat: currentRide.origin_lat, lng: currentRide.origin_lng } : null;
  const mapDestination = currentRide ? { lat: currentRide.destination_lat, lng: currentRide.destination_lng } : null;
  const clientLocation = useMemo(() => {
    const c = currentRide?.client;
    return c?.lat != null && c?.lng != null ? { lat: c.lat, lng: c.lng } : null;
  }, [currentRide]);

  return (
    <div className="dashboard-grid">
      <section className="panel map-panel">
        <MapPicker
          origin={mapOrigin}
          destination={mapDestination}
          currentLocation={location}
          otherLocation={clientLocation}
          pickMode={null}
          onPick={() => {}}
        />
      </section>

      <section className="panel sidebar">
        <span className="eyebrow">Chofer</span>
        <h2>Hola, {user.name}</h2>
        <div className="vehicle-box">
          <strong>{user.driver_profile?.vehicle_make} {user.driver_profile?.vehicle_model}</strong>
          <span>{user.driver_profile?.vehicle_color} · {user.driver_profile?.plate}</span>
        </div>

        <button className={user.is_online ? "online-button online" : "online-button"} onClick={toggleOnline}>
          {user.is_online ? "En línea · dejar de recibir viajes" : "Desconectado · ponerme en línea"}
        </button>

        {currentRide ? (
          <ActiveDriverRide ride={currentRide} action={action} />
        ) : (
          <>
            <h3>Solicitudes disponibles</h3>
            {!user.is_online && <p className="muted">Ponte en línea para recibir solicitudes.</p>}
            {user.is_online && available.length === 0 && <p className="muted">No hay viajes pendientes por ahora.</p>}
            <div className="ride-list">
              {available.map((ride) => (
                <article key={ride.id} className="ride-request">
                  <div>
                    <strong>{ride.client.name}</strong>
                    <span>{ride.distance_km} km · ${ride.estimated_fare.toFixed(2)} MXN</span>
                  </div>
                  <button className="primary" onClick={() => action(ride.id, "accept")}>Aceptar</button>
                </article>
              ))}
            </div>
          </>
        )}

        {error && <div className="error">{error}</div>}
      </section>
    </div>
  );
}

function ActiveDriverRide({ ride, action }) {
  return (
    <div className="ride-card">
      <div className="status-pill">{ride.status}</div>
      <h3>Viaje #{ride.id}</h3>
      <div className="driver-info">
        <strong>Cliente: {ride.client.name}</strong>
        <span>{ride.client.phone}</span>
        <span>{ride.distance_km} km · ${ride.estimated_fare.toFixed(2)} MXN</span>
      </div>
      {ride.status === "ACCEPTED" && <button className="primary" onClick={() => action(ride.id, "start")}>Iniciar viaje</button>}
      {ride.status === "IN_PROGRESS" && <button className="primary" onClick={() => action(ride.id, "complete")}>Finalizar viaje</button>}
      {ride.status === "ACCEPTED" && <button className="danger" onClick={() => action(ride.id, "cancel")}>Cancelar</button>}
    </div>
  );
}
