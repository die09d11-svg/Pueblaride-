const API_BASE = "/api";

export function getToken() {
  return localStorage.getItem("puebla_ride_token");
}

export function setToken(token) {
  if (token) localStorage.setItem("puebla_ride_token", token);
  else localStorage.removeItem("puebla_ride_token");
}

export async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || data.message || "Error de comunicación con el servidor");
  }
  return data;
}

export function websocketUrl() {
  const token = getToken();
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws?token=${encodeURIComponent(token || "")}`;
}
