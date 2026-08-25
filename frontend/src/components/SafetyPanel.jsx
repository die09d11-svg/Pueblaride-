import { useEffect, useState } from "react";
import { api } from "../api";

export default function SafetyPanel({ ride }) {
  const [contacts, setContacts] = useState([]);
  const [form, setForm] = useState({ name: "", phone: "", relationship_name: "" });
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function refresh() {
    try { setContacts(await api("/emergency-contacts")); }
    catch (e) { setError(e.message); }
  }
  useEffect(() => { refresh(); }, []);

  async function addContact(e) {
    e.preventDefault();
    try {
      await api("/emergency-contacts", { method: "POST", body: JSON.stringify(form) });
      setForm({ name: "", phone: "", relationship_name: "" });
      refresh();
    } catch (e) { setError(e.message); }
  }

  async function remove(id) {
    try { await api(`/emergency-contacts/${id}`, { method: "DELETE" }); refresh(); }
    catch (e) { setError(e.message); }
  }

  async function sos() {
    if (!ride) return;
    if (!window.confirm("¿Registrar una alerta SOS interna para este viaje?")) return;
    try {
      await api(`/rides/${ride.id}/sos`, { method: "POST" });
      setMessage("Alerta registrada y enviada dentro de Puebla Ride.");
    } catch (e) { setError(e.message); }
  }

  async function share() {
    if (!ride?.share_token) return;
    const url = `${window.location.origin}/?share=${encodeURIComponent(ride.share_token)}`;
    try {
      if (navigator.share) await navigator.share({ title: "Seguimiento Puebla Ride", text: "Sigue mi viaje", url });
      else {
        await navigator.clipboard.writeText(url);
        setMessage("Enlace de seguimiento copiado.");
      }
    } catch (_) {}
  }

  return (
    <div className="safety-panel">
      <div className="warning-note"><strong>Seguridad</strong><span>El SOS registra y comparte la alerta dentro de la plataforma. No sustituye una llamada a servicios de emergencia.</span></div>
      {ride && (
        <div className="safety-actions">
          <button className="danger" onClick={sos}>SOS interno</button>
          <button className="secondary" onClick={share}>Compartir viaje</button>
        </div>
      )}
      <h3>Contactos de confianza</h3>
      <form className="stack-form" onSubmit={addContact}>
        <input required minLength={2} placeholder="Nombre" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <input required minLength={8} placeholder="Teléfono" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
        <input placeholder="Relación (opcional)" value={form.relationship_name} onChange={(e) => setForm({ ...form, relationship_name: e.target.value })} />
        <button className="secondary" type="submit">Agregar contacto</button>
      </form>
      <div className="contact-list">
        {contacts.map((c) => <div className="contact-row" key={c.id}><span><strong>{c.name}</strong><small>{c.phone} {c.relationship_name ? `· ${c.relationship_name}` : ""}</small></span><button className="ghost compact" onClick={() => remove(c.id)}>Eliminar</button></div>)}
      </div>
      {message && <div className="success">{message}</div>}
      {error && <div className="error">{error}</div>}
    </div>
  );
}
