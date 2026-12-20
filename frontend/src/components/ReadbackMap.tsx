import React, { useMemo, useState } from 'react';
import { View, Text, Image, Animated, StyleSheet, LayoutChangeEvent } from 'react-native';
import Ionicons from '@react-native-vector-icons/ionicons';
import { apiService } from '../utils/api';

export interface ReadbackMapData {
  chart: string | null;
  bounds: { north: number; south: number; west: number; east: number } | null;
  path: [number, number][];
  ac: [number, number];
  focus: 'ground' | 'air';
  runway: string;
  thresholds: { ref: string; lat: number; lon: number }[];
  mark: { index: number; label: string } | null;
}

interface Props {
  map: ReadbackMapData;
  icao: string;
  /** 0..1 while the controller talks; drives the aircraft and the route drawing */
  progress: Animated.Value;
  height: number;
  tilt?: number;
}

const BLUE = '#4FA3FF';
const my = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));

/**
 * Aerial view of the airport, tilted like a 3D flyover, with the route the
 * instruction refers to. Drawn with plain Views (no SVG dependency).
 */
export default function ReadbackMap({ map, icao, progress, height, tilt = 46 }: Props) {
  const [width, setWidth] = useState(360);
  const onLayout = (e: LayoutChangeEvent) => setWidth(e.nativeEvent.layout.width);

  const g = useMemo(() => {
    const b = map.bounds;
    if (!b || map.path.length < 2) return null;
    const aspect = ((b.east - b.west) * Math.PI) / 180 / (my(b.north) - my(b.south)); // image width / height
    const nx = (lon: number) => (lon - b.west) / (b.east - b.west);
    const ny = (lat: number) => (my(b.north) - my(lat)) / (my(b.north) - my(b.south));
    const pts = map.path.map(([la, lo]) => ({ x: nx(lo), y: ny(la) }));

    // Fit the route (with a margin) in the view; the tilt squeezes the height, so allow more of it
    let x0 = Math.min(...pts.map((p) => p.x)), x1 = Math.max(...pts.map((p) => p.x));
    let y0 = Math.min(...pts.map((p) => p.y)), y1 = Math.max(...pts.map((p) => p.y));
    const minW = map.focus === 'ground' ? 0.16 : 0.3;
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    const bw = Math.max(x1 - x0, minW) * 1.35;
    const bh = Math.max(y1 - y0, (minW * aspect) * 0.6) * 1.35;
    const IW = Math.min(width / bw, (height * 1.5) / (bh / aspect), 3200);
    const IH = IW / aspect;
    const ox = width / 2 - cx * IW;
    const oy = height / 2 - cy * IH;
    const P = pts.map((p) => ({ x: ox + p.x * IW, y: oy + p.y * IH }));

    // Segment geometry and cumulative distance
    const segs = P.slice(1).map((q, i) => {
      const p = P[i];
      const dx = q.x - p.x, dy = q.y - p.y;
      return { p, q, len: Math.hypot(dx, dy), ang: Math.atan2(dy, dx) };
    });
    const cum = [0];
    segs.forEach((s) => cum.push(cum[cum.length - 1] + s.len));
    const at = (fi: number) => {
      const i = Math.max(0, Math.min(segs.length - 1, Math.floor(fi)));
      return cum[i] + segs[i].len * Math.max(0, Math.min(1, fi - i));
    };
    const d0 = at(map.ac[0]), d1 = Math.max(at(map.ac[1]), d0 + 0.001);

    // Aircraft keyframes between d0 and d1 (fractions of the animation)
    const kf: { f: number; x: number; y: number; a: number }[] = [];
    const posAt = (d: number) => {
      let i = segs.findIndex((s, k) => cum[k + 1] >= d);
      if (i < 0) i = segs.length - 1;
      const s = segs[i], t = s.len ? (d - cum[i]) / s.len : 0;
      return { x: s.p.x + (s.q.x - s.p.x) * t, y: s.p.y + (s.q.y - s.p.y) * t, a: s.ang };
    };
    const push = (d: number) => {
      const f = (d - d0) / (d1 - d0);
      const last = kf[kf.length - 1];
      const p = posAt(d);
      if (last && f <= last.f) return;
      kf.push({ f, ...p });
    };
    push(d0);
    cum.forEach((c, k) => {
      if (c > d0 && c < d1) {
        const before = posAt(c - 0.01);
        const lastF = (c - 0.01 - d0) / (d1 - d0);
        if (!kf.length || lastF > kf[kf.length - 1].f) kf.push({ f: lastF, ...before });
        push(c + 0.01);
      }
    });
    push(d1);
    if (kf.length === 1) kf.push({ ...kf[0], f: 1 });
    kf[kf.length - 1].f = 1;

    // Which segments get drawn bright as the aircraft flies them
    const reveal = segs.map((s, i) => {
      const a = cum[i], z = cum[i + 1];
      if (z <= d0 || a >= d1) return null;
      return [Math.max(0, (a - d0) / (d1 - d0)), Math.min(1, (z - d0) / (d1 - d0))] as [number, number];
    });

    const labels = map.thresholds.map((t) => ({ ...t, x: ox + nx(t.lon) * IW, y: oy + ny(t.lat) * IH }));
    return { IW, IH, ox, oy, segs, kf, reveal, labels, P };
  }, [map, width, height]);

  if (!g) {
    return <View style={[styles.box, { height }]} onLayout={onLayout} />;
  }

  const inputRange = g.kf.map((k) => k.f);
  const tx = progress.interpolate({ inputRange, outputRange: g.kf.map((k) => k.x - 14), extrapolate: 'clamp' });
  const ty = progress.interpolate({ inputRange, outputRange: g.kf.map((k) => k.y - 14), extrapolate: 'clamp' });
  // airplane icon points up (north); screen angle 0 = east
  const rot = progress.interpolate({ inputRange, outputRange: g.kf.map((k) => `${(k.a * 180) / Math.PI + 90}deg`), extrapolate: 'clamp' });
  const mark = map.mark && g.P[map.mark.index];

  return (
    <View style={[styles.box, { height }]} onLayout={onLayout}>
      <View style={[StyleSheet.absoluteFill, { transform: [{ perspective: 900 }, { rotateX: `${tilt}deg` }, { scale: 1.18 }] }]}>
        {!!map.chart && (
          <Image
            source={{ uri: apiService.atcTrainerChartUrl(map.chart) }}
            style={{ position: 'absolute', left: g.ox, top: g.oy, width: g.IW, height: g.IH }}
            resizeMode="stretch"
          />
        )}
        <View style={[StyleSheet.absoluteFill, { backgroundColor: 'rgba(8,14,26,0.18)' }]} />

        {/* route: faint full path, then the part flown while Tower talks */}
        {g.segs.map((s, i) => (
          <Seg key={`g${i}`} s={s} w={9} color="rgba(79,163,255,0.22)" />
        ))}
        {g.segs.map((s, i) => (
          <Seg key={`f${i}`} s={s} w={3} color="rgba(79,163,255,0.55)" />
        ))}
        {g.segs.map((s, i) => {
          const r = g.reveal[i];
          if (!r) return null;
          const opacity = progress.interpolate({ inputRange: [r[0], Math.max(r[1], r[0] + 0.0001)], outputRange: [0, 1], extrapolate: 'clamp' });
          return <Seg key={`b${i}`} s={s} w={5} color={BLUE} opacity={opacity} />;
        })}

        {g.labels.map((t) => (
          <Text
            key={t.ref}
            style={[styles.rwy, { left: t.x - 20, top: t.y - 9 }, t.ref === map.runway && styles.rwyActive]}
          >
            {t.ref}
          </Text>
        ))}

        {!!mark && (
          <View style={[styles.mark, { left: mark.x - 8, top: mark.y - 8 }]}>
            <Text style={styles.markText}>{map.mark!.label}</Text>
          </View>
        )}

        <Animated.View style={[styles.ac, { transform: [{ translateX: tx }, { translateY: ty }, { rotate: rot }] }]}>
          <Ionicons name="airplane" size={28} color="#fff" style={{ transform: [{ rotate: '-90deg' }] }} />
        </Animated.View>
      </View>

      <View style={styles.chip}><Text style={styles.chipText}>{icao}</Text></View>
      <View pointerEvents="none" style={styles.fade} />
    </View>
  );
}

