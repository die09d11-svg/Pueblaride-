import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api";
import useRealtime from "../useRealtime";
import AddressSearch from "./AddressSearch";
import ChatBox from "./ChatBox";
import MapPicker from "./MapPicker";
import RideHistory from "./RideHistory";
import SafetyPanel from "./SafetyPanel";
import MapsActions from "./MapsActions";

const fallback = { lat: 19.0414, lng: -98.2063 };

function defaultScheduleValue() {
  const d = new Date(Date.now() + 60 * 60 * 1000);
  const local = new Date(d.getTime() - d.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 16);
}

export default function ClientDashboard({ user }) {
  const [origin, setOrigin] = useState(null);
  const [destination, setDestination] = useState(null);
  const [originAddress, setOriginAddress] = useState("");
  const [destinationAddress, setDestinationAddress] = useState("");
  const [pickMode, setPickMode] = useState("destination");
  const [estimate, setEstimate] = useState(null);
  const [currentRide, setCurrentRide] = useState(null);
  const [drivers, setDrivers] = useState([]);
  const [history, setHistory] = useState([]);
  const [scheduled, setScheduled] = useState([]);
  const [paymentConfig, setPaymentConfig] = useState(null);
  const [paymentMethod, setPaymentMethod] = useState("CASH");
  const [passengers, setPassengers] = useState(1);
  const [tripNotes, setTripNotes] = useState("");
  const [scheduleEnabled, setScheduleEnabled] = useState(false);
  const [scheduledFor, setScheduledFor] = useState(defaultScheduleValue());
  const [view, setView] = useState("ride");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [current, rides, planned] = await Promise.all([
        api("/rides/current"),
        api("/rides/history"),
        api("/rides/scheduled"),
      ]);
      setCurrentRide(current);
      setHistory(rides);
      setScheduled(planned);
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useRealtime((event) => {
    if (["ride_update", "location", "sos", "chat", "notification"].includes(event.type)) refresh();
  });

  async function updateLocation(point, address = "Mi ubicación") {
    setOrigin(point);
    setOriginAddress(address);
    try {
      await api("/location", { method: "PUT", body: JSON.stringify({ lat: point.lat, lng: point.lng }) });
    } catch (_) {}
  }

  function useMyLocation() {
    if (!navigator.geolocation) return updateLocation(fallback, "Ubicación aproximada en Puebla");
    navigator.geolocation.getCurrentPosition(
      (pos) => updateLocation({ lat: pos.coords.latitude, lng: pos.coords.longitude }, "Mi ubicación actual"),
      () => updateLocation(fallback, "Ubicación aproximada en Puebla"),
      { enableHighAccuracy: true, timeout: 8000 }
    );
  }

  useEffect(() => {
    useMyLocation();
    refresh();
    api("/payments/config").then(setPaymentConfig).catch(() => {});
  }, [refresh]);

  useEffect(() => {
    if (!currentRide || !navigator.geolocation) return undefined;
    const watch = navigator.geolocation.watchPosition(
      (pos) => api("/location", {
        method: "PUT",
        body: JSON.stringify({ lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy_m: pos.coords.accuracy }),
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
          scheduled_for: scheduleEnabled && scheduledFor ? new Date(scheduledFor).toISOString() : null,
        }),
      }).then(setEstimate).catch((e) => setError(e.message));
    }, 300);
    return () => clearTimeout(timer);
  }, [origin, destination, currentRide, scheduleEnabled, scheduledFor]);

  function pick(mode, point) {
    if (currentRide) return;
    if (mode === "origin") updateLocation(point, `Origen ${point.lat.toFixed(5)}, ${point.lng.toFixed(5)}`);
    if (mode === "destination") {
      setDestination(point);
      setDestinationAddress(`Destino ${point.lat.toFixed(5)}, ${point.lng.toFixed(5)}`);
    }
  }

  function selectAddress(mode, point) {
    if (mode === "origin") updateLocation(point, point.address);
    else {
      setDestination({ lat: point.lat, lng: point.lng });
      setDestinationAddress(point.address);
    }
  }

  async function requestRide() {
    if (!origin || !destination) return;
    setError("");
    setMessage("");
    try {
      const body = {
        origin_lat: origin.lat,
        origin_lng: origin.lng,
        destination_lat: destination.lat,
        destination_lng: destination.lng,
        origin_address: originAddress || `Origen ${origin.lat.toFixed(5)}, ${origin.lng.toFixed(5)}`,
        destination_address: destinationAddress || `Destino ${destination.lat.toFixed(5)}, ${destination.lng.toFixed(5)}`,
        payment_method: paymentMethod,
        passenger_count: Number(passengers),
        trip_notes: tripNotes || null,
        scheduled_for: scheduleEnabled ? new Date(scheduledFor).toISOString() : null,
      };
      const ride = await api("/rides", { method: "POST", body: JSON.stringify(body) });
      if (ride.status === "SCHEDULED") {
        setMessage(`Viaje #${ride.id} programado correctamente.`);
        setView("scheduled");
      } else {
        setCurrentRide(ride);
        setMessage(ride.driver ? "Chofer asignado automáticamente." : "Solicitud creada; esperando un chofer disponible.");
      }
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function cancelRide(rideId = currentRide?.id) {
    if (!rideId) return;
    try {
      await api(`/rides/${rideId}/cancel`, { method: "POST" });
      if (currentRide?.id === rideId) setCurrentRide(null);
      setMessage("Viaje cancelado.");
      await refresh();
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
        <span className="eyebrow">Cliente · PWA</span>
        <h2>Hola, {user.name}</h2>
        <div className="segmented compact-tabs multi-tabs">
          <button className={view === "ride" ? "active" : ""} onClick={() => setView("ride")}>Viaje</button>
          <button className={view === "scheduled" ? "active" : ""} onClick={() => setView("scheduled")}>Programados</button>
          <button className={view === "safety" ? "active" : ""} onClick={() => setView("safety")}>Seguridad</button>
          <button className={view === "history" ? "active" : ""} onClick={() => setView("history")}>Historial</button>
        </div>

        {view === "history" && <RideHistory rides={history} role="CLIENT" onChange={refresh} />}
        {view === "scheduled" && <ScheduledList rides={scheduled} onCancel={cancelRide} />}
        {view === "safety" && <SafetyPanel ride={currentRide} />}
        {view === "ride" && (currentRide ? (
          <RideStatus ride={currentRide} user={user} currentLocation={origin} onCancel={() => cancelRide()} />
        ) : (
          <>
            <AddressSearch label="Origen" value={originAddress} placeholder="Calle, colonia o lugar" onSelect={(p) => selectAddress("origin", p)} />
            <AddressSearch label="Destino" value={destinationAddress} placeholder="Ej. Atlixco, CAPU, Angelópolis…" onSelect={(p) => selectAddress("destination", p)} />
            <div className="segmented">
              <button className={pickMode === "origin" ? "active" : ""} onClick={() => setPickMode("origin")}>Marcar origen</button>
              <button className={pickMode === "destination" ? "active" : ""} onClick={() => setPickMode("destination")}>Marcar destino</button>
            </div>
            <button className="secondary" onClick={useMyLocation}>Usar mi ubicación GPS</button>
            <MapsActions current={origin} />

            <div className="trip-options">
              <label>Pasajeros<select value={passengers} onChange={(e) => setPassengers(e.target.value)}>{[1,2,3,4,5,6].map((n) => <option key={n} value={n}>{n}</option>)}</select></label>
              <label>Pago<select value={paymentMethod} onChange={(e) => setPaymentMethod(e.target.value)}>
                <option value="CASH">Efectivo</option>
                <option value="TRANSFER">Transferencia</option>
                <option value="CARD" disabled={!paymentConfig?.card_enabled}>Tarjeta {paymentConfig?.card_enabled ? "" : "(no configurada)"}</option>
              </select></label>
            </div>
            <label className="inline-check schedule-toggle"><input type="checkbox" checked={scheduleEnabled} onChange={(e) => setScheduleEnabled(e.target.checked)} />Programar para otro momento</label>
            {scheduleEnabled && <label>Fecha y hora<input type="datetime-local" value={scheduledFor} onChange={(e) => setScheduledFor(e.target.value)} /></label>}
            <label>Notas para el chofer<textarea rows="2" maxLength={500} placeholder="Punto de referencia, equipaje, indicaciones…" value={tripNotes} onChange={(e) => setTripNotes(e.target.value)} /></label>

            {estimate && (
              <div className="fare-card">
                <span>{estimate.fare_type === "INTERMUNICIPAL" ? "Tarifa intermunicipal" : "Tarifa local"}</span>
                <strong>${estimate.estimated_fare.toFixed(2)} MXN</strong>
                <small>{estimate.distance_km} km · aprox. {estimate.estimated_minutes} min</small>
                <small>{estimate.origin_zone} → {estimate.destination_zone}</small>
                {estimate.surge_multiplier > 1 && <small>Demanda actual: ×{estimate.surge_multiplier.toFixed(2)}</small>}
                <small>Ruta: {estimate.routing_source === "osrm" ? "vial" : "aproximación de respaldo"}</small>
              </div>
            )}
            <button className="primary" disabled={!origin || !destination || !estimate || (scheduleEnabled && !scheduledFor)} onClick={requestRide}>
              {scheduleEnabled ? "Programar viaje" : "Solicitar viaje"}
            </button>
            <div className="muted">Choferes libres visibles a 40 km: {drivers.length}</div>
          </>
        ))}

        {message && <div className="success">{message}</div>}
        {error && <div className="error">{error}</div>}
      </section>
    </div>
  );
}

function ScheduledList({ rides, onCancel }) {
  if (!rides.length) return <p className="muted">No tienes viajes programados pendientes.</p>;
  return <div className="history-list">{rides.map((ride) => <article className="history-row scheduled-row" key={ride.id}>
    <div><strong>#{ride.id} · Programado</strong><span>{ride.origin_zone} → {ride.destination_zone}</span><small>{ride.scheduled_for ? new Date(ride.scheduled_for).toLocaleString("es-MX") : "Sin fecha"}</small></div>
    <div className="history-money"><strong>${ride.estimated_fare.toFixed(2)}</strong><span>{ride.payment_method}</span><button className="ghost compact" onClick={() => onCancel(ride.id)}>Cancelar</button></div>
  </article>)}</div>;
}

function RideStatus({ ride, user, currentLocation, onCancel }) {
  const labels = { REQUESTED: "Buscando chofer", ACCEPTED: "Chofer en camino", DRIVER_ARRIVED: "Tu chofer llegó", IN_PROGRESS: "Viaje en curso" };
  const driverPoint = ride.driver?.lat != null && ride.driver?.lng != null ? { lat: ride.driver.lat, lng: ride.driver.lng } : null;
  return (
    <div className="ride-card">
      <div className="status-pill">{labels[ride.status] || ride.status}</div>
      <h3>Viaje #{ride.id}</h3>
      <p>{ride.distance_km} km · {ride.estimated_minutes} min · ${ride.estimated_fare.toFixed(2)} MXN</p>
      <p className="muted">{ride.origin_zone} → {ride.destination_zone} · {ride.fare_type}</p>
      <p className="muted">Pago: {ride.payment_method} · {ride.passenger_count} pasajero(s)</p>
      {ride.trip_notes && <p className="trip-note">Nota: {ride.trip_notes}</p>}
      {ride.driver ? (
        <>
          <div className="driver-info">
            <strong>{ride.driver.name} {ride.driver.is_verified ? "✓" : ""}</strong>
            <span>{ride.driver.vehicle}</span>
            <span>Placa: {ride.driver.plate}</span>
            <span>Calificación: {ride.driver.rating?.toFixed?.(1) || "—"}</span>
            <a href={`tel:${ride.driver.phone}`}>Llamar al chofer</a>
            <span>Asignación: {ride.assigned_by === "AUTO" ? "automática" : "manual"}</span>
            {ride.arrived_at && <span>Llegó: {new Date(ride.arrived_at).toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit" })}</span>}
          </div>
          <MapsActions current={currentLocation} target={driverPoint} targetLabel="Ver chofer" />
        </>
      ) : <p className="muted">La solicitud está visible para choferes conectados.</p>}
      {ride.driver && ["ACCEPTED", "DRIVER_ARRIVED", "IN_PROGRESS"].includes(ride.status) && <ChatBox rideId={ride.id} currentUserId={user.id} />}
      {["REQUESTED", "ACCEPTED", "DRIVER_ARRIVED"].includes(ride.status) && <button className="danger" onClick={onCancel}>Cancelar viaje</button>}
    </div>
  );
}
