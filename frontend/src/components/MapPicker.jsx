import { useEffect, useMemo, useRef, useState } from "react";
import {
  Circle,
  CircleMarker,
  MapContainer,
  Marker,
  Polyline,
  Popup,
  TileLayer,
  useMap,
  useMapEvents,
} from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

import markerIcon2x from "leaflet/dist/images/marker-icon-2x.png";
import markerIcon from "leaflet/dist/images/marker-icon.png";
import markerShadow from "leaflet/dist/images/marker-shadow.png";

L.Icon.Default.mergeOptions({
  iconRetinaUrl: markerIcon2x,
  iconUrl: markerIcon,
  shadowUrl: markerShadow,
});

function ClickHandler({ mode, onPick }) {
  useMapEvents({
    click(e) {
      if (mode) onPick(mode, { lat: e.latlng.lat, lng: e.latlng.lng });
    },
  });
  return null;
}

function InitialRecenter({ point }) {
  const map = useMap();
  const centered = useRef(false);
  useEffect(() => {
    if (point && !centered.current) {
      centered.current = true;
      map.flyTo([point.lat, point.lng], Math.max(map.getZoom(), 14));
    }
  }, [point, map]);
  return null;
}

function KeepLivePointVisible({ point, enabled }) {
  const map = useMap();
  const initialized = useRef(false);
  useEffect(() => {
    if (!enabled || !point) return;
    const latLng = L.latLng(point.lat, point.lng);
    if (!initialized.current) {
      initialized.current = true;
      map.flyTo(latLng, Math.max(map.getZoom(), 15), { animate: true, duration: 0.7 });
      return;
    }
    const safeBounds = map.getBounds().pad(-0.18);
    if (!safeBounds.contains(latLng)) map.panTo(latLng, { animate: true, duration: 0.65 });
  }, [point?.lat, point?.lng, enabled, map]);
  return null;
}

function bearingDegrees(from, to) {
  if (!from || !to) return 0;
  const toRad = (value) => (value * Math.PI) / 180;
  const toDeg = (value) => (value * 180) / Math.PI;
  const lat1 = toRad(from.lat);
  const lat2 = toRad(to.lat);
  const dLng = toRad(to.lng - from.lng);
  const y = Math.sin(dLng) * Math.cos(lat2);
  const x = Math.cos(lat1) * Math.sin(lat2)
    - Math.sin(lat1) * Math.cos(lat2) * Math.cos(dLng);
  return (toDeg(Math.atan2(y, x)) + 360) % 360;
}

