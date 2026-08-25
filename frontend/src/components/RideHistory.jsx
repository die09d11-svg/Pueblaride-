import { useState } from "react";
import { api } from "../api";

export default function RideHistory({ rides = [], role, onChange = () => {} }) {
  if (!rides.length) return <p className="muted">Todavía no hay viajes en el historial.</p>;
  return (
    <div className="history-list">
      {rides.slice(0, 20).map((ride) => <HistoryRow key={ride.id} ride={ride} role={role} onChange={onChange} />)}
    </div>
  );
}

function HistoryRow({ ride, role, onChange }) {
  const [score, setScore] = useState(5);
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function rate() {
    try {
      await api(`/rides/${ride.id}/rating`, { method: "POST", body: JSON.stringify({ score: Number(score), comment: comment || null }) });
      setMessage("Calificación enviada.");
    } catch (e) { setError(e.message); }
  }

  async function confirmPayment() {
    try {
      await api(`/rides/${ride.id}/payment/confirm`, { method: "POST" });
      setMessage("Pago confirmado.");
      onChange();
    } catch (e) { setError(e.message); }
  }

  return (
    <article className="history-row history-expanded">
      <div>
        <strong>#{ride.id} · {ride.status}</strong>
        <span>{ride.origin_zone} → {ride.destination_zone}</span>
        <small>{new Date(ride.scheduled_for || ride.created_at).toLocaleString("es-MX")}</small>
        <small>Pago: {ride.payment_method} · {ride.payment_status}</small>
      </div>
      <div className="history-money">
        <strong>${(ride.final_fare ?? ride.estimated_fare).toFixed(2)}</strong>
        <span>{ride.distance_km} km</span>
        <small>{role === "DRIVER" ? ride.client?.name : ride.driver?.name || "Sin chofer"}</small>
        {role === "DRIVER" && ride.status === "COMPLETED" && ride.payment_status !== "PAID" && <button className="secondary compact" onClick={confirmPayment}>Confirmar cobro</button>}
      </div>
      {ride.status === "COMPLETED" && (
        <div className="rating-box">
          <label>Calificación<select value={score} onChange={(e) => setScore(e.target.value)}>{[5,4,3,2,1].map((n) => <option key={n} value={n}>{n} / 5</option>)}</select></label>
          <input maxLength={500} placeholder="Comentario opcional" value={comment} onChange={(e) => setComment(e.target.value)} />
          <button className="ghost compact" onClick={rate}>Calificar</button>
        </div>
      )}
      {ride.platform_fee != null && role === "DRIVER" && <small className="commission-line">Comisión plataforma: ${ride.platform_fee.toFixed(2)} · Neto chofer: ${ride.driver_payout?.toFixed(2)}</small>}
      {message && <div className="success compact-feedback">{message}</div>}
      {error && <div className="error compact-feedback">{error}</div>}
    </article>
  );
}
