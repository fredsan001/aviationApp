// Route timing / interpolation for the ATC Trainer map (time-weighted by distance and speed).
export interface RoutePt { lat: number; lon: number; alt_ft?: number; hdg?: number; spd_kt?: number; label?: string }

const R = 6371000;
const rad = (d: number) => (d * Math.PI) / 180;

export function distM(a: RoutePt, b: RoutePt) {
  const dLat = rad(b.lat - a.lat), dLon = rad(b.lon - a.lon);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

export function bearing(a: RoutePt, b: RoutePt) {
  const y = Math.sin(rad(b.lon - a.lon)) * Math.cos(rad(b.lat));
  const x = Math.cos(rad(a.lat)) * Math.sin(rad(b.lat)) - Math.sin(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.cos(rad(b.lon - a.lon));
  return (((Math.atan2(y, x) * 180) / Math.PI) + 360) % 360;
}

/** Cumulative seconds at each waypoint (segment time = distance / average speed). */
export function routeTimes(route: RoutePt[]) {
  const cum = [0];
  for (let i = 1; i < route.length; i++) {
    const a = route[i - 1], b = route[i];
    const kt = Math.max(6, ((a.spd_kt ?? 0) + (b.spd_kt ?? 0)) / 2);
    cum.push(cum[i - 1] + distM(a, b) / (kt * 0.5144));
  }
  return cum;
}

/** Position at time t (s). Nose points along the direction of travel. */
export function routeAt(route: RoutePt[], cum: number[], t: number) {
  const total = cum[cum.length - 1] || 1;
  const tt = Math.min(total, Math.max(0, t));
  let i = 0;
  while (i < cum.length - 2 && tt > cum[i + 1]) i++;
  const a = route[i], b = route[i + 1] || route[i];
  const span = (cum[i + 1] ?? cum[i]) - cum[i];
  const f = span > 0 ? (tt - cum[i]) / span : 0;
  const moving = distM(a, b) > 3;
  return {
    lat: a.lat + (b.lat - a.lat) * f,
    lon: a.lon + (b.lon - a.lon) * f,
    alt: Math.round((a.alt_ft ?? 0) + ((b.alt_ft ?? 0) - (a.alt_ft ?? 0)) * f),
    hdg: Math.round(moving ? bearing(a, b) : (a.hdg ?? 0)),
    spd: Math.round((a.spd_kt ?? 0) + ((b.spd_kt ?? 0) - (a.spd_kt ?? 0)) * f),
    label: (f > 0.5 ? b.label : a.label) || '',
  };
}

/** Inverse of distAt: the time (s) at which the aircraft has travelled `m` metres along the route. */
export function timeAtDist(route: RoutePt[], cum: number[], m: number) {
  if (m <= 0) return 0;
  let d = 0;
  for (let i = 1; i < route.length; i++) {
    const seg = distM(route[i - 1], route[i]);
    if (m <= d + seg) return cum[i - 1] + (seg > 0 ? (m - d) / seg : 0) * (cum[i] - cum[i - 1]);
    d += seg;
  }
  return cum[cum.length - 1];
}

/** Distance (m) travelled along the route at time t. */
export function distAt(route: RoutePt[], cum: number[], t: number) {
  let d = 0;
  for (let i = 1; i < route.length; i++) {
    const seg = distM(route[i - 1], route[i]);
    if (t >= cum[i]) { d += seg; continue; }
    const span = cum[i] - cum[i - 1];
    return d + (span > 0 ? seg * (t - cum[i - 1]) / span : 0);
  }
  return d;
}
