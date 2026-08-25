export default function RideHistory({ rides = [], role }) {
  if (!rides.length) return <p className="muted">Todavía no hay viajes en el historial.</p>;
  return (
    <div className="history-list">
      {rides.slice(0, 12).map((ride) => (
        <article className="history-row" key={ride.id}>
          <div>
            <strong>#{ride.id} · {ride.status}</strong>
            <span>{ride.origin_zone} → {ride.destination_zone}</span>
            <small>{new Date(ride.created_at).toLocaleString("es-MX")}</small>
          </div>
          <div className="history-money">
            <strong>${(ride.final_fare ?? ride.estimated_fare).toFixed(2)}</strong>
            <span>{ride.distance_km} km</span>
            <small>{role === "DRIVER" ? ride.client?.name : ride.driver?.name || "Sin chofer"}</small>
          </div>
        </article>
      ))}
    </div>
  );
}
