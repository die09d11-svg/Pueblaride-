import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import useRealtime from "../useRealtime";
import AddressSearch from "./AddressSearch";
import ChatBox from "./ChatBox";
import MapPicker from "./MapPicker";
import RideHistory from "./RideHistory";
import SafetyPanel from "./SafetyPanel";
import { browserLooksMobile, consensusLocation, plausibleLiveClientPosition } from "../locationQuality";

const GPS_MAX_USABLE_ACCURACY_M = 500;
const GPS_MAX_AGE_MS = 30000;

function usablePosition(pos) {
  const accuracy = Number(pos?.coords?.accuracy ?? Infinity);
  const age = Date.now() - Number(pos?.timestamp || 0);
  if (!Number.isFinite(pos?.coords?.latitude) || !Number.isFinite(pos?.coords?.longitude)) return null;
  if (!Number.isFinite(accuracy) || accuracy > GPS_MAX_USABLE_ACCURACY_M) return null;
  if (age > GPS_MAX_AGE_MS) return null;
  return {
    point: { lat: pos.coords.latitude, lng: pos.coords.longitude },
    accuracy,
    timestamp: Number(pos?.timestamp || Date.now()),
  };
}

function defaultScheduleValue() {
  const d = new Date(Date.now() + 60 * 60 * 1000);
  const local = new Date(d.getTime() - d.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 16);
}

function formatClock(value) {
  if (!value) return "—";
  const text = String(value);
  const normalized = /(?:Z|[+-]\d{2}:?\d{2})$/.test(text) ? text : `${text}Z`;
  return new Date(normalized).toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit" });
}

