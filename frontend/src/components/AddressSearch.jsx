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

  useEffect(() => {
    if (!open || query.trim().length < 3) {
      setResults([]);
      return undefined;
    }
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        setResults(await api(`/geocode/search?q=${encodeURIComponent(query.trim())}`));
      } catch (_) {
        setResults([]);
      } finally {
        setLoading(false);
      }
    }, 450);
    return () => clearTimeout(timer);
  }, [query, open]);

  function choose(item) {
    setQuery(item.label);
    setOpen(false);
    setResults([]);
    onSelect({ lat: item.lat, lng: item.lng, address: item.label });
  }

  return (
    <label className="address-search">
      <span>{label}</span>
      <input
        value={query}
        placeholder={placeholder}
        onFocus={() => setOpen(true)}
        onChange={(e) => { setQuery(e.target.value); setOpen(true); }}
      />
      {open && query.trim().length >= 3 && (
        <div className="address-results">
          {loading && <div className="address-result muted">Buscando…</div>}
          {!loading && results.map((item, index) => (
            <button type="button" className="address-result" key={`${item.lat}-${item.lng}-${index}`} onClick={() => choose(item)}>
              <strong>{item.label.split(",")[0]}</strong>
              <small>{item.label}</small>
            </button>
          ))}
          {!loading && results.length === 0 && <div className="address-result muted">Sin resultados. También puedes tocar el mapa.</div>}
        </div>
      )}
    </label>
  );
}
