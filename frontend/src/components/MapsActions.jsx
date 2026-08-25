import { googleMapsDirectionsUrl, googleMapsLocationUrl, osmDirectionsUrl, wazeDirectionsUrl } from "../navigation";

export default function MapsActions({ current, target, targetLabel = "Navegar" }) {
  return (
    <div className="maps-actions">
      {current && <a className="map-action" href={googleMapsLocationUrl(current)} target="_blank" rel="noreferrer">Mi ubicación en Maps</a>}
      {target && <a className="map-action primary-link" href={googleMapsDirectionsUrl(target)} target="_blank" rel="noreferrer">{targetLabel} · Google Maps</a>}
      {target && <a className="map-action" href={wazeDirectionsUrl(target)} target="_blank" rel="noreferrer">Abrir Waze</a>}
      {target && <a className="map-action" href={osmDirectionsUrl(current, target)} target="_blank" rel="noreferrer">Abrir OpenStreetMap</a>}
    </div>
  );
}
