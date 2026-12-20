// Page loaded inside the WebView (or an iframe on web) by ReadbackMap3D.
// MapLibre GL draws Esri satellite imagery draped on real terrain (AWS Terrain Tiles),
// with the route of the instruction and a chase camera that follows the aircraft.
// Messages in:  {t:'card', map, icao}  ·  {t:'p', p}   (via window.__rb or postMessage)
// Messages out: {t:'ready'} · {t:'fail', e}

const MAPLIBRE = 'https://unpkg.com/maplibre-gl@5.6.0/dist';
const MAPLIBRE_ALT = 'https://cdn.jsdelivr.net/npm/maplibre-gl@5.6.0/dist';

export const READBACK_MAP_3D_HTML = `<!doctype html>
<html><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<link rel="stylesheet" href="${MAPLIBRE}/maplibre-gl.css">
<style>
  html, body { margin: 0; height: 100%; overflow: hidden; background: #0B1220; }
  #map { position: absolute; inset: 0; }
  .ac { width: 60px; height: 60px; filter: drop-shadow(0 3px 4px rgba(0,0,0,.6)); }
  .ac.g { width: 44px; height: 44px; }
  .lbl { color: #FFC861; font: 800 15px -apple-system, Roboto, sans-serif; text-shadow: 0 1px 3px #000, 0 0 2px #000; }
  .mk { display: flex; align-items: center; gap: 6px; }
  .mk i { width: 12px; height: 12px; border-radius: 8px; border: 3px solid #FFC861; background: #0B1220; }
  .mk span { color: #FFC861; font: 800 13px -apple-system, Roboto, sans-serif; text-shadow: 0 1px 3px #000; }
  .attr { position: absolute; right: 6px; bottom: 3px; color: rgba(255,255,255,.75); font: 9px -apple-system, Roboto, sans-serif; text-shadow: 0 0 2px #000; }
</style>
</head><body>
<div id="map"></div>
<div class="attr">Imagery &copy; Esri, Maxar, Earthstar Geographics &middot; Terrain: Mapzen, AWS</div>
<script>
(function () {
  function send(m) {
    try {
      var s = JSON.stringify(m);
      if (window.ReactNativeWebView) window.ReactNativeWebView.postMessage(s);
      else if (window.parent && window.parent !== window) window.parent.postMessage(s, '*');
    } catch (e) {}
  }


  var map = null, loaded = false, pending = null;
  var st = null;            // current card geometry
  var target = 0, shown = 0, camB = null, raf = 0;
  var markers = [];
  var EMPTY = { type: 'FeatureCollection', features: [] };
  // a script error before the map is up means no 3D on this device
  window.onerror = function (msg) { if (!loaded) send({ t: 'fail', e: String(msg) }); };

  function start() {
    if (!window.maplibregl) { send({ t: 'fail', e: 'maplibre not loaded' }); return; }
    try {
      map = new maplibregl.Map({
        container: 'map', interactive: false, attributionControl: false, fadeDuration: 0,
        pixelRatio: Math.min(window.devicePixelRatio || 1, 2), maxPitch: 80,
        center: [-98, 39], zoom: 3,
        style: {
          version: 8,
          sources: {
            sat: { type: 'raster', tileSize: 256, maxzoom: 18,
              tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'] },
            dem: { type: 'raster-dem', tileSize: 256, maxzoom: 14, encoding: 'terrarium',
              tiles: ['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'] },
            all: { type: 'geojson', data: EMPTY },
            flown: { type: 'geojson', data: EMPTY }
          },
          sky: { 'sky-color': '#7FA7D9', 'horizon-color': '#C9D8EA', 'fog-color': '#BFD0E4',
            'sky-horizon-blend': 0.6, 'horizon-fog-blend': 0.5, 'fog-ground-blend': 0.75 },
          terrain: { source: 'dem', exaggeration: 1.3 },
          layers: [
            { id: 'sat', type: 'raster', source: 'sat', paint: { 'raster-contrast': 0.06 } },
            { id: 'all-glow', type: 'line', source: 'all', layout: { 'line-cap': 'round', 'line-join': 'round' },
              paint: { 'line-color': '#2D8CFF', 'line-width': 12, 'line-opacity': 0.22, 'line-blur': 5 } },
            { id: 'all', type: 'line', source: 'all', layout: { 'line-cap': 'round', 'line-join': 'round' },
              paint: { 'line-color': '#7DBBFF', 'line-width': 3, 'line-opacity': 0.55 } },
            { id: 'flown-glow', type: 'line', source: 'flown', layout: { 'line-cap': 'round', 'line-join': 'round' },
              paint: { 'line-color': '#2D8CFF', 'line-width': 16, 'line-opacity': 0.35, 'line-blur': 6 } },
            { id: 'flown', type: 'line', source: 'flown', layout: { 'line-cap': 'round', 'line-join': 'round' },
              paint: { 'line-color': '#4FA3FF', 'line-width': 5 } }
          ]
        }
      });
    } catch (e) { send({ t: 'fail', e: String(e) }); return; }
    map.on('error', function () {});   // missing tiles are not fatal
    // 'style.load' (not 'load', which waits for every tile) is enough to add the route
    map.once('style.load', function () {
      loaded = true;
      send({ t: 'ready' });
      if (pending) { setCard(pending); pending = null; }
    });
  }

  // ---- geometry helpers (local metres around the first point) ----
  function prep(m) {
    var path = m.path || [];
    if (path.length < 2) return null;
    var lat0 = path[0][0], k = Math.cos(lat0 * Math.PI / 180) * 111320;
    var xy = path.map(function (p) { return [(p[1] - path[0][1]) * k, (p[0] - lat0) * 110540]; });
    var cum = [0];
    for (var i = 1; i < xy.length; i++) cum.push(cum[i - 1] + Math.hypot(xy[i][0] - xy[i - 1][0], xy[i][1] - xy[i - 1][1]));
    function at(fi) {
      var i = Math.max(0, Math.min(xy.length - 2, Math.floor(fi)));
      var t = Math.max(0, Math.min(1, fi - i));
      return cum[i] + (cum[i + 1] - cum[i]) * t;
    }
    var ac = m.ac || [0, path.length - 1];
    var d0 = at(ac[0]), d1 = Math.max(at(ac[1]), d0 + 1);
    var xs = xy.map(function (p) { return p[0]; }), ys = xy.map(function (p) { return p[1]; });
    var L = Math.max(Math.max.apply(null, xs) - Math.min.apply(null, xs), Math.max.apply(null, ys) - Math.min.apply(null, ys), 1);
    var ground = m.focus === 'ground';
    var zoom = ground ? 15.9 - Math.log2(Math.max(L, 500) / 1000) : 13.7 - Math.log2(Math.max(L, 1500) / 4000);
    zoom = ground ? Math.max(15, Math.min(16.8, zoom)) : Math.max(12.6, Math.min(14.6, zoom));
    return { path: path, xy: xy, cum: cum, d0: d0, d1: d1, k: k, lat0: lat0, lon0: path[0][1],
      zoom: zoom, pitch: ground ? 62 : 68, ground: ground };
  }
  function posAt(g, d) {
    var i = 0;
    while (i < g.cum.length - 2 && g.cum[i + 1] < d) i++;
    var seg = g.cum[i + 1] - g.cum[i], t = seg ? Math.max(0, Math.min(1, (d - g.cum[i]) / seg)) : 0;
    var a = g.xy[i], b = g.xy[i + 1];
    var x = a[0] + (b[0] - a[0]) * t, y = a[1] + (b[1] - a[1]) * t;
    var hdg = Math.atan2(b[0] - a[0], b[1] - a[1]) * 180 / Math.PI;
    return { x: x, y: y, i: i, hdg: hdg };
  }
  function ll(g, x, y) { return [g.lon0 + x / g.k, g.lat0 + y / 110540]; }
  function lineTo(g, d) {
    var out = [], p0 = posAt(g, g.d0), p1 = posAt(g, d);
    out.push(ll(g, p0.x, p0.y));
    for (var i = p0.i + 1; i <= p1.i; i++) out.push(ll(g, g.xy[i][0], g.xy[i][1]));
    out.push(ll(g, p1.x, p1.y));
    return out;
  }
  function angDiff(a, b) { return ((b - a + 540) % 360) - 180; }

  function setCard(msg) {
    if (!loaded) { pending = msg; return; }
    var g = prep(msg.map || {});
    markers.forEach(function (mk) { mk.remove(); }); markers = [];
    st = g; target = 0; shown = 0; camB = null;
    if (!g) {
      map.getSource('all').setData(EMPTY); map.getSource('flown').setData(EMPTY);
      return;
    }
    map.getSource('all').setData({ type: 'Feature', properties: {}, geometry: { type: 'LineString',
      coordinates: g.path.map(function (p) { return [p[1], p[0]]; }) } });
    (msg.map.thresholds || []).forEach(function (t) {
      if (t.ref !== msg.map.runway) return;
      var el = document.createElement('div'); el.className = 'lbl'; el.textContent = t.ref;
      markers.push(new maplibregl.Marker({ element: el }).setLngLat([t.lon, t.lat]).addTo(map));
    });
    var mk = msg.map.mark;
    if (mk && g.path[mk.index]) {
      var el2 = document.createElement('div'); el2.className = 'mk';
      el2.innerHTML = '<i></i><span></span>'; el2.lastChild.textContent = mk.label;
      markers.push(new maplibregl.Marker({ element: el2, anchor: 'left' }).setLngLat([g.path[mk.index][1], g.path[mk.index][0]]).addTo(map));
    }
    var ac = document.createElement('div');
    ac.innerHTML = '<svg class="ac' + (g.ground ? ' g' : '') + '" viewBox="0 0 24 24"><path d="M12 2c.8 0 1.3.7 1.3 1.6V9l7.7 4.4v2l-7.7-2.3v4.6l2.2 1.7V21L12 20l-3.5 1v-1.6l2.2-1.7v-4.6L3 15.4v-2L10.7 9V3.6C10.7 2.7 11.2 2 12 2z" fill="#fff" stroke="#0B1220" stroke-width=".6"/></svg>';
    g.acMarker = new maplibregl.Marker({ element: ac, rotationAlignment: 'map', pitchAlignment: 'map' })
      .setLngLat(g.path[0].slice().reverse()).addTo(map);
    markers.push(g.acMarker);
    frame(true);
    var mine = g;
    // the route needs MapLibre's web workers; if they never answer, the flat map takes over
    setTimeout(function () {
      if (st === mine && !map.querySourceFeatures('all').length && !map.isSourceLoaded('all')) send({ t: 'fail', e: 'route layer did not load' });
    }, 15000);
  }

  function frame(force) {
    raf = 0;
    if (!st) return;
    var g = st;
    var dp = target - shown;
    shown = Math.abs(dp) < 0.002 ? target : shown + dp * 0.18;
    var d = g.d0 + (g.d1 - g.d0) * shown;
    var p = posAt(g, Math.min(d, g.d1 - 0.01));
    if (camB === null) camB = p.hdg;
    var db = angDiff(camB, p.hdg);
    camB = Math.abs(db) < 0.1 ? p.hdg : camB + db * 0.08;
    var here = ll(g, p.x, p.y);
    g.acMarker.setLngLat(here).setRotation(p.hdg);
    // camera behind the aircraft; the top padding puts the aircraft in the lower part of the view
    var h = map.getContainer().clientHeight || 300;
    map.jumpTo({ center: here, bearing: camB, zoom: g.zoom, pitch: g.pitch,
      padding: { top: Math.round(h * 0.42), bottom: 0, left: 0, right: 0 } });
    map.getSource('flown').setData({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: lineTo(g, d) } });
    if (force || shown !== target || Math.abs(db) >= 0.1) raf = requestAnimationFrame(function () { frame(false); });
  }

  function handle(m) {
    if (typeof m === 'string') { try { m = JSON.parse(m); } catch (e) { return; } }
    if (!m || !m.t) return;
    if (m.t === 'card') setCard(m);
    else if (m.t === 'p' && st) {
      target = Math.max(0, Math.min(1, +m.p || 0));
      if (target < shown - 0.05) shown = target;   // restart (replay)
      if (!raf) raf = requestAnimationFrame(function () { frame(false); });
    }
  }
  window.__rb = handle;
  window.addEventListener('message', function (e) { handle(e.data); });
  document.addEventListener('message', function (e) { handle(e.data); });

  // MapLibre from a CDN, with a second CDN if the first one is unreachable
  function load(srcs) {
    var s = document.createElement('script');
    s.src = srcs[0] + '/maplibre-gl.js';
    s.onload = start;
    s.onerror = function () {
      if (srcs.length > 1) {
        var css = document.createElement('link'); css.rel = 'stylesheet'; css.href = srcs[1] + '/maplibre-gl.css';
        document.head.appendChild(css);
        load(srcs.slice(1));
      } else send({ t: 'fail', e: 'maplibre download failed' });
    };
    document.head.appendChild(s);
  }
  load(['${MAPLIBRE}', '${MAPLIBRE_ALT}']);
})();
</script>
</body></html>`;