export default function ClientDashboard({ user }) {
  const [clientLocation, setClientLocation] = useState(null);
  const [clientLocationAccuracy, setClientLocationAccuracy] = useState(null);
  const [detectingLocation, setDetectingLocation] = useState(false);
  const [locationQualityMessage, setLocationQualityMessage] = useState("");
  const [locationCandidate, setLocationCandidate] = useState(null);
  const [locationCandidateAddress, setLocationCandidateAddress] = useState("");
  const [resolvingCandidateAddress, setResolvingCandidateAddress] = useState(false);
  const [locationPromptOpen, setLocationPromptOpen] = useState(false);
  const [originConfirmed, setOriginConfirmed] = useState(false);
  const [origin, setOrigin] = useState(null);
  const [destination, setDestination] = useState(null);
  const [originAddress, setOriginAddress] = useState("");
  const [destinationAddress, setDestinationAddress] = useState("");
  const [pickMode, setPickMode] = useState("destination");
  const [estimate, setEstimate] = useState(null);
  const [currentRide, setCurrentRide] = useState(null);
  const [liveDriverLocation, setLiveDriverLocation] = useState(null);
  const [liveDriverAccuracy, setLiveDriverAccuracy] = useState(null);
  const [liveTracking, setLiveTracking] = useState(null);
  const [drivers, setDrivers] = useState([]);
  const [history, setHistory] = useState([]);
  const [scheduled, setScheduled] = useState([]);
  const [paymentConfig, setPaymentConfig] = useState(null);
  const [paymentMethod, setPaymentMethod] = useState("CASH");
  const [passengers, setPassengers] = useState(1);
  const [tripNotes, setTripNotes] = useState("");
  const [scheduleEnabled, setScheduleEnabled] = useState(false);
  const [scheduledFor, setScheduledFor] = useState(defaultScheduleValue());
  const [view, setView] = useState("ride");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [initialRideLoaded, setInitialRideLoaded] = useState(false);

  const currentRideRef = useRef(null);
  const lastEtaRefreshRef = useRef(0);
  const initialLocationRequestedRef = useRef(false);
  const announcedDriverRef = useRef(null);
  const locationDetectionWatchRef = useRef(null);
  const locationDetectionTimerRef = useRef(null);
  const trustedClientLocationRef = useRef(null);
  const liveDriverLocationRef = useRef(null);
  const isMobileDevice = useMemo(() => browserLooksMobile(), []);

  useEffect(() => {
    currentRideRef.current = currentRide;
  }, [currentRide]);

  useEffect(() => {
    liveDriverLocationRef.current = liveDriverLocation;
  }, [liveDriverLocation]);

  const refreshLive = useCallback(async (rideId) => {
    if (!rideId) return;
    try {
      const live = await api(`/rides/${rideId}/live`);
      setLiveTracking(live);
      if (live.driver_lat != null && live.driver_lng != null) {
        setLiveDriverLocation({ lat: live.driver_lat, lng: live.driver_lng });
        setLiveDriverAccuracy(live.driver_accuracy_m ?? null);
      } else {
        setLiveDriverLocation(null);
        setLiveDriverAccuracy(null);
      }
    } catch (_) {}
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [current, rides, planned] = await Promise.all([
        api("/rides/current"),
        api("/rides/history"),
        api("/rides/scheduled"),
      ]);
      setCurrentRide(current);
      setHistory(rides);
      setScheduled(planned);
      if (current?.driver?.lat != null && current?.driver?.lng != null) {
        setLiveDriverLocation({ lat: current.driver.lat, lng: current.driver.lng });
      } else if (!current?.driver) {
        setLiveDriverLocation(null);
        setLiveDriverAccuracy(null);
      }
      if (!current) setLiveTracking(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setInitialRideLoaded(true);
    }
  }, []);

  useRealtime((event) => {
    const ride = currentRideRef.current;
    if (event.type === "location" && ride && event.ride_id === ride.id) {
      if (ride.driver?.id && event.user_id === ride.driver.id) {
        setLiveDriverLocation({ lat: event.lat, lng: event.lng });
        setLiveDriverAccuracy(event.accuracy_m ?? null);
        const now = Date.now();
        if (now - lastEtaRefreshRef.current > 9000) {
          lastEtaRefreshRef.current = now;
          refreshLive(ride.id);
        }
      }
      return;
    }
    if (["ride_update", "sos", "chat", "notification"].includes(event.type)) {
      refresh();
      if (event.ride_id) refreshLive(event.ride_id);
    }
  });

  async function publishClientLocation(point, accuracyM = null) {
    setClientLocation(point);
    setClientLocationAccuracy(accuracyM);
    try {
      await api("/location", {
        method: "PUT",
        body: JSON.stringify({ lat: point.lat, lng: point.lng, accuracy_m: accuracyM }),
      });
    } catch (_) {}
  }

  function stopLocationDetection() {
    if (locationDetectionWatchRef.current != null && navigator.geolocation) {
      navigator.geolocation.clearWatch(locationDetectionWatchRef.current);
      locationDetectionWatchRef.current = null;
    }
    if (locationDetectionTimerRef.current) {
      clearTimeout(locationDetectionTimerRef.current);
      locationDetectionTimerRef.current = null;
    }
    setDetectingLocation(false);
  }

  function detectMyLocation({ askConfirmation = true } = {}) {
    stopLocationDetection();
    setError("");
    setLocationQualityMessage("");

    if (!navigator.geolocation) {
      setClientLocation(null);
      setClientLocationAccuracy(null);
      setLocationCandidate(null);
      setError("Este dispositivo no ofrece geolocalización. Marca manualmente el punto de recogida en el mapa.");
      setPickMode("origin");
      return;
    }

    setDetectingLocation(true);
    const samples = [];

    const previewCandidate = (sample) => {
      stopLocationDetection();
      setLocationCandidate({ ...sample.point, accuracy: sample.accuracy, sampleCount: sample.sampleCount || 1 });
      setLocationCandidateAddress("");
      setLocationPromptOpen(Boolean(askConfirmation && !currentRideRef.current));
      setLocationQualityMessage(
        `${isMobileDevice ? "Ubicación del dispositivo" : "Ubicación estimada por navegador"}: ±${Math.round(sample.accuracy)} m. `
        + `${sample.sampleCount || 1} lectura(s) coherente(s).`
      );
      setResolvingCandidateAddress(true);
      api(`/geocode/reverse?lat=${encodeURIComponent(sample.point.lat)}&lng=${encodeURIComponent(sample.point.lng)}`)
        .then((result) => setLocationCandidateAddress(result?.label || ""))
        .catch(() => setLocationCandidateAddress(""))
        .finally(() => setResolvingCandidateAddress(false));
      // Importante: una posición automática todavía NO se publica al backend.
      // Sólo se vuelve operativa cuando el usuario confirma el punto.
    };

    const onPosition = (pos) => {
      const sample = usablePosition(pos);
      if (!sample) return;
      samples.push(sample);
      if (samples.length > 8) samples.shift();
      const consensus = consensusLocation(samples, { mobile: isMobileDevice });
      if (consensus) previewCandidate(consensus);
    };

    const onError = () => {
      const consensus = consensusLocation(samples, { mobile: isMobileDevice });
      if (consensus) {
        previewCandidate(consensus);
        return;
      }
      stopLocationDetection();
      setLocationCandidate(null);
      setError("No pudimos obtener una ubicación confiable. No se usó ninguna ubicación de respaldo. Marca tu punto de recogida manualmente.");
      setPickMode("origin");
    };

    locationDetectionWatchRef.current = navigator.geolocation.watchPosition(
      onPosition,
      onError,
      { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 }
    );

    locationDetectionTimerRef.current = setTimeout(() => {
      const consensus = consensusLocation(samples, { mobile: isMobileDevice });
      if (consensus) previewCandidate(consensus);
      else onError();
    }, 22000);
  }

  function confirmCurrentLocation() {
    if (!locationCandidate) return;
    const point = { lat: locationCandidate.lat, lng: locationCandidate.lng };
    setOrigin(point);
    setOriginAddress(locationCandidateAddress || "Ubicación actual confirmada");
    setOriginConfirmed(true);
    setLocationPromptOpen(false);
    setPickMode("destination");
    trustedClientLocationRef.current = { point, at: Date.now() };
    publishClientLocation(point, locationCandidate.accuracy ?? null);
    setMessage("Punto de recogida confirmado. Ahora selecciona tu destino.");
  }

  function adjustPickupLocation() {
    setOrigin(null);
    setOriginAddress("");
    setOriginConfirmed(false);
    setLocationPromptOpen(false);
    setLocationCandidate(null);
    setLocationCandidateAddress("");
    setClientLocation(null);
    setClientLocationAccuracy(null);
    trustedClientLocationRef.current = null;
    setPickMode("origin");
    setMessage("Toca en el mapa el punto exacto donde quieres que te recojan.");
  }

  useEffect(() => {
    refresh();
    api("/payments/config").then(setPaymentConfig).catch(() => {});
  }, [refresh]);

  useEffect(() => {
    if (!initialRideLoaded || initialLocationRequestedRef.current) return;
    initialLocationRequestedRef.current = true;
    if (currentRideRef.current) return;
    if (!isMobileDevice) {
      setPickMode("origin");
      setLocationQualityMessage("En computadora la ubicación puede provenir de Wi‑Fi/red y ser muy aproximada. Puedes marcar tu recogida directamente en el mapa o pulsar Detectar ubicación aproximada.");
      return;
    }
    detectMyLocation({ askConfirmation: true });
  }, [initialRideLoaded, isMobileDevice]);

  useEffect(() => () => stopLocationDetection(), []);

  useEffect(() => {
    if (!currentRide || !navigator.geolocation) return undefined;
    const watch = navigator.geolocation.watchPosition(
      (pos) => {
        const sample = usablePosition(pos);
        if (!sample) return;
        const ride = currentRideRef.current;
        if (!plausibleLiveClientPosition({
          sample,
          ride,
          driverLocation: liveDriverLocationRef.current,
          lastTrusted: trustedClientLocationRef.current,
        })) {
          setLocationQualityMessage("Se descartó una lectura de ubicación incoherente con tu viaje. El punto confirmado no cambió.");
          return;
        }
        trustedClientLocationRef.current = { point: sample.point, at: Date.now() };
        publishClientLocation(sample.point, sample.accuracy);
      },
      () => {},
      { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 }
    );
    return () => navigator.geolocation.clearWatch(watch);
  }, [currentRide?.id, currentRide?.status]);

  useEffect(() => {
    setLiveDriverLocation(null);
    setLiveDriverAccuracy(null);
  }, [currentRide?.id]);

  useEffect(() => {
    if (!currentRide?.id || !["ACCEPTED", "DRIVER_ARRIVED", "IN_PROGRESS"].includes(currentRide.status)) {
      setLiveTracking(null);
      return undefined;
    }
    refreshLive(currentRide.id);
    const timer = setInterval(() => refreshLive(currentRide.id), 15000);
    return () => clearInterval(timer);
  }, [currentRide?.id, currentRide?.status, refreshLive]);

  useEffect(() => {
    const driver = currentRide?.driver;
    if (!driver?.id || announcedDriverRef.current === driver.id) return;
    announcedDriverRef.current = driver.id;
    setMessage(`Tu chofer es ${driver.name}. ${driver.vehicle || "Vehículo por confirmar"}${driver.plate ? ` · placa ${driver.plate}` : ""}.`);
  }, [currentRide?.driver?.id]);

  useEffect(() => {
    if (!origin || currentRide) return;
    api(`/drivers/nearby?lat=${origin.lat}&lng=${origin.lng}&radius_km=40`).then(setDrivers).catch(() => setDrivers([]));
  }, [origin, currentRide]);

  useEffect(() => {
    setEstimate(null);
    if (!origin || !destination || !originConfirmed || currentRide) return;
    const timer = setTimeout(() => {
      api("/rides/estimate", {
        method: "POST",
        body: JSON.stringify({
          origin_lat: origin.lat,
          origin_lng: origin.lng,
          destination_lat: destination.lat,
          destination_lng: destination.lng,
          scheduled_for: scheduleEnabled && scheduledFor ? new Date(scheduledFor).toISOString() : null,
        }),
      }).then(setEstimate).catch((e) => setError(e.message));
    }, 300);
    return () => clearTimeout(timer);
  }, [origin, destination, originConfirmed, currentRide, scheduleEnabled, scheduledFor]);

  async function pick(mode, point) {
    if (currentRide) return;
    let reverseLabel = "";
    try {
      const result = await api(`/geocode/reverse?lat=${encodeURIComponent(point.lat)}&lng=${encodeURIComponent(point.lng)}`);
      reverseLabel = result?.label || "";
    } catch (_) {}
    if (mode === "origin") {
      setOrigin(point);
      setOriginAddress(reverseLabel || "Punto de recogida seleccionado en el mapa");
      setOriginConfirmed(true);
      setLocationCandidate(null);
      setLocationCandidateAddress("");
      setClientLocation(null);
      setClientLocationAccuracy(null);
      trustedClientLocationRef.current = null;
      setPickMode("destination");
      setMessage("Punto de recogida ajustado y confirmado.");
    }
    if (mode === "destination") {
      setDestination(point);
      setDestinationAddress(reverseLabel || "Destino seleccionado en el mapa");
    }
  }

  function selectAddress(mode, point) {
    if (mode === "origin") {
      setOrigin({ lat: point.lat, lng: point.lng });
      setOriginAddress(point.address);
      setOriginConfirmed(true);
      setLocationCandidate(null);
      setClientLocation(null);
      setClientLocationAccuracy(null);
      trustedClientLocationRef.current = null;
      setPickMode("destination");
    } else {
      setDestination({ lat: point.lat, lng: point.lng });
      setDestinationAddress(point.address);
    }
  }

  async function requestRide() {
    if (!origin || !destination || !originConfirmed) return;
    setError("");
    setMessage("");
    try {
      const body = {
        origin_lat: origin.lat,
        origin_lng: origin.lng,
        destination_lat: destination.lat,
        destination_lng: destination.lng,
        origin_address: originAddress || `Origen ${origin.lat.toFixed(5)}, ${origin.lng.toFixed(5)}`,
        destination_address: destinationAddress || `Destino ${destination.lat.toFixed(5)}, ${destination.lng.toFixed(5)}`,
        payment_method: paymentMethod,
        passenger_count: Number(passengers),
        trip_notes: tripNotes || null,
        scheduled_for: scheduleEnabled ? new Date(scheduledFor).toISOString() : null,
      };
      const ride = await api("/rides", { method: "POST", body: JSON.stringify(body) });
      if (ride.status === "SCHEDULED") {
        setMessage(`Viaje #${ride.id} programado correctamente.`);
        setView("scheduled");
      } else {
        setCurrentRide(ride);
        if (ride.driver) {
          setMessage(`Tu chofer es ${ride.driver.name}. ${ride.driver.vehicle || "Vehículo por confirmar"}${ride.driver.plate ? ` · placa ${ride.driver.plate}` : ""}.`);
        } else {
          setMessage("Solicitud creada; esperando un chofer disponible.");
        }
      }
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function cancelRide(rideId = currentRide?.id) {
    if (!rideId) return;
    try {
      await api(`/rides/${rideId}/cancel`, { method: "POST" });
      if (currentRide?.id === rideId) setCurrentRide(null);
      setMessage("Viaje cancelado.");
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  const driverLocation = liveDriverLocation;
  const mapOrigin = currentRide ? { lat: currentRide.origin_lat, lng: currentRide.origin_lng } : origin;
  const mapDestination = currentRide ? { lat: currentRide.destination_lat, lng: currentRide.destination_lng } : destination;
  const routePoints = currentRide && liveTracking?.route_points?.length > 1
    ? liveTracking.route_points
    : currentRide?.route_points || estimate?.route_points || [];

  return (
    <div className="dashboard-grid">
      <section className="panel map-panel">
        <MapPicker
          origin={mapOrigin}
          destination={mapDestination}
          currentLocation={clientLocation}
          currentAccuracyM={clientLocationAccuracy}
          currentLabel="Tu ubicación confirmada"
          candidateLocation={!currentRide ? locationCandidate : null}
          candidateAccuracyM={!currentRide ? locationCandidate?.accuracy ?? null : null}
          candidateLabel={isMobileDevice ? "Ubicación detectada · confirma si es correcta" : "Ubicación estimada por computadora · confirma en el mapa"}
          otherLocation={driverLocation}
          otherAccuracyM={liveDriverAccuracy}
          otherLabel="Chofer en tiempo real"
          otherMarkerType={currentRide && driverLocation ? "car" : "point"}
          followOtherLocation={Boolean(currentRide && driverLocation)}
          nearbyDrivers={currentRide ? [] : drivers}
          routePoints={routePoints}
          pickMode={currentRide ? null : pickMode}
          onPick={pick}
        />
      </section>

      <section className="panel sidebar">
        <div className="dashboard-hero client-hero">
          <div>
            <span className="eyebrow">Cliente · PWA</span>
            <h2>Hola, {user.name}</h2>
            <p>Confirma tu recogida, revisa la tarifa y sigue a tu chofer en tiempo real.</p>
          </div>
          <div className="hero-mini-stats">
            <article className="hero-stat"><strong>{drivers.length}</strong><span>Choferes visibles</span></article>
            <article className="hero-stat"><strong>{scheduleEnabled ? "Sí" : "No"}</strong><span>Viaje programado</span></article>
            <article className="hero-stat"><strong>{paymentMethod === "CASH" ? "Efectivo" : paymentMethod === "TRANSFER" ? "Transferencia" : "Tarjeta"}</strong><span>Método de pago</span></article>
          </div>
        </div>
        <div className="segmented compact-tabs multi-tabs">
          <button className={view === "ride" ? "active" : ""} onClick={() => setView("ride")}>Viaje</button>
          <button className={view === "scheduled" ? "active" : ""} onClick={() => setView("scheduled")}>Programados</button>
          <button className={view === "safety" ? "active" : ""} onClick={() => setView("safety")}>Seguridad</button>
          <button className={view === "history" ? "active" : ""} onClick={() => setView("history")}>Historial</button>
        </div>

        {view === "history" && <div className="content-section"><RideHistory rides={history} role="CLIENT" onChange={refresh} /></div>}
        {view === "scheduled" && <div className="content-section"><ScheduledList rides={scheduled} onCancel={cancelRide} /></div>}
        {view === "safety" && <div className="content-section"><SafetyPanel ride={currentRide} /></div>}
        {view === "ride" && <div className="content-section">{currentRide ? (
          <RideStatus
            ride={currentRide}
            user={user}
            liveTracking={liveTracking}
            driverLocation={driverLocation}
            driverAccuracy={liveDriverAccuracy}
            onCancel={() => cancelRide()}
          />
        ) : (
          <>
            {locationPromptOpen && locationCandidate && (
              <div className="location-confirmation">
                <strong>¿Esta es la ubicación correcta para recogerte?</strong>
                <span className="detected-address">{resolvingCandidateAddress ? "Buscando dirección…" : locationCandidateAddress || "Dirección no disponible; revisa el punto en el mapa."}</span>
                <small>Precisión reportada: ±{Math.round(locationCandidate.accuracy || 0)} m · {locationCandidate.sampleCount || 1} lectura(s) coherente(s).</small>
                {!isMobileDevice && <small><strong>En computadora puede ser una estimación por Wi‑Fi/red y no un GPS físico.</strong> Si el punto no coincide visualmente con tu ubicación, elige “No, ajustar en mapa”.</small>}
                <div className="location-confirmation-actions">
                  <button className="primary" onClick={confirmCurrentLocation}>Sí, recogerme aquí</button>
                  <button className="secondary" onClick={adjustPickupLocation}>No, ajustar en mapa</button>
                </div>
              </div>
            )}

            <AddressSearch label="Origen" value={originAddress} placeholder="Calle, colonia o lugar" onSelect={(p) => selectAddress("origin", p)} />
            <AddressSearch label="Destino" value={destinationAddress} placeholder="Ej. Atlixco, CAPU, Angelópolis…" onSelect={(p) => selectAddress("destination", p)} />
            <div className="segmented">
              <button className={pickMode === "origin" ? "active" : ""} onClick={() => setPickMode("origin")}>Ajustar recogida</button>
              <button className={pickMode === "destination" ? "active" : ""} onClick={() => setPickMode("destination")}>Marcar destino</button>
            </div>
            <button className="secondary" disabled={detectingLocation} onClick={() => detectMyLocation({ askConfirmation: true })}>{detectingLocation ? "Buscando ubicación…" : isMobileDevice ? "Detectar mi ubicación otra vez" : "Detectar ubicación aproximada"}</button>
            {locationQualityMessage && <div className="muted">{locationQualityMessage}</div>}
            {originConfirmed && <div className="pickup-confirmed">✓ Punto de recogida confirmado</div>}

            <div className="trip-options">
              <label>Pasajeros<select value={passengers} onChange={(e) => setPassengers(e.target.value)}>{[1,2,3,4,5,6].map((n) => <option key={n} value={n}>{n}</option>)}</select></label>
              <label>Pago<select value={paymentMethod} onChange={(e) => setPaymentMethod(e.target.value)}>
                <option value="CASH">Efectivo</option>
                <option value="TRANSFER">Transferencia</option>
                <option value="CARD" disabled={!paymentConfig?.card_enabled}>Tarjeta {paymentConfig?.card_enabled ? "" : "(no configurada)"}</option>
              </select></label>
            </div>
            <label className="inline-check schedule-toggle"><input type="checkbox" checked={scheduleEnabled} onChange={(e) => setScheduleEnabled(e.target.checked)} />Programar para otro momento</label>
            {scheduleEnabled && <label>Fecha y hora<input type="datetime-local" value={scheduledFor} onChange={(e) => setScheduledFor(e.target.value)} /></label>}
            <label>Notas para el chofer<textarea rows="2" maxLength={500} placeholder="Punto de referencia, equipaje, indicaciones…" value={tripNotes} onChange={(e) => setTripNotes(e.target.value)} /></label>

            {estimate && (
              <div className="fare-card">
                <span>{estimate.fare_type === "INTERMUNICIPAL" ? "Tarifa intermunicipal" : "Tarifa local"}</span>
                <strong>${estimate.estimated_fare.toFixed(2)} MXN</strong>
                <small>{estimate.distance_km} km · aprox. {estimate.estimated_minutes} min</small>
                <small>{estimate.origin_zone} → {estimate.destination_zone}</small>
                {estimate.surge_multiplier > 1 && <small>Demanda actual: ×{estimate.surge_multiplier.toFixed(2)}</small>}
                <small>Ruta: {estimate.routing_source === "osrm" ? "vial" : "aproximación de respaldo"}</small>
              </div>
            )}
            <button className="primary" disabled={!origin || !originConfirmed || !destination || !estimate || (scheduleEnabled && !scheduledFor)} onClick={requestRide}>
              {scheduleEnabled ? "Programar viaje" : "Solicitar viaje"}
            </button>
            <div className="muted">Choferes libres visibles a 40 km: {drivers.length}</div>
          </>
        )}</div>}

        {message && <div className="success">{message}</div>}
        {error && <div className="error">{error}</div>}
      </section>
    </div>
  );
}

function ScheduledList({ rides, onCancel }) {
  if (!rides.length) return <p className="muted">No tienes viajes programados pendientes.</p>;
  return <div className="history-list">{rides.map((ride) => <article className="history-row scheduled-row" key={ride.id}>
    <div><strong>#{ride.id} · Programado</strong><span>{ride.origin_zone} → {ride.destination_zone}</span><small>{ride.scheduled_for ? new Date(ride.scheduled_for).toLocaleString("es-MX") : "Sin fecha"}</small></div>
    <div className="history-money"><strong>${ride.estimated_fare.toFixed(2)}</strong><span>{ride.payment_method}</span><button className="ghost compact" onClick={() => onCancel(ride.id)}>Cancelar</button></div>
  </article>)}</div>;
}

function RideStatus({ ride, user, liveTracking, driverLocation, driverAccuracy, onCancel }) {
  const labels = { REQUESTED: "Buscando chofer", ACCEPTED: "Chofer en camino", DRIVER_ARRIVED: "Tu chofer llegó", IN_PROGRESS: "Viaje en curso" };
  const clientDistance = liveTracking?.client_distance_to_pickup_m;
  return (
    <div className="ride-card">
      <div className="status-pill">{labels[ride.status] || ride.status}</div>
      <h3>Viaje #{ride.id}</h3>
      <p>{ride.distance_km} km · tarifa estimada ${ride.estimated_fare.toFixed(2)} MXN</p>
      <p className="muted">{ride.origin_zone} → {ride.destination_zone} · {ride.fare_type}</p>
      <p className="muted">Pago: {ride.payment_method} · {ride.passenger_count} pasajero(s)</p>
      {ride.trip_notes && <p className="trip-note">Nota: {ride.trip_notes}</p>}

      {ride.driver ? (
        <>
          <div className="driver-assigned-card">
            <span className="eyebrow">Tu chofer</span>
            <strong>{ride.driver.name} {ride.driver.is_verified ? "✓" : ""}</strong>
            <span>{ride.driver.vehicle}</span>
            <span>Placa: {ride.driver.plate}</span>
            <span>Calificación: {ride.driver.rating?.toFixed?.(1) || "—"}</span>
            <a href={`tel:${ride.driver.phone}`}>Llamar al chofer</a>
          </div>

          <div className="eta-grid">
            {ride.status === "ACCEPTED" && (
              <div className="eta-card">
                <span>Chofer llega aprox.</span>
                <strong>{formatClock(liveTracking?.pickup_eta_at)}</strong>
                <small>{liveTracking?.pickup_eta_minutes != null ? `${liveTracking.pickup_eta_minutes} min` : "Calculando…"}</small>
                {liveTracking?.driver_distance_to_pickup_km != null && <small>{liveTracking.driver_distance_to_pickup_km.toFixed(1)} km hasta recogerte</small>}
              </div>
            )}
            {["ACCEPTED", "DRIVER_ARRIVED", "IN_PROGRESS"].includes(ride.status) && (
              <div className="eta-card">
                <span>Llegada al destino aprox.</span>
                <strong>{formatClock(liveTracking?.destination_eta_at)}</strong>
                <small>{liveTracking?.destination_eta_minutes != null ? `${liveTracking.destination_eta_minutes} min desde ahora` : "Calculando…"}</small>
                {liveTracking?.driver_distance_to_destination_km != null && <small>{liveTracking.driver_distance_to_destination_km.toFixed(1)} km restantes</small>}
              </div>
            )}
          </div>

          {driverLocation ? (
            <div className="live-location-note">
              <strong>● Chofer visible en tiempo real</strong>
              <span>El automóvil del mapa se mueve con cada posición reportada por el dispositivo del chofer.</span>
              <small>Posición: {driverLocation.lat.toFixed(6)}, {driverLocation.lng.toFixed(6)}{driverAccuracy != null ? ` · precisión ±${Math.round(driverAccuracy)} m` : ""}</small>
              {liveTracking?.driver_location_updated_at && <small>Última posición: {formatClock(liveTracking.driver_location_updated_at)}</small>}
            </div>
          ) : <p className="muted">Esperando la primera posición GPS del chofer…</p>}

          {clientDistance != null && clientDistance > 120 && ["ACCEPTED", "DRIVER_ARRIVED"].includes(ride.status) && (
            <div className="warning-note">Estás aproximadamente a {Math.round(clientDistance)} m del punto de recogida que confirmaste.</div>
          )}
          {ride.arrived_at && <p className="success">El chofer llegó a las {formatClock(ride.arrived_at)}.</p>}
        </>
      ) : <p className="muted">La solicitud está visible sólo para choferes disponibles. En cuanto uno la tome, verás aquí su nombre, vehículo y placa.</p>}

      {ride.driver && ["ACCEPTED", "DRIVER_ARRIVED", "IN_PROGRESS"].includes(ride.status) && <ChatBox rideId={ride.id} currentUserId={user.id} />}
      {["REQUESTED", "ACCEPTED", "DRIVER_ARRIVED"].includes(ride.status) && <button className="danger" onClick={onCancel}>Cancelar viaje</button>}
    </div>
  );
}
