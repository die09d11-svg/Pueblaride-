import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api";
import useRealtime from "../useRealtime";
import ChatBox from "./ChatBox";
import DriverDocuments from "./DriverDocuments";
import MapPicker from "./MapPicker";
import RideHistory from "./RideHistory";
import MapsActions from "./MapsActions";

const DRIVER_MAX_ONLINE_ACCURACY_M = 200;
const GPS_MAX_USABLE_ACCURACY_M = 200;
const GPS_MAX_AGE_MS = 30000;

function usablePosition(pos) {
  const accuracy = Number(pos?.coords?.accuracy ?? Infinity);
  const age = Date.now() - Number(pos?.timestamp || 0);
  if (!Number.isFinite(pos?.coords?.latitude) || !Number.isFinite(pos?.coords?.longitude)) return null;
  if (!Number.isFinite(accuracy) || accuracy > GPS_MAX_USABLE_ACCURACY_M || age > GPS_MAX_AGE_MS) return null;
  return { lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy_m: accuracy };
}

export default function DriverDashboard({ user, onUserChange }) {
  const [location, setLocation] = useState(null);
  const [locationAccuracy, setLocationAccuracy] = useState(null);
  const [gpsMessage, setGpsMessage] = useState("Buscando GPS…");
  const [currentRide, setCurrentRide] = useState(null);
  const [liveClientLocation, setLiveClientLocation] = useState(null);
  const [available, setAvailable] = useState([]);
  const [history, setHistory] = useState([]);
  const [view, setView] = useState("ride");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [current, rides, me] = await Promise.all([api("/rides/current"), api("/rides/history"), api("/auth/me")]);
      setCurrentRide(current);
      setHistory(rides);
      if (current?.client?.lat != null && current?.client?.lng != null) {
        setLiveClientLocation({ lat: current.client.lat, lng: current.client.lng });
      } else if (!current) {
        setLiveClientLocation(null);
      }
      onUserChange(me);
      if (!current && me.is_online) setAvailable(await api("/rides/available"));
      else setAvailable([]);
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useRealtime((event) => {
    if (event.type === "ride_taken") {
      setAvailable((items) => items.filter((ride) => ride.id !== event.ride_id));
      if (event.assigned_driver_id === user.id) refresh();
      return;
    }
    if (event.type === "location" && currentRide && event.ride_id === currentRide.id && event.user_id === currentRide.client?.id) {
      setLiveClientLocation({ lat: event.lat, lng: event.lng });
      return;
    }
    if (["ride_update", "sos", "chat", "notification"].includes(event.type)) refresh();
  });

  async function sendLocation(point) {
    setLocation({ lat: point.lat, lng: point.lng });
    setLocationAccuracy(point.accuracy_m ?? null);
    setGpsMessage(point.accuracy_m != null ? `GPS activo · precisión ±${Math.round(point.accuracy_m)} m` : "GPS activo");
    try { await api("/location", { method: "PUT", body: JSON.stringify(point) }); }
    catch (_) {}
  }

  useEffect(() => {
    if (!navigator.geolocation) {
      setGpsMessage("Este dispositivo no ofrece geolocalización. No puedes ponerte en línea sin una ubicación real.");
      return undefined;
    }
    const watch = navigator.geolocation.watchPosition(
      (pos) => {
        const point = usablePosition(pos);
        if (!point) {
          setGpsMessage("La ubicación recibida es demasiado imprecisa o antigua. Esperando una lectura GPS mejor…");
          return;
        }
        sendLocation(point);
      },
      () => setGpsMessage("No pudimos obtener tu GPS. Revisa los permisos y activa ubicación precisa."),
      { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 }
    );
    return () => navigator.geolocation.clearWatch(watch);
  }, []);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 12000);
    return () => clearInterval(timer);
  }, [refresh]);

  async function toggleOnline() {
    if (!user.is_online && (!location || locationAccuracy == null || locationAccuracy > DRIVER_MAX_ONLINE_ACCURACY_M)) {
      setError(`Necesitamos una ubicación reciente con precisión de ±${DRIVER_MAX_ONLINE_ACCURACY_M} m o mejor antes de ponerte en línea.`);
      return;
    }
    try {
      await api("/driver/online", { method: "PUT", body: JSON.stringify({ is_online: !user.is_online }) });
      onUserChange({ ...user, is_online: !user.is_online });
      setTimeout(refresh, 200);
    } catch (e) { setError(e.message); }
  }

  async function action(rideId, name) {
    try {
      const ride = await api(`/rides/${rideId}/${name}`, { method: "POST" });
      setCurrentRide(name === "complete" || name === "cancel" ? null : ride);
      if (name === "complete") setMessage("Viaje finalizado. Confirma el cobro desde Historial.");
      await refresh();
    } catch (e) { setError(e.message); }
  }

  const mapOrigin = currentRide ? { lat: currentRide.origin_lat, lng: currentRide.origin_lng } : null;
  const mapDestination = currentRide ? { lat: currentRide.destination_lat, lng: currentRide.destination_lng } : null;
  const persistedClientLocation = useMemo(() => {
    const c = currentRide?.client;
    return c?.lat != null && c?.lng != null ? { lat: c.lat, lng: c.lng } : null;
  }, [currentRide]);
  const clientLocation = liveClientLocation || persistedClientLocation;

  return (
    <div className="dashboard-grid">
      <section className="panel map-panel">
        <MapPicker origin={mapOrigin} destination={mapDestination} currentLocation={location} currentAccuracyM={locationAccuracy} currentLabel="Tu ubicación (chofer)" otherLocation={clientLocation} otherLabel="Cliente en tiempo real" routePoints={currentRide?.route_points || []} pickMode={null} onPick={() => {}} />
      </section>

      <section className="panel sidebar">
        <div className="dashboard-hero driver-hero">
          <div>
            <span className="eyebrow">Chofer · PWA</span>
            <h2>Hola, {user.name}</h2>
            <p>Controla tu operación, documentos y viajes desde un panel más claro y visual.</p>
          </div>
          <div className="hero-mini-stats">
            <article className="hero-stat"><strong>{user.is_online ? "En línea" : "Fuera"}</strong><span>Estado actual</span></article>
            <article className="hero-stat"><strong>{available.length}</strong><span>Solicitudes libres</span></article>
            <article className="hero-stat"><strong>{currentRide ? `#${currentRide.id}` : "—"}</strong><span>Viaje activo</span></article>
          </div>
        </div>
        <div className="vehicle-box">
          <strong>{user.driver_profile?.vehicle_make} {user.driver_profile?.vehicle_model}</strong>
          <span>{user.driver_profile?.vehicle_color} · {user.driver_profile?.plate}</span>
          <span>{user.driver_profile?.is_verified ? "Chofer verificado ✓" : "Verificación pendiente: sube tus documentos"}</span>
          <span>Calificación: {user.driver_profile?.rating?.toFixed?.(1) || "5.0"}</span>
        </div>

        <button className={user.is_online ? "online-button online" : "online-button"} onClick={toggleOnline}>
          {user.is_online ? "En línea · dejar de recibir viajes" : "Desconectado · ponerme en línea"}
        </button>
        <div className={locationAccuracy != null && locationAccuracy <= DRIVER_MAX_ONLINE_ACCURACY_M ? "pickup-confirmed" : "warning-note"}>{gpsMessage}</div>

        <div className="segmented compact-tabs multi-tabs">
          <button className={view === "ride" ? "active" : ""} onClick={() => setView("ride")}>Operación</button>
          <button className={view === "documents" ? "active" : ""} onClick={() => setView("documents")}>Documentos</button>
          <button className={view === "history" ? "active" : ""} onClick={() => setView("history")}>Historial</button>
        </div>

        {view === "documents" && <div className="content-section"><DriverDocuments /></div>}
        {view === "history" && <div className="content-section"><RideHistory rides={history} role="DRIVER" onChange={refresh} /></div>}
        {view === "ride" && <div className="content-section">{currentRide ? (
          <ActiveDriverRide ride={currentRide} user={user} action={action} currentLocation={location} />
        ) : (
          <>
            <h3>Solicitudes sin asignar</h3>
            {!user.driver_profile?.is_verified && <p className="warning-note">Para operar debes tener identificación, licencia y tarjeta de circulación verificadas por administración.</p>}
            {!user.is_online && <p className="muted">Ponte en línea para recibir asignaciones automáticas.</p>}
            {user.is_online && available.length === 0 && <p className="muted">No hay viajes pendientes. El sistema te asignará automáticamente el más cercano.</p>}
            <div className="ride-list">
              {available.map((ride) => (
                <article key={ride.id} className="ride-request">
                  <div>
                    <strong>{ride.client.name}</strong>
                    <span>{ride.origin_zone} → {ride.destination_zone}</span>
                    <span>{ride.distance_km} km · ${ride.estimated_fare.toFixed(2)} MXN · {ride.payment_method}</span>
                  </div>
                  <button className="primary" onClick={() => action(ride.id, "accept")}>Aceptar</button>
                </article>
              ))}
            </div>
          </>
        )}</div>}

        {message && <div className="success">{message}</div>}
        {error && <div className="error">{error}</div>}
      </section>
    </div>
  );
}

