import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api";
import useRealtime from "../useRealtime";
import MapPicker from "./MapPicker";
import RideHistory from "./RideHistory";

const fallback = { lat: 19.0414, lng: -98.2063 };

export default function ClientDashboard({ user }) {
  const [origin, setOrigin] = useState(null);
  const [destination, setDestination] = useState(null);
  const [pickMode, setPickMode] = useState("destination");
  const [estimate, setEstimate] = useState(null);
  const [currentRide, setCurrentRide] = useState(null);
  const [drivers, setDrivers] = useState([]);
  const [history, setHistory] = useState([]);
  const [view, setView] = useState("ride");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [current, rides] = await Promise.all([api("/rides/current"), api("/rides/history")]);
      setCurrentRide(current);
      setHistory(rides);
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useRealtime(() => refresh());

  async function updateLocation(point) {
    setOrigin(point);
    try {
      await api("/location", { method: "PUT", body: JSON.stringify(point) });
    } catch (_) {}
  }

  function useMyLocation() {
    if (!navigator.geolocation) return updateLocation(fallback);
    navigator.geolocation.getCurrentPosition(
      (pos) => updateLocation({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
      () => updateLocation(fallback),
      { enableHighAccuracy: true, timeout: 8000 }
    );
  }

  useEffect(() => {
    useMyLocation();
    refresh();
  }, [refresh]);

  useEffect(() => {
    if (!currentRide || !navigator.geolocation) return undefined;
    const watch = navigator.geolocation.watchPosition(
      (pos) => api("/location", {
        method: "PUT",
        body: JSON.stringify({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
      }).catch(() => {}),
      () => {},
      { enableHighAccuracy: true, maximumAge: 4000, timeout: 10000 }
    );
    return () => navigator.geolocation.clearWatch(watch);
  }, [currentRide?.id]);

  useEffect(() => {
    if (!origin || currentRide) return;
    api(`/drivers/nearby?lat=${origin.lat}&lng=${origin.lng}&radius_km=40`).then(setDrivers).catch(() => setDrivers([]));
  }, [origin, currentRide]);

  useEffect(() => {
    setEstimate(null);
    if (!origin || !destination || currentRide) return;
    const timer = setTimeout(() => {
      api("/rides/estimate", {
        method: "POST",
        body: JSON.stringify({
          origin_lat: origin.lat,
          origin_lng: origin.lng,
          destination_lat: destination.lat,
          destination_lng: destination.lng,
        }),
      }).then(setEstimate).catch((e) => setError(e.message));
    }, 250);
    return () => clearTimeout(timer);
  }, [origin, destination, currentRide]);

  function pick(mode, point) {
    if (currentRide) return;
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
      setMessage(ride.driver ? "Chofer asignado automáticamente." : "Solicitud creada; esperando un chofer disponible.");
      refresh();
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
      refresh();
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
  const routePoints = currentRide?.route_points || estimate?.route_points || [];

  return (
    <div className="dashboard-grid">
      <section className="panel map-panel">
        <MapPicker
          origin={mapOrigin}
          destination={mapDestination}
          currentLocation={origin}
          otherLocation={otherLocation}
          nearbyDrivers={currentRide ? [] : drivers}
          routePoints={routePoints}
          pickMode={currentRide ? null : pickMode}
          onPick={pick}
        />
      </section>

      <section className="panel sidebar">
        <span className="eyebrow">Cliente</span>
        <h2>Hola, {user.name}</h2>
        <div className="segmented compact-tabs">
          <button className={view === "ride" ? "active" : ""} onClick={() => setView("ride")}>Viaje</button>
          <button className={view === "history" ? "active" : ""} onClick={() => setView("history")}>Historial</button>
        </div>

        {view === "history" ? <RideHistory rides={history} role="CLIENT" /> : currentRide ? (
          <RideStatus ride={currentRide} onCancel={cancelRide} />
        ) : (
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
                <span>{estimate.fare_type === "INTERMUNICIPAL" ? "Tarifa intermunicipal" : "Tarifa local"}</span>
                <strong>${estimate.estimated_fare.toFixed(2)} MXN</strong>
                <small>{estimate.distance_km} km · aprox. {estimate.estimated_minutes} min</small>
                <small>{estimate.origin_zone} → {estimate.destination_zone}</small>
                <small>Ruta: {estimate.routing_source === "osrm" ? "vial real" : "aproximación de respaldo"}</small>
              </div>
            )}
            <button className="primary" disabled={!origin || !destination || !estimate} onClick={requestRide}>Solicitar viaje</button>
            <div className="muted">Choferes libres visibles a 40 km: {drivers.length}</div>
          </>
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
      <p>{ride.distance_km} km · {ride.estimated_minutes} min · ${ride.estimated_fare.toFixed(2)} MXN</p>
      <p className="muted">{ride.origin_zone} → {ride.destination_zone} · {ride.fare_type}</p>
      {ride.driver ? (
        <div className="driver-info">
          <strong>{ride.driver.name} {ride.driver.is_verified ? "✓" : ""}</strong>
          <span>{ride.driver.vehicle}</span>
          <span>Placa: {ride.driver.plate}</span>
          <span>Calificación: {ride.driver.rating?.toFixed?.(1) || "—"}</span>
          <span>Tel: {ride.driver.phone}</span>
          <span>Asignación: {ride.assigned_by === "AUTO" ? "automática" : "manual"}</span>
        </div>
      ) : <p className="muted">No hay chofer libre dentro del radio automático; la solicitud queda visible para choferes conectados.</p>}
      {ride.status !== "IN_PROGRESS" && <button className="danger" onClick={onCancel}>Cancelar viaje</button>}
    </div>
  );
}
