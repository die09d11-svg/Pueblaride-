import { useEffect, useState } from "react";
import { api } from "../api";
import MapPicker from "./MapPicker";

export default function ShareRide({ token }) {
  const [ride, setRide] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      try { const data = await api(`/public/rides/share/${encodeURIComponent(token)}`); if (active) setRide(data); }
      catch (e) { if (active) setError(e.message); }
    }
    load();
    const timer = setInterval(load, 5000);
    return () => { active = false; clearInterval(timer); };
  }, [token]);

  if (error) return <div className="public-share"><div className="error">{error}</div></div>;
  if (!ride) return <div className="loading">Cargando seguimiento…</div>;

  const origin = { lat: ride.origin_lat, lng: ride.origin_lng };
  const destination = { lat: ride.destination_lat, lng: ride.destination_lng };
  const driverLocation = ride.driver_lat != null ? { lat: ride.driver_lat, lng: ride.driver_lng } : null;
  return (
    <main className="public-share">
      <header><strong>Puebla Ride</strong><span>Seguimiento compartido</span></header>
      <section className="share-card">
        <div className="status-pill">{ride.status}</div>
        <h2>Viaje #{ride.ride_id}</h2>
        <p><strong>Origen:</strong> {ride.origin_address}</p>
        <p><strong>Destino:</strong> {ride.destination_address}</p>
        {ride.driver_name && <p><strong>Chofer:</strong> {ride.driver_name} · {ride.vehicle} · {ride.plate}</p>}
        <div className="share-map"><MapPicker origin={origin} destination={destination} currentLocation={driverLocation} otherLocation={driverLocation} nearbyDrivers={[]} routePoints={[]} pickMode={null} onPick={() => {}} /></div>
        <small className="muted">Por privacidad este enlace muestra sólo información necesaria para el seguimiento y no muestra teléfonos.</small>
      </section>
    </main>
  );
}