function ActiveDriverRide({ ride, user, action, currentLocation }) {
  const navigationTarget = ride.status === "IN_PROGRESS"
    ? { lat: ride.destination_lat, lng: ride.destination_lng }
    : { lat: ride.origin_lat, lng: ride.origin_lng };
  const navigationLabel = ride.status === "IN_PROGRESS" ? "Ir al destino" : "Ir por el cliente";
  const statusLabels = { ACCEPTED: "En camino al cliente", DRIVER_ARRIVED: "Llegaste al cliente", IN_PROGRESS: "Viaje en curso" };
  return (
    <div className="ride-card">
      <div className="status-pill">{statusLabels[ride.status] || ride.status}</div>
      <h3>Viaje #{ride.id}</h3>
      <div className="driver-info">
        <strong>Cliente: {ride.client.name}</strong>
        <a href={`tel:${ride.client.phone}`}>Llamar al cliente</a>
        <span>{ride.origin_zone} → {ride.destination_zone}</span>
        <span>{ride.distance_km} km · {ride.estimated_minutes} min</span>
        <span>${ride.estimated_fare.toFixed(2)} MXN · {ride.fare_type}</span>
        <span>Pago: {ride.payment_method} · {ride.passenger_count} pasajero(s)</span>
        {ride.trip_notes && <span>Nota: {ride.trip_notes}</span>}
        <span>Asignación: {ride.assigned_by === "AUTO" ? "automática" : "manual"}</span>
      </div>
      <MapsActions current={currentLocation} target={navigationTarget} targetLabel={navigationLabel} />
      {["ACCEPTED", "DRIVER_ARRIVED", "IN_PROGRESS"].includes(ride.status) && <ChatBox rideId={ride.id} currentUserId={user.id} />}
      {ride.status === "ACCEPTED" && <button className="secondary" onClick={() => action(ride.id, "arrive")}>Llegué · avisar al cliente</button>}
      {ride.status === "ACCEPTED" && <p className="arrival-note">La app también marcará tu llegada automáticamente al entrar en la geocerca del punto de recogida.</p>}
      {ride.status === "DRIVER_ARRIVED" && <button className="primary" onClick={() => action(ride.id, "start")}>Cliente a bordo · iniciar viaje</button>}
      {ride.status === "IN_PROGRESS" && <button className="primary" onClick={() => action(ride.id, "complete")}>Finalizar viaje</button>}
      {["ACCEPTED", "DRIVER_ARRIVED"].includes(ride.status) && <button className="danger" onClick={() => action(ride.id, "cancel")}>Cancelar</button>}
    </div>
  );
}
