import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import useRealtime from "../useRealtime";

function urlBase64ToUint8Array(base64String) {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = window.atob(base64);
  return Uint8Array.from([...rawData].map((char) => char.charCodeAt(0)));
}

async function showLocalNotification(notification) {
  if (!("Notification" in window) || Notification.permission !== "granted") return;
  if (document.visibilityState === "visible") return;
  const registration = "serviceWorker" in navigator ? await navigator.serviceWorker.ready.catch(() => null) : null;
  if (registration?.showNotification) {
    await registration.showNotification(notification.title, {
      body: notification.body,
      icon: "/icon-192.png",
      badge: "/icon-192.png",
      data: { ride_id: notification.ride_id },
      tag: `puebla-ride-${notification.id}`,
    });
  }
}

export default function NotificationCenter() {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState([]);
  const [unread, setUnread] = useState(0);
  const [config, setConfig] = useState(null);
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    try {
      const result = await api("/notifications?limit=50");
      setItems(result.items || []);
      setUnread(result.unread_count || 0);
    } catch (_) {}
  }, []);

  useEffect(() => {
    refresh();
    api("/notifications/config").then(setConfig).catch(() => {});
  }, [refresh]);

  useRealtime((event) => {
    if (event.type !== "notification") return;
    refresh();
    if (!config?.push_enabled && event.notification) showLocalNotification(event.notification).catch(() => {});
  });

  async function markRead(item) {
    if (!item.read_at) await api(`/notifications/${item.id}/read`, { method: "PUT" });
    if (item.ride_id) window.dispatchEvent(new CustomEvent("puebla-ride-notification", { detail: item }));
    await refresh();
  }

  async function markAllRead() {
    await api("/notifications/read-all", { method: "POST" });
    await refresh();
  }

  async function enableNotifications() {
    setMessage("");
    if (!("Notification" in window) || !("serviceWorker" in navigator)) {
      setMessage("Este navegador no admite notificaciones PWA.");
      return;
    }
    const permission = await Notification.requestPermission();
    if (permission !== "granted") {
      setMessage("Permiso de notificaciones no concedido.");
      return;
    }
    const registration = await navigator.serviceWorker.ready;
    if (!config?.push_enabled || !config?.vapid_public_key) {
      setMessage("Avisos del dispositivo activos mientras la PWA permanezca conectada. Web Push se habilita al configurar VAPID en el servidor.");
      return;
    }
    let subscription = await registration.pushManager.getSubscription();
    if (!subscription) {
      subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(config.vapid_public_key),
      });
    }
    const json = subscription.toJSON();
    await api("/notifications/push-subscription", {
      method: "POST",
      body: JSON.stringify({
        endpoint: subscription.endpoint,
        p256dh: json.keys?.p256dh,
        auth: json.keys?.auth,
        expiration_time: subscription.expirationTime,
      }),
    });
    setMessage("Notificaciones Push activadas en este dispositivo.");
  }

  return (
    <div className="notification-center">
      <button className="notification-button" onClick={() => { setOpen((v) => !v); if (!open) refresh(); }} aria-label="Notificaciones">
        🔔{unread > 0 && <span className="notification-badge">{unread > 99 ? "99+" : unread}</span>}
      </button>
      {open && (
        <aside className="notification-popover">
          <div className="notification-header">
            <strong>Notificaciones</strong>
            <button className="ghost compact" onClick={markAllRead}>Marcar leídas</button>
          </div>
          <button className="secondary compact notification-enable" onClick={enableNotifications}>Activar avisos del dispositivo</button>
          {message && <small className="notification-help">{message}</small>}
          <div className="notification-list">
            {items.length === 0 && <p className="muted">Todavía no hay notificaciones.</p>}
            {items.map((item) => (
              <button key={item.id} className={`notification-item ${item.read_at ? "" : "unread"}`} onClick={() => markRead(item)}>
                <strong>{item.title}</strong>
                <span>{item.body}</span>
                <small>{new Date(item.created_at).toLocaleString("es-MX")}</small>
              </button>
            ))}
          </div>
        </aside>
      )}
    </div>
  );
}
