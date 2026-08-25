function pointString(point) {
  return `${Number(point.lat).toFixed(6)},${Number(point.lng).toFixed(6)}`;
}

export function googleMapsLocationUrl(point) {
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(pointString(point))}`;
}

export function googleMapsDirectionsUrl(target) {
  return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(pointString(target))}&travelmode=driving`;
}

export function wazeDirectionsUrl(target) {
  return `https://www.waze.com/ul?ll=${encodeURIComponent(pointString(target))}&navigate=yes`;
}

export function osmDirectionsUrl(current, target) {
  if (!current) {
    return `https://www.openstreetmap.org/?mlat=${target.lat}&mlon=${target.lng}#map=17/${target.lat}/${target.lng}`;
  }
  const route = `${pointString(current)};${pointString(target)}`;
  return `https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=${encodeURIComponent(route)}`;
}
