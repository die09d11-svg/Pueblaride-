export function metersBetween(a, b) {
  if (!a || !b) return Infinity;
  const toRad = (value) => (value * Math.PI) / 180;
  const earthRadiusM = 6371000;
  const dLat = toRad(b.lat - a.lat);
  const dLng = toRad(b.lng - a.lng);
  const lat1 = toRad(a.lat);
  const lat2 = toRad(b.lat);
  const h = Math.sin(dLat / 2) ** 2
    + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLng / 2) ** 2;
  return 2 * earthRadiusM * Math.asin(Math.min(1, Math.sqrt(h)));
}

export function browserLooksMobile() {
  if (typeof navigator === "undefined") return false;
  if (navigator.userAgentData && typeof navigator.userAgentData.mobile === "boolean") {
    return navigator.userAgentData.mobile;
  }
  return /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent || "");
}

export function consensusLocation(samples, { mobile = false } = {}) {
  const valid = (samples || []).filter(Boolean).slice(-8);
  if (!valid.length) return null;

  const required = mobile ? 2 : 3;
  const radiusM = mobile ? 120 : 180;
  let bestCluster = [];

  for (const sample of valid) {
    const cluster = valid.filter((candidate) => metersBetween(sample.point, candidate.point) <= radiusM);
    if (cluster.length > bestCluster.length) bestCluster = cluster;
  }

  const best = [...bestCluster].sort((a, b) => a.accuracy - b.accuracy)[0] || null;
  if (!best) return null;

  // Un móvil con una lectura realmente fina puede presentar una sola muestra útil.
  if (mobile && best.accuracy <= 35) return { ...best, sampleCount: bestCluster.length };
  if (bestCluster.length < required) return null;
  return { ...best, sampleCount: bestCluster.length };
}

export function plausibleLiveClientPosition({ sample, ride, driverLocation, lastTrusted, nowMs = Date.now() }) {
  if (!sample?.point || !ride) return false;

  const pickup = { lat: ride.origin_lat, lng: ride.origin_lng };
  if (["ACCEPTED", "DRIVER_ARRIVED"].includes(ride.status)) {
    // Antes de abordar, la ubicación del pasajero debe seguir razonablemente cerca
    // del punto de recogida que confirmó manualmente.
    if (metersBetween(sample.point, pickup) > 3000) return false;
  }

  if (ride.status === "IN_PROGRESS" && driverLocation) {
    // Durante el viaje cliente y chofer deben viajar prácticamente juntos.
    if (metersBetween(sample.point, driverLocation) > 3000) return false;
  }

  if (lastTrusted?.point && lastTrusted?.at) {
    const elapsedSeconds = Math.max(1, (nowMs - lastTrusted.at) / 1000);
    const allowedMeters = 350 + (70 * elapsedSeconds); // 252 km/h + holgura GPS.
    if (metersBetween(lastTrusted.point, sample.point) > allowedMeters) return false;
  }

  return true;
}
