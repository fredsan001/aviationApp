import React, { useRef, useState, useMemo } from 'react';
import { View, Text, StyleSheet, Image, PanResponder, TouchableOpacity } from 'react-native';
import Ionicons from '@react-native-vector-icons/ionicons';

const C = { traffic: '#E040FB', atc: '#2196F3', pilot: '#00BCD4', red: '#F44336', text: '#E8EEF5', dim: '#8A99AD', panel: 'rgba(10,14,20,0.82)' };
const TILE = 256;
const ARCGIS = 'https://tiles.arcgis.com/tiles/ssFJjBXIUyZDrSYZ/arcgis/rest/services';
const MINZ = 8, MAXZ = 17, TILE_MAXZ = 12; // FAA tile service has no tiles above z12

const lon2x = (lon: number, z: number) => (lon + 180) / 360 * Math.pow(2, z);
const lat2y = (lat: number, z: number) => {
  const r = (lat * Math.PI) / 180;
  return (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * Math.pow(2, z);
};
const x2lon = (xpx: number, z: number) => (xpx / TILE) / Math.pow(2, z) * 360 - 180;
const y2lat = (ypx: number, z: number) => {
  const n = Math.PI * (1 - 2 * ((ypx / TILE) / Math.pow(2, z)));
  return (Math.atan(Math.sinh(n)) * 180) / Math.PI;
};

interface LL { lat: number; lon: number }
export interface CloseChart {
  uri: string;
  label: string;
  minZoom: number;
  approx?: boolean;
  bounds: { north: number; south: number; west: number; east: number };
}
export interface ChartLayer {
  uri: string;
  kind?: string;
  label: string;
  bounds: { north: number; south: number; west: number; east: number };
  min_zoom: number;
  max_zoom: number;
}
interface Props {
  layers?: ChartLayer[];
  aircraft: { lat: number; lon: number; hdg: number };
  traffic?: { lat: number; lon: number; hdg?: number; label?: string; hot?: boolean }[];
  runways?: { lat1: number; lon1: number; lat2: number; lon2: number }[];
  trail?: LL[];
  initialCenter: LL;
  initialZoom?: number;
  closeChart?: CloseChart | null;
}

export default function ChartMap({ layers = [], aircraft, traffic = [], runways = [], trail = [], initialCenter, initialZoom = 12, closeChart }: Props) {
  const [size, setSize] = useState({ w: 320, h: 420 });
  const [view, setView] = useState<LL>(initialCenter);
  const [zoom, setZoom] = useState(initialZoom);
  const [follow, setFollow] = useState(true);
  const last = useRef<{ x: number; y: number; dist: number | null }>({ x: 0, y: 0, dist: null });
  // Latest values for the (once-created) pan responder
  const live = useRef({ zoom, follow, aircraft });
  live.current = { zoom, follow, aircraft };

  // Follow aircraft
  const viewLat = follow ? aircraft.lat : view.lat;
  const viewLon = follow ? aircraft.lon : view.lon;

  const tileZ = Math.max(MINZ, Math.min(TILE_MAXZ, Math.round(zoom)));
  const service = tileZ <= 9 ? 'VFR_Sectional' : 'VFR_Terminal';
  const showChart = !!closeChart && zoom >= closeChart.minZoom - 0.25;
  const inView = (b: ChartLayer['bounds']) => viewLat <= b.north && viewLat >= b.south && viewLon >= b.west && viewLon <= b.east;
  // Offline FAA images (saved on the phone) for the current zoom; sharper ones stack on top
  // (the aerial photo lies under the official airport diagram: not drawn while the diagram is shown, it would only
  // cost memory - a big decoded image is what makes a phone close the app)
  const activeLayers = layers.filter((l) => zoom >= l.min_zoom && zoom < l.max_zoom && !(showChart && l.kind === 'aerial'));
  const topLayer = [...activeLayers].reverse().find((l) => inView(l.bounds));
  const label = showChart
    ? `${closeChart!.label}${closeChart!.approx ? ' · alineación aprox.' : ''}`
    : topLayer ? topLayer.label : tileZ <= 9 ? 'Seccional' : 'Terminal (TAC)';
  const s = Math.pow(2, zoom - tileZ);

  const cx = lon2x(viewLon, tileZ) * TILE;
  const cy = lat2y(viewLat, tileZ) * TILE;
  const sx = (worldX: number) => (worldX - cx) * s + size.w / 2;
  const sy = (worldY: number) => (worldY - cy) * s + size.h / 2;
  const geoToScreen = (lat: number, lon: number) => ({ x: sx(lon2x(lon, tileZ) * TILE), y: sy(lat2y(lat, tileZ) * TILE) });

  const pan = useRef(
    PanResponder.create({
      onStartShouldSetPanResponder: () => true,
      onMoveShouldSetPanResponder: () => true,
      // Keep the gesture: dragging the map must never hand over to navigation (swipe back)
      onPanResponderTerminationRequest: () => false,
      onShouldBlockNativeResponder: () => true,
      onPanResponderGrant: (e) => {
        const t = e.nativeEvent.touches;
        last.current = { x: t[0].pageX, y: t[0].pageY, dist: null };
      },
      onPanResponderMove: (e) => {
        const t = e.nativeEvent.touches;
        if (t.length >= 2) {
          const d = Math.hypot(t[0].pageX - t[1].pageX, t[0].pageY - t[1].pageY);
          if (last.current.dist != null && last.current.dist > 0) {
            const factor = d / last.current.dist;
            setZoom((z) => Math.max(MINZ, Math.min(MAXZ, z + Math.log2(factor))));
          }
          last.current.dist = d;
        } else {
          const ddx = t[0].pageX - last.current.x;
          const ddy = t[0].pageY - last.current.y;
          last.current = { x: t[0].pageX, y: t[0].pageY, dist: null };
          if (Math.abs(ddx) + Math.abs(ddy) < 1) return;
          const { zoom: zz, follow: fol, aircraft: acr } = live.current;
          live.current.follow = false;
          setFollow(false);
          setView((v) => {
            const z = Math.max(MINZ, Math.min(TILE_MAXZ, Math.round(zz)));
            const sc = Math.pow(2, zz - z);
            const ccx = lon2x(fol ? acr.lon : v.lon, z) * TILE - ddx / sc;
            const ccy = lat2y(fol ? acr.lat : v.lat, z) * TILE - ddy / sc;
            return { lat: y2lat(ccy, z), lon: x2lon(ccx, z) };
          });
        }
      },
      onPanResponderRelease: () => { last.current.dist = null; },
    })
  ).current;

  const tiles = useMemo(() => {
    const out: { key: string; uri: string; left: number; top: number; sz: number }[] = [];
    const n = Math.pow(2, tileZ);
    const sz = TILE * s;
    const ctx = Math.floor(cx / TILE), cty = Math.floor(cy / TILE);
    const spanX = Math.ceil(size.w / sz / 2) + 1;
    const spanY = Math.ceil(size.h / sz / 2) + 1;
    for (let tx = ctx - spanX; tx <= ctx + spanX; tx++) {
      for (let ty = cty - spanY; ty <= cty + spanY; ty++) {
        if (tx < 0 || ty < 0 || tx >= n || ty >= n) continue;
        out.push({
          key: `${service}/${tileZ}/${tx}/${ty}`,
          uri: `${ARCGIS}/${service}/MapServer/tile/${tileZ}/${ty}/${tx}`,
          left: sx(tx * TILE), top: sy(ty * TILE), sz,
        });
      }
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tileZ, service, s, cx, cy, size.w, size.h]);

  const ac = geoToScreen(aircraft.lat, aircraft.lon);
  const chartRect = showChart ? (() => {
    const nw = geoToScreen(closeChart!.bounds.north, closeChart!.bounds.west);
    const se = geoToScreen(closeChart!.bounds.south, closeChart!.bounds.east);
    return { left: nw.x, top: nw.y, width: se.x - nw.x, height: se.y - nw.y };
  })() : null;

  return (
    <View style={styles.wrap} onLayout={(e) => setSize({ w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height })} {...pan.panHandlers}>
      {/* Tiles */}
      {tiles.map((t) => (
        <Image key={t.key} source={{ uri: t.uri }} style={{ position: 'absolute', left: t.left, top: t.top, width: t.sz, height: t.sz }} />
      ))}

      {/* Offline FAA chart images */}
      {activeLayers.map((l) => {
        const nw = geoToScreen(l.bounds.north, l.bounds.west);
        const se = geoToScreen(l.bounds.south, l.bounds.east);
        if (se.x < 0 || se.y < 0 || nw.x > size.w || nw.y > size.h) return null;
        return <Image key={l.uri} testID="atc-layer-chart" source={{ uri: l.uri }} resizeMode="stretch" fadeDuration={0}
          style={{ position: 'absolute', left: nw.x, top: nw.y, width: se.x - nw.x, height: se.y - nw.y }} />;
      })}

      {/* Official FAA chart (airport diagram / approach) at close zoom */}
      {chartRect && (
        <Image testID="atc-close-chart" source={{ uri: closeChart!.uri }} resizeMode="stretch"
          style={{ position: 'absolute', ...chartRect, backgroundColor: '#fff' }} />
      )}

      {/* Schematic runway overlay (close zoom, only when no official chart) */}
      {!showChart && tileZ >= 13 && runways.map((r, i) => {
        const a = geoToScreen(r.lat1, r.lon1), b = geoToScreen(r.lat2, r.lon2);
        const len = Math.hypot(b.x - a.x, b.y - a.y);
        const ang = (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI;
        return (
          <View key={i} style={{ position: 'absolute', left: a.x, top: a.y - 4, width: len, height: 8, backgroundColor: '#2A2A2A', borderColor: '#fff', borderWidth: 1, transform: [{ translateX: 0 }, { rotate: `${ang}deg` }], transformOrigin: 'left center' as any }} />
        );
      })}

      {/* Trail */}
      {trail.map((p, i) => {
        const q = geoToScreen(p.lat, p.lon);
        return <View key={i} style={[styles.trailDot, { left: q.x - 2, top: q.y - 2, opacity: 0.2 + (0.6 * i) / Math.max(1, trail.length) }]} />;
      })}

      {/* Traffic */}
      {traffic.map((p, i) => {
        const q = geoToScreen(p.lat, p.lon);
        return (
          <View key={p.label || i} testID="atc-traffic-ac" style={{ position: 'absolute', left: q.x - 12, top: q.y - 12, flexDirection: 'row', alignItems: 'center' }}>
            <View style={[styles.trafficIcon, p.hot && styles.trafficHot, { transform: [{ rotate: `${(p.hdg || 0) - 90}deg` }] }]}>
              <Ionicons name="airplane" size={18} color={p.hot ? '#FFEB3B' : C.traffic} />
            </View>
            {!!p.label && <Text style={[styles.trafficLabel, p.hot && { color: '#FFEB3B' }]}>{p.label}</Text>}
          </View>
        );
      })}

      {/* Own aircraft */}
      {/* Ionicons "airplane" glyph points east (090°), so rotate by heading - 90 */}
      <View testID="atc-own-aircraft" style={[styles.ownAc, { left: ac.x - 16, top: ac.y - 16, transform: [{ rotate: `${(aircraft.hdg || 0) - 90}deg` }] }]}>
        <Ionicons name="airplane" size={26} color={showChart ? '#0077CC' : C.pilot} />
      </View>

      {/* Chart label */}
      <View style={styles.chartBadge}>
        <Ionicons name="map" size={12} color={C.atc} />
        <Text testID="atc-chart-label" style={styles.chartBadgeText} numberOfLines={1}>{label}</Text>
      </View>
      {/* Training notice */}
      <View style={styles.trainBadge}><Text style={styles.trainText} numberOfLines={1}>SOLO ENTRENAMIENTO · no para navegación real</Text></View>

      {/* Zoom + center controls */}
      <View style={styles.zoomCol}>
        <TouchableOpacity testID="atc-zoom-in" style={styles.ctrlBtn} onPress={() => setZoom((z) => Math.min(MAXZ, z + 1))}><Ionicons name="add" size={22} color={C.text} /></TouchableOpacity>
        <TouchableOpacity testID="atc-zoom-out" style={styles.ctrlBtn} onPress={() => setZoom((z) => Math.max(MINZ, z - 1))}><Ionicons name="remove" size={22} color={C.text} /></TouchableOpacity>
      </View>
      <TouchableOpacity testID="atc-center-btn" style={[styles.centerBtn, follow && styles.centerBtnOn]} onPress={() => { setFollow(true); }}>
        <Ionicons name="locate" size={20} color={follow ? '#fff' : C.text} />
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { flex: 1, backgroundColor: '#0b1016', overflow: 'hidden' },
  ownAc: { position: 'absolute', width: 32, height: 32, alignItems: 'center', justifyContent: 'center' },
  trailDot: { position: 'absolute', width: 4, height: 4, borderRadius: 2, backgroundColor: C.pilot },
  trafficIcon: { width: 24, height: 24, alignItems: 'center', justifyContent: 'center', borderRadius: 12 },
  trafficHot: { backgroundColor: 'rgba(255,235,59,0.25)' },
  trafficLabel: { color: C.traffic, fontSize: 10, fontWeight: '800', backgroundColor: 'rgba(10,14,20,0.75)', paddingHorizontal: 3, borderRadius: 3, marginLeft: 1 },
  chartBadge: { position: 'absolute', top: 8, left: 8, maxWidth: '78%', flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: C.panel, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6 },
  chartBadgeText: { color: C.text, fontSize: 11, fontWeight: '700', flexShrink: 1 },
  trainBadge: { position: 'absolute', top: 36, left: 8, maxWidth: '78%', backgroundColor: 'rgba(10,14,20,0.9)', borderLeftWidth: 3, borderLeftColor: '#FF9800', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6 },
  trainText: { color: '#FFB74D', fontSize: 10, fontWeight: '700' },
  zoomCol: { position: 'absolute', top: 8, right: 8, gap: 6 },
  ctrlBtn: { width: 44, height: 44, borderRadius: 8, backgroundColor: C.panel, alignItems: 'center', justifyContent: 'center' },
  centerBtn: { position: 'absolute', bottom: 12, right: 10, width: 44, height: 44, borderRadius: 22, backgroundColor: C.panel, alignItems: 'center', justifyContent: 'center' },
  centerBtnOn: { backgroundColor: C.atc },
});
