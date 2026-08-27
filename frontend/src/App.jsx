import { useEffect, useState } from "react";
import { api, getToken, setToken } from "./api";
import AuthScreen from "./components/AuthScreen";
import ClientDashboard from "./components/ClientDashboard";
import DriverDashboard from "./components/DriverDashboard";
import AdminDashboard from "./components/AdminDashboard";
import ShareRide from "./components/ShareRide";
import NotificationCenter from "./components/NotificationCenter";
import "./styles.css";

export default function App() {
  const shareToken = new URLSearchParams(window.location.search).get("share");
  return shareToken ? <ShareRide token={shareToken} /> : <AuthenticatedApp />;
}

function AuthenticatedApp() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(Boolean(getToken()));

  useEffect(() => {
    if (!getToken()) return;
    api("/auth/me")
      .then(setUser)
      .catch(() => setToken(null))
      .finally(() => setLoading(false));
  }, []);

  function logout() {
    setToken(null);
    setUser(null);
  }

  if (loading) return <div className="loading">Cargando Puebla Ride…</div>;
  if (!user) return <AuthScreen onAuthenticated={setUser} />;

  const roleLabel = user.role === "CLIENT" ? "Cliente" : user.role === "DRIVER" ? "Chofer" : "Administración";

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-line">
          <div className="brand-badge">PR</div>
          <div className="brand-stack">
            <strong>Puebla Ride</strong>
            <span>{roleLabel} · movilidad en tiempo real</span>
          </div>
        </div>
        <div className="topbar-actions">
          <div className="topbar-chip">En servicio</div>
          <NotificationCenter />
          <button className="ghost" onClick={logout}>Cerrar sesión</button>
        </div>
      </header>
      {user.role === "CLIENT" && <ClientDashboard user={user} />}
      {user.role === "DRIVER" && <DriverDashboard user={user} onUserChange={setUser} />}
      {user.role === "ADMIN" && <AdminDashboard user={user} />}
    </div>
  );
}
