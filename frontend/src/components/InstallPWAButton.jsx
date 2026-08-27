import { useEffect, useMemo, useState } from "react";

export default function InstallPWAButton() {
  const [installEvent, setInstallEvent] = useState(null);
  const [installed, setInstalled] = useState(() => window.matchMedia?.("(display-mode: standalone)")?.matches || window.navigator.standalone === true);
  const [message, setMessage] = useState("");
  const isIOS = useMemo(() => /iphone|ipad|ipod/i.test(navigator.userAgent), []);

  useEffect(() => {
    function onBeforeInstall(event) {
      event.preventDefault();
      setInstallEvent(event);
    }
    function onInstalled() {
      setInstalled(true);
      setInstallEvent(null);
      setMessage("Puebla Ride quedó instalada en este dispositivo.");
    }
    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstall);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  async function install() {
    if (installed) return;
    if (installEvent) {
      await installEvent.prompt();
      const choice = await installEvent.userChoice;
      if (choice?.outcome === "accepted") setMessage("Instalación aceptada. Puebla Ride aparecerá como app en tu dispositivo.");
      setInstallEvent(null);
      return;
    }
    if (isIOS) {
      setMessage("En iPhone/iPad: abre Compartir y elige “Agregar a pantalla de inicio”.");
      return;
    }
    setMessage("Si tu navegador no muestra la instalación automática, abre el menú del navegador y elige “Instalar aplicación” o “Agregar a pantalla de inicio”.");
  }

  return (
    <div className="install-pwa-card">
      <div>
        <span className="eyebrow">Aplicación móvil</span>
        <strong>{installed ? "Puebla Ride está instalada" : "Instala Puebla Ride en tu teléfono"}</strong>
        <small>Funciona como PWA: icono en pantalla de inicio, apertura a pantalla completa y actualizaciones desde la web.</small>
      </div>
      {!installed && <button type="button" className="secondary" onClick={install}>Instalar Puebla Ride</button>}
      {message && <span className="install-help">{message}</span>}
    </div>
  );
}
