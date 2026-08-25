import { useState } from "react";
import { api, setToken } from "../api";

const empty = {
  name: "",
  email: "",
  phone: "",
  password: "",
  role: "CLIENT",
  vehicle_make: "",
  vehicle_model: "",
  vehicle_color: "",
  vehicle_year: 2022,
  plate: "",
  license_number: "",
};

export default function AuthScreen({ onAuthenticated }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState(empty);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function change(e) {
    const { name, value } = e.target;
    setForm((prev) => ({ ...prev, [name]: name === "vehicle_year" ? Number(value) : value }));
  }

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const payload = mode === "login"
        ? { email: form.email, password: form.password }
        : form;
      const data = await api(`/auth/${mode === "login" ? "login" : "register"}`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setToken(data.access_token);
      onAuthenticated(data.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <div>
          <span className="eyebrow">Movilidad para Puebla</span>
          <h1>Puebla Ride</h1>
          <p>Solicita viajes o conéctate como chofer desde una sola plataforma.</p>
        </div>

        <div className="tabs">
          <button className={mode === "login" ? "active" : ""} onClick={() => setMode("login")}>Entrar</button>
          <button className={mode === "register" ? "active" : ""} onClick={() => setMode("register")}>Crear cuenta</button>
        </div>

        <form onSubmit={submit} className="form-grid">
          {mode === "register" && (
            <>
              <label>Nombre<input name="name" value={form.name} onChange={change} required /></label>
              <label>Teléfono<input name="phone" value={form.phone} onChange={change} required /></label>
            </>
          )}
          <label>Correo<input type="email" name="email" value={form.email} onChange={change} required /></label>
          <label>Contraseña<input type="password" name="password" value={form.password} onChange={change} minLength={8} required /></label>

          {mode === "register" && (
            <>
              <label className="span-2">Tipo de cuenta
                <select name="role" value={form.role} onChange={change}>
                  <option value="CLIENT">Cliente</option>
                  <option value="DRIVER">Chofer</option>
                </select>
              </label>
              {form.role === "DRIVER" && (
                <>
                  <label>Marca<input name="vehicle_make" value={form.vehicle_make} onChange={change} required /></label>
                  <label>Modelo<input name="vehicle_model" value={form.vehicle_model} onChange={change} required /></label>
                  <label>Color<input name="vehicle_color" value={form.vehicle_color} onChange={change} required /></label>
                  <label>Año<input type="number" min="1990" max="2030" name="vehicle_year" value={form.vehicle_year} onChange={change} required /></label>
                  <label>Placa<input name="plate" value={form.plate} onChange={change} required /></label>
                  <label>Licencia<input name="license_number" value={form.license_number} onChange={change} required /></label>
                </>
              )}
            </>
          )}

          {error && <div className="error span-2">{error}</div>}
          <button className="primary span-2" disabled={busy}>{busy ? "Procesando…" : mode === "login" ? "Iniciar sesión" : "Registrarme"}</button>
        </form>

        <div className="demo-box">
          <strong>Cuentas demo</strong>
          <span>Cliente: cliente@demo.mx / Demo1234</span>
          <span>Chofer: chofer@demo.mx / Demo1234</span>
          <span>Admin: admin@demo.mx / Admin1234</span>
        </div>
      </section>
    </main>
  );
}