function AnimatedCarMarker({ point, label, accuracyM = null }) {
  const [displayPoint, setDisplayPoint] = useState(point);
  const [bearing, setBearing] = useState(0);
  const previousTargetRef = useRef(point);

  useEffect(() => {
    if (!point) return undefined;
    const from = displayPoint || previousTargetRef.current || point;
    const to = point;
    const nextBearing = bearingDegrees(previousTargetRef.current || from, to);
    if (Number.isFinite(nextBearing)) setBearing(nextBearing);
    previousTargetRef.current = to;

    const started = performance.now();
    const duration = 900;
    let frame;
    const animate = (now) => {
      const t = Math.min(1, (now - started) / duration);
      const eased = 1 - ((1 - t) ** 3);
      setDisplayPoint({
        lat: from.lat + ((to.lat - from.lat) * eased),
        lng: from.lng + ((to.lng - from.lng) * eased),
      });
      if (t < 1) frame = requestAnimationFrame(animate);
    };
    frame = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(frame);
    // displayPoint is intentionally captured as the animation origin only when the target changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [point?.lat, point?.lng]);

  const icon = useMemo(() => L.divIcon({
    className: "live-car-leaflet-icon",
    html: `<div class="live-car-marker" style="transform: rotate(${bearing}deg)" aria-label="Chofer en movimiento">
      <svg viewBox="0 0 40 56" width="34" height="46" aria-hidden="true">
        <path d="M10 6C11 2 14 0 20 0s9 2 10 6l5 15v26c0 4-2 7-6 7h-2v2h-6v-2h-2v2h-6v-2h-2c-4 0-6-3-6-7V21L10 6Z" fill="currentColor"/>
        <path d="M12 9h16l3 11H9l3-11Z" fill="#dbeafe"/>
        <rect x="9" y="25" width="22" height="15" rx="4" fill="#f8fafc" opacity=".92"/>
        <circle cx="11" cy="45" r="3" fill="#111827"/><circle cx="29" cy="45" r="3" fill="#111827"/>
        <circle cx="12" cy="23" r="2" fill="#fde68a"/><circle cx="28" cy="23" r="2" fill="#fde68a"/>
      </svg>
    </div>`,
    iconSize: [42, 52],
    iconAnchor: [21, 26],
    popupAnchor: [0, -28],
  }), [bearing]);

  if (!displayPoint) return null;
  return (
    <Marker position={[displayPoint.lat, displayPoint.lng]} icon={icon} zIndexOffset={1000}>
      <Popup>{label}{accuracyM != null ? ` · precisión ±${Math.round(accuracyM)} m` : ""}</Popup>
    </Marker>
  );
}

export default function MapPicker({
  origin,
  destination,
  currentLocation,
  currentAccuracyM = null,
  currentLabel = "Tu ubicación",
  candidateLocation = null,
  candidateAccuracyM = null,
  candidateLabel = "Ubicación estimada · confirma si es correcta",
  otherLocation,
  otherAccuracyM = null,
  otherLabel = "Ubicación en tiempo real",
  otherMarkerType = "point",
  followOtherLocation = false,
  nearbyDrivers = [],
  routePoints = [],
  pickMode,
  onPick,
}) {
  const center = currentLocation || candidateLocation || origin || { lat: 19.0, lng: -97.9 };
  const initialZoom = currentLocation || candidateLocation || origin ? 13 : 8;
  const line = routePoints.length > 1
    ? routePoints
    : origin && destination
      ? [[origin.lat, origin.lng], [destination.lat, destination.lng]]
      : [];

  return (
    <MapContainer center={[center.lat, center.lng]} zoom={initialZoom} className="map">
      <TileLayer
        attribution='&copy; OpenStreetMap contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <ClickHandler mode={pickMode} onPick={onPick} />
      <InitialRecenter point={currentLocation || candidateLocation || origin} />
      <KeepLivePointVisible point={otherLocation} enabled={followOtherLocation} />

      {origin && <Marker position={[origin.lat, origin.lng]}><Popup>Punto de recogida</Popup></Marker>}
      {destination && <Marker position={[destination.lat, destination.lng]}><Popup>Destino</Popup></Marker>}
      {line.length > 1 && <Polyline positions={line} />}

      {candidateLocation && candidateAccuracyM != null && Number.isFinite(Number(candidateAccuracyM)) && (
        <Circle center={[candidateLocation.lat, candidateLocation.lng]} radius={Number(candidateAccuracyM)} pathOptions={{ weight: 2, dashArray: "6 5", fillOpacity: 0.04 }} />
      )}
      {candidateLocation && (
        <CircleMarker center={[candidateLocation.lat, candidateLocation.lng]} radius={9} pathOptions={{ weight: 3, dashArray: "4 3" }}>
          <Popup>{candidateLabel}{candidateAccuracyM != null ? ` · ±${Math.round(candidateAccuracyM)} m` : ""}</Popup>
        </CircleMarker>
      )}

      {currentLocation && currentAccuracyM != null && Number.isFinite(Number(currentAccuracyM)) && (
        <Circle center={[currentLocation.lat, currentLocation.lng]} radius={Number(currentAccuracyM)} pathOptions={{ weight: 1, fillOpacity: 0.05 }} />
      )}
      {currentLocation && (
        <CircleMarker center={[currentLocation.lat, currentLocation.lng]} radius={7}>
          <Popup>{currentLabel}{currentAccuracyM != null ? ` · ±${Math.round(currentAccuracyM)} m` : ""}</Popup>
        </CircleMarker>
      )}

      {otherLocation && otherAccuracyM != null && Number.isFinite(Number(otherAccuracyM)) && (
        <Circle center={[otherLocation.lat, otherLocation.lng]} radius={Number(otherAccuracyM)} pathOptions={{ weight: 1, fillOpacity: 0.035 }} />
      )}
      {otherLocation && otherMarkerType === "car" ? (
        <AnimatedCarMarker point={otherLocation} label={otherLabel} accuracyM={otherAccuracyM} />
      ) : otherLocation ? (
        <CircleMarker center={[otherLocation.lat, otherLocation.lng]} radius={11}>
          <Popup>{otherLabel}{otherAccuracyM != null ? ` · ±${Math.round(otherAccuracyM)} m` : ""}</Popup>
        </CircleMarker>
      ) : null}

      {nearbyDrivers.map((driver) => (
        <CircleMarker key={driver.id} center={[driver.lat, driver.lng]} radius={7}>
          <Popup>
            {driver.name} · {driver.vehicle || "Vehículo"} · {driver.distance_km} km
            {driver.is_verified ? " · Verificado" : ""}
          </Popup>
        </CircleMarker>
      ))}
    </MapContainer>
  );
}
