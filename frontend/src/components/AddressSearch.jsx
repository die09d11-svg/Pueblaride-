import { useEffect, useState } from "react";
import { api } from "../api";

export default function AddressSearch({ label, value, onSelect, placeholder }) {
  const [query, setQuery] = useState(value || "");
  const [results, setResults] = useState([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (value && value !== query) setQuery(value);
  }, [value]);

  async function search() {
    const q = query.trim();
    if (q.length < 3) {
      setResults([]);
      setOpen(false);
      return;
    }
    setLoading(true);
    setOpen(true);
    try {
      setResults(await api(`/geocode/search?q=${encodeURIComponent(q)}`));
    } catch (_) {
      setResults([]);
    } finally {
      setLoading(false);
    }
  }

  function choose(item) {
    setQuery(item.label);
    setOpen(false);
    setResults([]);
    onSelect({ lat: item.lat, lng: item.lng, address: item.label });
  }

  return (
    <div className="address-search">
      <span>{label}</span>
      <div className="address-search-row">
        <input
          value={query}
          placeholder={placeholder}
          onChange={(e) => {
            setQuery(e.target.value);
            setResults([]);
            setOpen(false);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              search();
            }
          }}
        />
        <button type="button" className="secondary compact" onClick={search} disabled={loading || query.trim().length < 3}>
          {loading ? "Buscando…" : "Buscar"}
        </button>
      </div>
      {open && (
        <div className="address-results">
          {!loading && results.map((item, index) => (
            <button type="button" className="address-result" key={`${item.lat}-${item.lng}-${index}`} onClick={() => choose(item)}>
              <strong>{item.label.split(",")[0]}</strong>
              <small>{item.label}</small>
            </button>
          ))}
          {!loading && results.length === 0 && <div className="address-result muted">Sin resultados. También puedes tocar el mapa.</div>}
        </div>
      )}
    </div>
  );
}
