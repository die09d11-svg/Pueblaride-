import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import useRealtime from "../useRealtime";

export default function ChatBox({ rideId, currentUserId }) {
  const [messages, setMessages] = useState([]);
  const [body, setBody] = useState("");
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    if (!rideId) return;
    try { setMessages(await api(`/rides/${rideId}/messages`)); }
    catch (e) { setError(e.message); }
  }, [rideId]);

  useRealtime((event) => { if (event.type === "chat" && event.ride_id === rideId) refresh(); });
  useEffect(() => { refresh(); }, [refresh]);

  async function send(e) {
    e.preventDefault();
    const text = body.trim();
    if (!text) return;
    try {
      await api(`/rides/${rideId}/messages`, { method: "POST", body: JSON.stringify({ body: text }) });
      setBody("");
      refresh();
    } catch (err) { setError(err.message); }
  }

  return (
    <div className="chat-box">
      <div className="chat-messages">
        {messages.length === 0 && <span className="muted">Sin mensajes todavía.</span>}
        {messages.map((m) => (
          <div className={m.sender_id === currentUserId ? "chat-message mine" : "chat-message"} key={m.id}>
            <strong>{m.sender_name}</strong><span>{m.body}</span>
          </div>
        ))}
      </div>
      <form className="chat-form" onSubmit={send}>
        <input value={body} onChange={(e) => setBody(e.target.value)} maxLength={1000} placeholder="Mensaje al viaje" />
        <button className="secondary" type="submit">Enviar</button>
      </form>
      {error && <div className="error">{error}</div>}
    </div>
  );
}
