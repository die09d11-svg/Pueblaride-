import { useEffect } from "react";
import {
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

function Recenter({ point }) {
  const map = useMap();
  useEffect(() => {
    if (point) map.flyTo([point.lat, point.lng], Math.max(map.getZoom(), 14));
  }, [point, map]);
  return null;
}

export default function MapPicker({
  origin,
  destination,
  currentLocation,
  otherLocation,
  nearbyDrivers = [],
  routePoints = [],
  pickMode,
  onPick,
}) {
  const center = currentLocation || origin || { lat: 19.0414, lng: -98.2063 };
  const line = routePoints.length > 1
    ? routePoints
    : origin && destination
      ? [[origin.lat, origin.lng], [destination.lat, destination.lng]]
      : [];

  return (
    <MapContainer center={[center.lat, center.lng]} zoom={13} className="map">
      <TileLayer
        attribution='&copy; OpenStreetMap contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <ClickHandler mode={pickMode} onPick={onPick} />
      <Recenter point={currentLocation} />

      {origin && <Marker position={[origin.lat, origin.lng]}><Popup>Origen</Popup></Marker>}
      {destination && <Marker position={[destination.lat, destination.lng]}><Popup>Destino</Popup></Marker>}
      {line.length > 1 && <Polyline positions={line} />}

      {otherLocation && (
        <CircleMarker center={[otherLocation.lat, otherLocation.lng]} radius={10}>
          <Popup>Ubicación en tiempo real</Popup>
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
