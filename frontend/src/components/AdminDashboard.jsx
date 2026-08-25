import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import useRealtime from "../useRealtime";

export default function AdminDashboard({ user }) {
  const [summary, setSummary] = useState(null);
  const [users, setUsers] = useState([]);
  const [rides, setRides] = useState([]);
  const [areas, setAreas] = useState([]);
  const [tab, setTab] = useState("summary");
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [s, u, r, a] = await Promise.all([
        api("/admin/summary"),
        api("/admin/users"),
        api("/admin/rides"),
        api("/service-areas"),
      ]);
      setSummary(s);
      setUsers(u);
      setRides(r);
      setAreas(a);
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useRealtime(() => refresh());
  useEffect(() => { refresh(); }, [refresh]);

  async function verify(driverId, isVerified) {
    try {
      await api(`/admin/drivers/${driverId}/verify`, {
        method: "PUT",
        body: JSON.stringify({ is_verified: isVerified }),
      });
      refresh();
    } catch (e) { setError(e.message); }
  }

  async function saveArea(area) {
    try {
      const payload = {
        radius_km: Number(area.radius_km),
        base_fare: Number(area.base_fare),
        per_km: Number(area.per_km),
        minimum_fare: Number(area.minimum_fare),
        intercity_surcharge: Number(area.intercity_surcharge),
        active: Boolean(area.active),
      };
      await api(`/admin/service-areas/${area.id}`, { method: "PUT", body: JSON.stringify(payload) });
      refresh();
    } catch (e) { setError(e.message); }
  }

  function changeArea(id, field, value) {
    setAreas((current) => current.map((area) => area.id === id ? { ...area, [field]: value } : area));
  }

  const drivers = users.filter((item) => item.role === "DRIVER");

  return (
    <main className="admin-shell">
      <section className="admin-heading">
        <div><span className="eyebrow">Centro de control</span><h2>{user.name}</h2></div>
        <div className="segmented admin-tabs">
          <button className={tab === "summary" ? "active" : ""} onClick={() => setTab("summary")}>Resumen</button>
          <button className={tab === "drivers" ? "active" : ""} onClick={() => setTab("drivers")}>Choferes</button>
          <button className={tab === "rides" ? "active" : ""} onClick={() => setTab("rides")}>Viajes</button>
          <button className={tab === "pricing" ? "active" : ""} onClick={() => setTab("pricing")}>Tarifas</button>
        </div>
      </section>

      {tab === "summary" && summary && (
        <section className="metric-grid">
          <Metric label="Usuarios" value={summary.users} />
          <Metric label="Clientes" value={summary.clients} />
          <Metric label="Choferes" value={summary.drivers} />
          <Metric label="Choferes en línea" value={summary.drivers_online} />
          <Metric label="Verificados" value={summary.verified_drivers} />
          <Metric label="Viajes activos" value={summary.rides_active} />
          <Metric label="Viajes completados" value={summary.rides_completed} />
          <Metric label="Reservas brutas" value={`$${summary.gross_bookings_mxn.toFixed(2)}`} />
        </section>
      )}

      {tab === "drivers" && (
        <section className="admin-table-wrap">
          <table className="admin-table"><thead><tr><th>Chofer</th><th>Placa</th><th>Estado</th><th>Verificación</th></tr></thead>
          <tbody>{drivers.map((driver) => <tr key={driver.id}>
            <td><strong>{driver.name}</strong><small>{driver.email}</small></td>
            <td>{driver.plate || "—"}</td>
            <td>{driver.is_online ? "En línea" : "Desconectado"}</td>
            <td><button className={driver.driver_verified ? "secondary" : "primary"} onClick={() => verify(driver.id, !driver.driver_verified)}>{driver.driver_verified ? "Revocar" : "Verificar"}</button></td>
          </tr>)}</tbody></table>
        </section>
      )}

      {tab === "rides" && (
        <section className="admin-table-wrap">
          <table className="admin-table"><thead><tr><th>ID</th><th>Ruta</th><th>Estado</th><th>Chofer</th><th>Tarifa</th></tr></thead>
          <tbody>{rides.map((ride) => <tr key={ride.id}>
            <td>#{ride.id}</td><td><strong>{ride.origin_zone}</strong><small>→ {ride.destination_zone}</small></td><td>{ride.status}</td><td>{ride.driver?.name || "Sin asignar"}</td><td>${(ride.final_fare ?? ride.estimated_fare).toFixed(2)}</td>
          </tr>)}</tbody></table>
        </section>
      )}

      {tab === "pricing" && (
        <section className="pricing-grid">
          {areas.map((area) => <article className="pricing-card" key={area.id}>
            <div className="pricing-title"><strong>{area.name}</strong><label className="inline-check"><input type="checkbox" checked={area.active} onChange={(e) => changeArea(area.id, "active", e.target.checked)} />Activa</label></div>
            <label>Radio operativo (km)<input type="number" value={area.radius_km} onChange={(e) => changeArea(area.id, "radius_km", e.target.value)} /></label>
            <label>Banderazo<input type="number" step="0.5" value={area.base_fare} onChange={(e) => changeArea(area.id, "base_fare", e.target.value)} /></label>
            <label>Precio por km<input type="number" step="0.1" value={area.per_km} onChange={(e) => changeArea(area.id, "per_km", e.target.value)} /></label>
            <label>Tarifa mínima<input type="number" step="0.5" value={area.minimum_fare} onChange={(e) => changeArea(area.id, "minimum_fare", e.target.value)} /></label>
            <label>Recargo intermunicipal<input type="number" step="0.5" value={area.intercity_surcharge} onChange={(e) => changeArea(area.id, "intercity_surcharge", e.target.value)} /></label>
            <button className="primary" onClick={() => saveArea(area)}>Guardar zona</button>
          </article>)}
        </section>
      )}
      {error && <div className="error">{error}</div>}
    </main>
  );
}

function Metric({ label, value }) {
  return <article className="metric-card"><span>{label}</span><strong>{value}</strong></article>;
}
