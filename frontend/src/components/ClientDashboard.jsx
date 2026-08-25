import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import MapPicker from "./MapPicker";

const defaultOrigin = { lat: 19.0414, lng: -98.2063 };

export default function ClientDashboard({ user }) {
  const [origin, setOrigin] = useState(null);
  const [destination, setDestination] = useState(null);
  const [pickMode, setPickMode] = useState("destination");
  const [estimate, setEstimate] = useState(null);
  const [currentRide, setCurrentRide] = useState(null);
  const [drivers, setDrivers] = useState([]);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const active = Boolean(currentRide);

  async function refreshRide() {
    try {
      const ride = await api("/rides/current");
      setCurrentRide(ride);
    } catch (e) {
      setError(e.message);
    }
  }

  async function updateLocation(point) {
    setOrigin(point);
    try {
      await api("/location", { method: "PUT", body: JSON.stringify(point) });
    } catch (_) {}
  }

  function useMyLocation() {
    setError("");
    if (!navigator.geolocation) {
      updateLocation(defaultOrigin);
      setMessage("Tu navegador no ofrece GPS; se usó el centro de Puebla como origen.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => updateLocation({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
      () => {
        updateLocation(defaultOrigin);
        setMessage("No se pudo obtener tu GPS; se usó el centro de Puebla como origen.");
      },
      { enableHighAccuracy: true, timeout: 8000 }
    );
  }

  useEffect(() => {
    useMyLocation();
    refreshRide();
    const timer = setInterval(refreshRide, 3000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    if (!origin) return;
    api(`/drivers/nearby?lat=${origin.lat}&lng=${origin.lng}&radius_km=40`).then(setDrivers).catch(() => setDrivers([]));
  }, [origin, currentRide]);

  useEffect(() => {
    if (!origin || !destination) {
      setEstimate(null);
      return;
    }
    api("/rides/estimate", {
      method: "POST",
      body: JSON.stringify({
        origin_lat: origin.lat,
        origin_lng: origin.lng,
        destination_lat: destination.lat,
        destination_lng: destination.lng,
      }),
    }).then(setEstimate).catch((e) => setError(e.message));
  }, [origin, destination]);

  function pick(mode, point) {
    if (active) return;
    if (mode === "origin") updateLocation(point);
    if (mode === "destination") setDestination(point);
  }

  async function requestRide() {
    if (!origin || !destination) return;
    setError("");
    try {
      const ride = await api("/rides", {
        method: "POST",
        body: JSON.stringify({
          origin_lat: origin.lat,
          origin_lng: origin.lng,
          destination_lat: destination.lat,
          destination_lng: destination.lng,
          origin_address: `Origen ${origin.lat.toFixed(5)}, ${origin.lng.toFixed(5)}`,
          destination_address: `Destino ${destination.lat.toFixed(5)}, ${destination.lng.toFixed(5)}`,
        }),
      });
      setCurrentRide(ride);
      setMessage("Viaje solicitado. Los choferes en línea ya pueden verlo.");
    } catch (e) {
      setError(e.message);
    }
  }

  async function cancelRide() {
    if (!currentRide) return;
    try {
      await api(`/rides/${currentRide.id}/cancel`, { method: "POST" });
      setCurrentRide(null);
      setMessage("Viaje cancelado.");
    } catch (e) {
      setError(e.message);
    }
  }

  const otherLocation = useMemo(() => {
    const d = currentRide?.driver;
    return d?.lat != null && d?.lng != null ? { lat: d.lat, lng: d.lng } : null;
  }, [currentRide]);

  const mapOrigin = currentRide ? { lat: currentRide.origin_lat, lng: currentRide.origin_lng } : origin;
  const mapDestination = currentRide ? { lat: currentRide.destination_lat, lng: currentRide.destination_lng } : destination;

  return (
    <div className="dashboard-grid">
      <section className="panel map-panel">
        <MapPicker
          origin={mapOrigin}
          destination={mapDestination}
          currentLocation={origin}
          otherLocation={otherLocation}
          nearbyDrivers={active ? [] : drivers}
          pickMode={active ? null : pickMode}
          onPick={pick}
        />
      </section>

      <section className="panel sidebar">
        <span className="eyebrow">Cliente</span>
        <h2>Hola, {user.name}</h2>

        {!active ? (
          <>
            <div className="segmented">
              <button className={pickMode === "origin" ? "active" : ""} onClick={() => setPickMode("origin")}>Elegir origen</button>
              <button className={pickMode === "destination" ? "active" : ""} onClick={() => setPickMode("destination")}>Elegir destino</button>
            </div>
            <button className="secondary" onClick={useMyLocation}>Usar mi ubicación</button>

            <div className="trip-points">
              <div><strong>Origen</strong><span>{origin ? `${origin.lat.toFixed(5)}, ${origin.lng.toFixed(5)}` : "Sin seleccionar"}</span></div>
              <div><strong>Destino</strong><span>{destination ? `${destination.lat.toFixed(5)}, ${destination.lng.toFixed(5)}` : "Haz clic en el mapa"}</span></div>
            </div>

            {estimate && (
              <div className="fare-card">
                <span>Estimación</span>
                <strong>${estimate.estimated_fare.toFixed(2)} MXN</strong>
                <small>{estimate.distance_km} km · aprox. {estimate.estimated_minutes} min</small>
              </div>
            )}
            <button className="primary" disabled={!origin || !destination} onClick={requestRide}>Solicitar viaje</button>
            <div className="muted">Choferes visibles en un radio de 40 km: {drivers.length}</div>
          </>
        ) : (
          <RideStatus ride={currentRide} onCancel={cancelRide} />
        )}

        {message && <div className="success">{message}</div>}
        {error && <div className="error">{error}</div>}
      </section>
    </div>
  );
}

function RideStatus({ ride, onCancel }) {
  const labels = {
    REQUESTED: "Buscando chofer",
    ACCEPTED: "Chofer en camino",
    IN_PROGRESS: "Viaje en curso",
  };
  return (
    <div className="ride-card">
      <div className="status-pill">{labels[ride.status] || ride.status}</div>
      <h3>Viaje #{ride.id}</h3>
      <p>{ride.distance_km} km · ${ride.estimated_fare.toFixed(2)} MXN</p>
      {ride.driver ? (
        <div className="driver-info">
          <strong>{ride.driver.name}</strong>
          <span>{ride.driver.vehicle}</span>
          <span>Placa: {ride.driver.plate}</span>
          <span>Tel: {ride.driver.phone}</span>
        </div>
      ) : <p className="muted">Esperando que un chofer acepte la solicitud…</p>}
      {ride.status !== "IN_PROGRESS" && <button className="danger" onClick={onCancel}>Cancelar viaje</button>}
    </div>
  );
}
