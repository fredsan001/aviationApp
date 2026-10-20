import React, { useRef, useState, useMemo } from 'react';
import { View, Text, StyleSheet, Image, PanResponder, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

const C = { atc: '#2196F3', pilot: '#00BCD4', red: '#F44336', text: '#E8EEF5', dim: '#8A99AD', panel: 'rgba(10,14,20,0.82)' };
const TILE = 256;
const ARCGIS = 'https://tiles.arcgis.com/tiles/ssFJjBXIUyZDrSYZ/arcgis/rest/services';
const MINZ = 8, MAXZ = 15;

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
interface Props {
  aircraft: { lat: number; lon: number; hdg: number };
  traffic?: LL[];
  runways?: { lat1: number; lon1: number; lat2: number; lon2: number }[];
  trail?: LL[];
  initialCenter: LL;
  initialZoom?: number;
}

export default function ChartMap({ aircraft, traffic = [], runways = [], trail = [], initialCenter, initialZoom = 9 }: Props) {
  const [size, setSize] = useState({ w: 320, h: 420 });
  const [view, setView] = useState<LL>(initialCenter);
  const [zoom, setZoom] = useState(initialZoom);
  const [follow, setFollow] = useState(true);
  const last = useRef<{ x: number; y: number; dist: number | null }>({ x: 0, y: 0, dist: null });

  // Follow aircraft
  const viewLat = follow ? aircraft.lat : view.lat;
  const viewLon = follow ? aircraft.lon : view.lon;

  const tileZ = Math.max(MINZ, Math.min(MAXZ, Math.round(zoom)));
  const service = tileZ <= 9 ? 'VFR_Sectional' : 'VFR_Terminal';
  const label = tileZ <= 9 ? 'Seccional' : tileZ <= 12 ? 'Terminal (TAC)' : 'Diagrama';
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
          setFollow(false);
          setView((v) => {
            const z = Math.max(MINZ, Math.min(MAXZ, Math.round(zoom)));
            const sc = Math.pow(2, zoom - z);
            const ccx = lon2x(follow ? aircraft.lon : v.lon, z) * TILE - ddx / sc;
            const ccy = lat2y(follow ? aircraft.lat : v.lat, z) * TILE - ddy / sc;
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

  return (
    <View style={styles.wrap} onLayout={(e) => setSize({ w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height })} {...pan.panHandlers}>
      {/* Tiles */}
      {tiles.map((t) => (
        <Image key={t.key} source={{ uri: t.uri }} style={{ position: 'absolute', left: t.left, top: t.top, width: t.sz, height: t.sz }} />
      ))}

      {/* Runway diagram overlay (close zoom) */}
      {tileZ >= 13 && runways.map((r, i) => {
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
        return <View key={i} style={[styles.traffic, { left: q.x - 6, top: q.y - 6 }]} />;
      })}

      {/* Own aircraft */}
      <View style={{ position: 'absolute', left: ac.x - 14, top: ac.y - 14, width: 28, height: 28, alignItems: 'center', justifyContent: 'center' }}>
        <Ionicons name="airplane" size={24} color={C.pilot} style={{ transform: [{ rotate: `${aircraft.hdg}deg` }] }} />
      </View>

      {/* Chart label */}
      <View style={styles.chartBadge}>
        <Ionicons name="map" size={12} color={C.atc} />
        <Text style={styles.chartBadgeText}>{label}</Text>
      </View>
      {/* Training notice */}
      <View style={styles.trainBadge}><Text style={styles.trainText}>SOLO ENTRENAMIENTO — no para navegación real · FAA charts</Text></View>

      {/* Zoom + center controls */}
      <View style={styles.zoomCol}>
        <TouchableOpacity style={styles.ctrlBtn} onPress={() => setZoom((z) => Math.min(MAXZ, z + 1))}><Ionicons name="add" size={22} color={C.text} /></TouchableOpacity>
        <TouchableOpacity style={styles.ctrlBtn} onPress={() => setZoom((z) => Math.max(MINZ, z - 1))}><Ionicons name="remove" size={22} color={C.text} /></TouchableOpacity>
      </View>
      <TouchableOpacity style={[styles.centerBtn, follow && styles.centerBtnOn]} onPress={() => { setFollow(true); }}>
        <Ionicons name="locate" size={20} color={follow ? '#fff' : C.text} />
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { flex: 1, backgroundColor: '#0b1016', overflow: 'hidden' },
  trailDot: { position: 'absolute', width: 4, height: 4, borderRadius: 2, backgroundColor: C.pilot },
  traffic: { position: 'absolute', width: 12, height: 12, borderRadius: 6, backgroundColor: C.red, borderWidth: 1, borderColor: '#fff' },
  chartBadge: { position: 'absolute', top: 8, left: 8, flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: C.panel, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6 },
  chartBadgeText: { color: C.text, fontSize: 11, fontWeight: '700' },
  trainBadge: { position: 'absolute', bottom: 8, left: 8, right: 70, backgroundColor: 'rgba(255,152,0,0.14)', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6 },
  trainText: { color: '#FF9800', fontSize: 9, fontWeight: '600' },
  zoomCol: { position: 'absolute', top: 8, right: 8, gap: 6 },
  ctrlBtn: { width: 40, height: 40, borderRadius: 8, backgroundColor: C.panel, alignItems: 'center', justifyContent: 'center' },
  centerBtn: { position: 'absolute', bottom: 12, right: 10, width: 44, height: 44, borderRadius: 22, backgroundColor: C.panel, alignItems: 'center', justifyContent: 'center' },
  centerBtnOn: { backgroundColor: C.atc },
});
