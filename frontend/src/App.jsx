import { useEffect, useState } from "react";
import { api, getToken, setToken } from "./api";
import AuthScreen from "./components/AuthScreen";
import ClientDashboard from "./components/ClientDashboard";
import DriverDashboard from "./components/DriverDashboard";
import "./styles.css";

export default function App() {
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

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <strong>Puebla Ride</strong>
          <span>{user.role === "CLIENT" ? "Cliente" : "Chofer"}</span>
        </div>
        <button className="ghost" onClick={logout}>Cerrar sesión</button>
      </header>
      {user.role === "CLIENT"
        ? <ClientDashboard user={user} />
        : <DriverDashboard user={user} onUserChange={setUser} />}
    </div>
  );
}
