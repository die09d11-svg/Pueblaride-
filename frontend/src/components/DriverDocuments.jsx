import { useEffect, useState } from "react";
import { api, getToken } from "../api";

const TYPES = [
  ["INE", "Identificación"],
  ["LICENSE", "Licencia de conducir"],
  ["VEHICLE_CARD", "Tarjeta de circulación"],
  ["INSURANCE", "Seguro"],
  ["PHOTO", "Fotografía"],
];

export default function DriverDocuments() {
  const [documents, setDocuments] = useState([]);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  async function refresh() {
    try { setDocuments(await api("/driver/documents")); }
    catch (e) { setError(e.message); }
  }
  useEffect(() => { refresh(); }, []);

  async function upload(type, file) {
    if (!file) return;
    setBusy(type);
    setError("");
    try {
      const form = new FormData();
      form.append("file", file);
      const response = await fetch(`/api/driver/documents/${type}`, {
        method: "POST",
        headers: { Authorization: `Bearer ${getToken()}` },
        body: form,
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "No fue posible subir el documento");
      await refresh();
    } catch (e) { setError(e.message); }
    finally { setBusy(""); }
  }

  return (
    <div className="document-grid">
      {TYPES.map(([type, label]) => {
        const doc = documents.find((d) => d.document_type === type);
        return <article className="document-card" key={type}>
          <strong>{label}</strong>
          <span className={`doc-status ${doc?.status?.toLowerCase() || "missing"}`}>{doc ? doc.status : "FALTANTE"}</span>
          {doc && <small>{doc.original_name}</small>}
          {doc?.review_note && <small>Revisión: {doc.review_note}</small>}
          <label className="upload-button">{busy === type ? "Subiendo…" : doc ? "Reemplazar" : "Subir"}<input type="file" accept=".pdf,.jpg,.jpeg,.png,.webp" disabled={busy === type} onChange={(e) => upload(type, e.target.files?.[0])} /></label>
        </article>;
      })}
      {error && <div className="error">{error}</div>}
    </div>
  );
}