function Seg({ s, w, color, opacity }: { s: { p: { x: number; y: number }; len: number; ang: number; q: { x: number; y: number } }; w: number; color: string; opacity?: any }) {
  const mx = (s.p.x + s.q.x) / 2, my2 = (s.p.y + s.q.y) / 2;
  const Comp: any = opacity ? Animated.View : View;
  return (
    <Comp
      style={{
        position: 'absolute',
        left: mx - (s.len + w) / 2,
        top: my2 - w / 2,
        width: s.len + w,
        height: w,
        borderRadius: w / 2,
        backgroundColor: color,
        opacity: opacity ?? 1,
        transform: [{ rotate: `${s.ang}rad` }],
      }}
    />
  );
}

const styles = StyleSheet.create({
  box: { overflow: 'hidden', backgroundColor: '#1B2620' },
  rwy: {
    position: 'absolute', width: 40, textAlign: 'center', color: '#FFE58A', fontSize: 12, fontWeight: '800',
    textShadowColor: 'rgba(0,0,0,0.9)', textShadowRadius: 3, textShadowOffset: { width: 0, height: 1 },
  },
  rwyActive: { color: '#FFC861', fontSize: 15 },
  mark: { position: 'absolute', width: 16, height: 16, borderRadius: 8, borderWidth: 3, borderColor: '#FFC861', backgroundColor: '#0B1220' },
  markText: {
    position: 'absolute', left: 18, top: -3, width: 90, color: '#FFC861', fontSize: 13, fontWeight: '800',
    textShadowColor: 'rgba(0,0,0,0.9)', textShadowRadius: 3,
  },
  ac: { position: 'absolute', left: 0, top: 0, width: 28, height: 28, alignItems: 'center', justifyContent: 'center' },
  chip: {
    position: 'absolute', left: 12, top: 10, paddingHorizontal: 9, paddingVertical: 4, borderRadius: 8,
    backgroundColor: 'rgba(11,18,32,0.85)',
  },
  chipText: { color: '#fff', fontSize: 12, fontWeight: '700' },
  fade: { position: 'absolute', left: 0, right: 0, bottom: 0, height: 56, backgroundColor: 'rgba(11,18,32,0.0)' },
});
