import { useEffect, useRef } from "react";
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

export default function MapPicker({
  origin,
  destination,
  currentLocation,
  currentAccuracyM = null,
  currentLabel = "Tu ubicación",
  otherLocation,
  otherLabel = "Ubicación en tiempo real",
  nearbyDrivers = [],
  routePoints = [],
  pickMode,
  onPick,
}) {
  const center = currentLocation || origin || { lat: 19.0, lng: -97.9 };
  const initialZoom = currentLocation || origin ? 13 : 8;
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
      <InitialRecenter point={currentLocation || origin} />

      {origin && <Marker position={[origin.lat, origin.lng]}><Popup>Punto de recogida</Popup></Marker>}
      {destination && <Marker position={[destination.lat, destination.lng]}><Popup>Destino</Popup></Marker>}
      {line.length > 1 && <Polyline positions={line} />}

      {currentLocation && currentAccuracyM != null && Number.isFinite(Number(currentAccuracyM)) && (
        <Circle center={[currentLocation.lat, currentLocation.lng]} radius={Number(currentAccuracyM)} pathOptions={{ weight: 1, fillOpacity: 0.05 }} />
      )}
      {currentLocation && (
        <CircleMarker center={[currentLocation.lat, currentLocation.lng]} radius={7}>
          <Popup>{currentLabel}{currentAccuracyM != null ? ` · ±${Math.round(currentAccuracyM)} m` : ""}</Popup>
        </CircleMarker>
      )}
      {otherLocation && (
        <CircleMarker center={[otherLocation.lat, otherLocation.lng]} radius={11}>
          <Popup>{otherLabel}</Popup>
        </CircleMarker>
      )}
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
