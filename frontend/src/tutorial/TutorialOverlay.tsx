// Draws the tutorial over the student screens: dims everything except the highlighted elements and shows a card.
// It moves through the real screens; if an element cannot be shown the card appears centred, so it never gets stuck.
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Animated, BackHandler, Platform, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { router, usePathname } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { useAppStore } from '../store/appStore';
import { useTutorial } from './store';
import { ROUTINE } from './steps';
import { measureNode, measureScroller, measureTarget, Rect, scrollScreenBy } from './targets';

const HOME = '/student';
const PLAYER = '/student/player';
const TABS = [HOME, '/student/atc-live', '/student/practice', '/student/profile'];
const TAB_H = Platform.OS === 'ios' ? 88 : 65;      // same as (tabs)/_layout.tsx
const TAB_PAD = Platform.OS === 'ios' ? 28 : 8;
const DIM = 'rgba(4,7,13,0.82)';
const C = { card: '#16213A', line: '#34476B', amber: '#F5A524', ink: '#1A1204', text: '#FFFFFF', body: '#C9D5E8', muted: '#93A4BE', dot: '#3A4B6C' };
const GAP = 16;

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const same = (a: Rect[], b: Rect[]) =>
  a.length === b.length && a.every((r, i) => Math.abs(r.x - b[i].x) < 1 && Math.abs(r.y - b[i].y) < 1 && Math.abs(r.w - b[i].w) < 1 && Math.abs(r.h - b[i].h) < 1);

const Rich = ({ text }: { text: string }) => (
  <Text style={styles.body}>
    {text.split('**').map((t, i) => (i % 2 ? <Text key={i} style={styles.bold}>{t}</Text> : t))}
  </Text>
);

export default function TutorialOverlay() {
  const accessCode = useAppStore((s) => s.accessCode);
  const { kind, steps, index, demoVideoId, loadSeen, go, finish } = useTutorial();
  const step = kind ? steps[index] : undefined;
  const pathname = usePathname();
  const insets = useSafeAreaInsets();
  const rootRef = useRef<any>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [shown, setShown] = useState<{ id: string; rects: Rect[] } | null>(null);
  const [cardH, setCardH] = useState(220);
  const fade = useRef(new Animated.Value(0)).current;
  const pathRef = useRef(pathname);
  pathRef.current = pathname;

  useEffect(() => { loadSeen(accessCode); }, [accessCode, loadSeen]);

  // Without a video to open, the player steps are explained on the list
  const route = step?.route === PLAYER && !demoVideoId ? HOME : step?.route;
  const isTab = !!route && TABS.includes(route);
  const limit = isTab ? size.h - TAB_H : size.h - Math.max(insets.bottom, 8);

  // Elements of a step, relative to this overlay
  const readRects = useCallback(async (): Promise<Rect[]> => {
    if (!step?.targets || !size.w) return [];
    const root = await measureNode(rootRef.current);
    if (!root) return [];
    const screen = route || pathRef.current;
    const view = await measureScroller(screen);
    const out: Rect[] = [];
    for (const id of step.targets) {
      if (id.startsWith('tab:')) {
        const w = size.w / 4;
        out.push({ x: w * Number(id.slice(4)) + 4, y: size.h - TAB_H + 3, w: w - 8, h: TAB_H - TAB_PAD + 2 });
        continue;
      }
      const r = await measureTarget(id);
      if (!r) continue;
      const y1 = Math.max(r.y, view ? view.y : -Infinity);
      const y2 = Math.min(r.y + r.h, view ? view.y + view.h : Infinity);
      // Keep the real position (even outside the view) so that it can be scrolled to
      const visible = y2 - y1 > 12;
      out.push({ x: r.x - root.x, y: (visible ? y1 : r.y) - root.y, w: r.w, h: visible ? y2 - y1 : r.h });
    }
    if (step.union && out.length > 1) {
      const x = Math.min(...out.map((r) => r.x)); const y = Math.min(...out.map((r) => r.y));
      return [{ x, y, w: Math.max(...out.map((r) => r.x + r.w)) - x, h: Math.max(...out.map((r) => r.y + r.h)) - y }];
    }
    return out;
  }, [step, route, size.w, size.h]);

  // Go to the step's screen and wait for its elements to settle
  useEffect(() => {
    if (!step || !size.w) { setShown(null); return; }
    let alive = true;
    setShown(null);
    (async () => {
      if (route && pathRef.current !== route) {
        const here = pathRef.current;
        if (TABS.includes(route)) {
          if (TABS.includes(here)) router.navigate(route as any);
          else router.dismissTo(route as any);
        } else {
          const to: any = route === PLAYER ? { pathname: PLAYER, params: { id: demoVideoId } } : route;
          if (TABS.includes(here)) router.push(to); else router.replace(to);
        }
      }
      if (step.card) { await sleep(route && pathRef.current !== route ? 350 : 0); if (alive) setShown({ id: step.id, rects: [] }); return; }
      // Without videos there is no card to point at: do not make the student wait for it
      const noVideo = !demoVideoId && (step.route === PLAYER || step.id === 'videos' || step.id === 'ready');
      const until = Date.now() + (route === PLAYER ? 7000 : noVideo ? 700 : 4000);
      let last: Rect[] = [];
      let moved = 0;
      while (alive && Date.now() < until) {
        await sleep(130);
        if (!alive) return;
        if (route && pathRef.current !== route) continue;
        const now = await readRects();
        const main = now[0];
        const complete = step.union ? !!main : now.length === (step.targets?.length || 0);
        const ready = !!main && main.x > -2 && main.x + main.w < size.w + 2 && same(now, last) && (complete || Date.now() > until - 2500);
        last = now;
        if (!ready) continue;
        const top = insets.top + 50;
        const dy = main.y + main.h > limit - 8 ? Math.min(main.y + main.h - limit + 20, main.y - top) : main.y < top - 45 ? main.y - top : 0;
        if (Math.abs(dy) > 4 && moved < 2) { moved += 1; last = []; scrollScreenBy(route || pathRef.current, dy); continue; }
        break;
      }
      if (!alive) return;
      const vis = last.filter((r) => r.y < size.h - 20 && r.y + r.h > 20 && r.x > -20 && r.x < size.w);
      setShown({ id: step.id, rects: vis });
    })();
    return () => { alive = false; };
    // `size` only matters for the first layout and rotations
  }, [step, route, size.w, size.h]);

  // Follow the elements if the screen changes under the card (content that finishes loading)
  useEffect(() => {
    if (!shown || !step?.targets || shown.id !== step.id || !shown.rects.length) return;
    const t = setInterval(async () => {
      const now = await readRects();
      setShown((s) => (s && s.id === step.id && now.length === s.rects.length && !same(now, s.rects) ? { id: s.id, rects: now } : s));
    }, 600);
    return () => clearInterval(t);
  }, [shown, step, readRects]);

  const ready = !!step && shown?.id === step.id;
  useEffect(() => {
    fade.setValue(0);
    if (ready) Animated.timing(fade, { toValue: 1, duration: 220, useNativeDriver: Platform.OS !== 'web' }).start();
  }, [ready, step?.id]);

  const close = useCallback(() => {
    const wasTour = useTutorial.getState().kind === 'tour';
    finish();
    if (wasTour && !TABS.includes(pathRef.current)) router.dismissTo(HOME as any);
  }, [finish]);

  const next = () => {
    if (!step || !ready) return;
    if (index < steps.length - 1) { go(index + 1); return; }
    const toVideo = step.card === 'routine' ? demoVideoId : null;
    finish();
    if (toVideo) router.push({ pathname: PLAYER as any, params: { id: toVideo } });
  };

  // Android back button: previous step (or leave the tutorial from the first one)
  useEffect(() => {
    if (!kind) return;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (index > 0) go(index - 1); else close();
      return true;
    });
    return () => sub.remove();
  }, [kind, index, go, close]);

  // Card position: next to the main element, in the free room that is left
  const layout = useMemo(() => {
    const top = insets.top + 8;
    const bottom = size.h - Math.max(insets.bottom, 8) - 8;
    const holes: Rect[] = [];
    (ready ? shown!.rects : []).forEach((r) => {
      const inTabs = isTab && r.y >= size.h - TAB_H;
      const x = Math.max(3, r.x - 5); const y = Math.max(3, r.y - (inTabs ? 0 : 5));
      const x2 = Math.min(size.w - 3, r.x + r.w + 5); const y2 = Math.min(inTabs ? size.h - 3 : limit - 2, r.y + r.h + (inTabs ? 0 : 5));
      if (x2 - x > 10 && y2 - y > 10) holes.push({ x: Math.round(x), y: Math.round(y), w: Math.round(x2 - x), h: Math.round(y2 - y) });
    });
    const main = holes[0];
    if (!main) return { holes, cardTop: Math.max(top, (size.h - cardH) / 2), arrow: null as null | 'up' | 'down', arrowX: 0 };
    const others = holes.slice(1);
    const free = (y1: number, y2: number) => y1 >= top && y2 <= bottom && !others.some((o) => o.y < y2 + 8 && o.y + o.h > y1 - 8);
    const arrowX = main.x + main.w / 2;
    const below = main.y + main.h + GAP;
    if (free(below, below + cardH)) return { holes, cardTop: below, arrow: 'up' as const, arrowX };
    const above = main.y - GAP - cardH;
    if (free(above, above + cardH)) return { holes, cardTop: above, arrow: 'down' as const, arrowX };
    // Small screens: rather cover a secondary element than the main one
    const clear = (y1: number) => holes.filter((o) => o === main || o.y >= y1 + cardH + 8 || o.y + o.h <= y1 - 8);
    if (above >= top) return { holes: clear(above), cardTop: above, arrow: 'down' as const, arrowX };
    if (below + cardH <= bottom) return { holes: clear(below), cardTop: below, arrow: 'up' as const, arrowX };
    // No room: the card covers part of the element, on the side that hides the least important part
    if (step?.fallback === 'top') {
      const edge = top + cardH + GAP;
      if (main.y < edge) { main.h = Math.max(40, main.y + main.h - edge); main.y = edge; }
      return { holes, cardTop: top, arrow: 'down' as const, arrowX };
    }
    const cardTop = bottom - cardH;
    main.h = Math.max(40, Math.min(main.h, cardTop - GAP - main.y));
    return { holes: holes.filter((o) => o === main || o.y + o.h < cardTop), cardTop, arrow: 'up' as const, arrowX };
  }, [ready, shown, size, cardH, insets.top, insets.bottom, isTab, limit, step?.fallback]);

  if (!step) return null;

  // Dim everything but the highlighted boxes: full-width bands between them plus their sides
  const bands: Rect[] = [];
  let y = 0;
  [...layout.holes].sort((a, b) => a.y - b.y).forEach((o) => {
    if (o.y > y) bands.push({ x: 0, y, w: size.w, h: o.y - y });
    const h = o.y + o.h - Math.max(y, o.y);
    if (h > 0) {
      bands.push({ x: 0, y: Math.max(y, o.y), w: o.x, h }, { x: o.x + o.w, y: Math.max(y, o.y), w: size.w - o.x - o.w, h });
      y = o.y + o.h;
    }
  });
  if (y < size.h) bands.push({ x: 0, y, w: size.w, h: size.h - y });

  const group = step.part ? steps.filter((s) => s.part === step.part) : steps;
  const n = group.indexOf(step) + 1;
  const last = index === steps.length - 1;
  const cardW = Math.min(size.w - 32, 460);
  const cardX = (size.w - cardW) / 2;

  return (
    <View
      ref={rootRef}
      collapsable={false}
      style={StyleSheet.absoluteFill}
      onLayout={(e) => setSize({ w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height })}
      accessibilityViewIsModal
      testID="tutorial-overlay"
    >
      {/* The app underneath does not react while the tutorial is open */}
      <View style={StyleSheet.absoluteFill} onStartShouldSetResponder={() => true} />
      {bands.map((b, i) => <View key={i} pointerEvents="none" style={[styles.abs, { left: b.x, top: b.y, width: b.w, height: b.h, backgroundColor: DIM }]} />)}
      {layout.holes.map((o, i) => <View key={`h${i}`} pointerEvents="none" style={[styles.abs, styles.ring, { left: o.x - 1, top: o.y - 1, width: o.w + 2, height: o.h + 2 }]} />)}

      {!ready && (
        <View style={styles.wait}>
          <ActivityIndicator size="large" color={C.amber} />
          <TouchableOpacity onPress={close} style={styles.waitSkip} testID="tutorial-skip-wait"><Text style={styles.skip}>Saltar</Text></TouchableOpacity>
        </View>
      )}

      {ready && step.card === 'welcome' && (
        <Animated.View style={[styles.center, { opacity: fade }]}>
          <View style={[styles.card, styles.bigCard, { width: cardW }]} testID="tutorial-welcome">
            <View style={styles.badge}><Ionicons name="airplane" size={38} color={C.ink} /></View>
            <Text style={styles.bigTitle}>{step.title}</Text>
            <Text style={[styles.body, { textAlign: 'center', fontSize: 16 }]}>{step.body}</Text>
            <TouchableOpacity style={styles.bigBtn} onPress={next} testID="tutorial-next"><Text style={styles.nextText}>{step.next}</Text></TouchableOpacity>
            <TouchableOpacity style={styles.later} onPress={close} testID="tutorial-skip"><Text style={styles.backText}>Ahora no</Text></TouchableOpacity>
          </View>
        </Animated.View>
      )}

      {ready && step.card === 'routine' && (
        <Animated.View style={[styles.center, { opacity: fade }]}>
          <View style={[styles.card, styles.bigCard, { width: cardW, alignItems: 'stretch' }]} testID="tutorial-routine">
            <Text style={[styles.bigTitle, { marginBottom: 2 }]}>{step.title}</Text>
            {ROUTINE.map((r, i) => (
              <View key={r.title} style={styles.routineRow}>
                <View style={styles.routineNum}><Text style={styles.routineNumText}>{i + 1}</Text></View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.routineTitle}>{r.title}</Text>
                  <Text style={styles.body}>{r.body}</Text>
                </View>
              </View>
            ))}
            <TouchableOpacity style={styles.bigBtn} onPress={next} testID="tutorial-next">
              <Text style={styles.nextText}>{demoVideoId ? step.next : 'Empezar'}</Text>
            </TouchableOpacity>
          </View>
        </Animated.View>
      )}

      {ready && !step.card && (
        <Animated.View
          style={[styles.abs, styles.card, { left: cardX, top: layout.cardTop, width: cardW, opacity: fade }]}
          onLayout={(e) => { const h = Math.ceil(e.nativeEvent.layout.height); if (Math.abs(h - cardH) > 1) setCardH(h); }}
          testID={`tutorial-step-${step.id}`}
        >
          {!!layout.arrow && (
            <View style={[
              styles.arrow,
              { left: Math.max(20, Math.min(cardW - 38, layout.arrowX - cardX - 9)) },
              layout.arrow === 'up' ? { top: -9, borderLeftWidth: 1, borderTopWidth: 1 } : { bottom: -9, borderRightWidth: 1, borderBottomWidth: 1 },
            ]} />
          )}
          <View style={styles.topRow}>
            <Text style={styles.count}>{n} de {group.length}</Text>
            {!(last || steps[index + 1]?.card === 'routine') && (
              <TouchableOpacity onPress={close} hitSlop={{ top: 14, bottom: 14, left: 20, right: 14 }} testID="tutorial-skip"><Text style={styles.skip}>Saltar</Text></TouchableOpacity>
            )}
          </View>
          <Text style={styles.title} accessibilityRole="header">{step.title}</Text>
          <Rich text={step.body} />
          <View style={styles.footer}>
            <View style={styles.dots}>
              {group.map((s) => <View key={s.id} style={[styles.dot, s === step && styles.dotOn]} />)}
            </View>
            <View style={styles.buttons}>
              {n > 1 && <TouchableOpacity style={styles.back} onPress={() => go(index - 1)} testID="tutorial-back"><Text style={styles.backText}>Atrás</Text></TouchableOpacity>}
              <TouchableOpacity style={styles.next} onPress={next} testID="tutorial-next"><Text style={styles.nextText}>{step.next || 'Siguiente'}</Text></TouchableOpacity>
            </View>
          </View>
        </Animated.View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  abs: { position: 'absolute' },
  ring: { borderWidth: 2.5, borderColor: C.amber, borderRadius: 10 },
  wait: { position: 'absolute', left: 0, right: 0, top: 0, bottom: 0, alignItems: 'center', justifyContent: 'center' },
  waitSkip: { marginTop: 18, padding: 12 },
  center: { position: 'absolute', left: 0, right: 0, top: 0, bottom: 0, alignItems: 'center', justifyContent: 'center' },
  card: { backgroundColor: C.card, borderColor: C.line, borderWidth: 1, borderRadius: 18, padding: 18, paddingBottom: 15 },
  bigCard: { alignItems: 'center', paddingHorizontal: 22, paddingTop: 28, paddingBottom: 16 },
  arrow: { position: 'absolute', width: 18, height: 18, backgroundColor: C.card, borderColor: C.line, transform: [{ rotate: '45deg' }] },
  topRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 },
  count: { color: C.amber, fontSize: 13, fontWeight: '700' },
  skip: { color: C.muted, fontSize: 14 },
  title: { color: C.text, fontSize: 20, fontWeight: '700', marginBottom: 6 },
  body: { color: C.body, fontSize: 15, lineHeight: 22 },
  bold: { color: C.text, fontWeight: '700' },
  footer: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 14, gap: 8 },
  dots: { flexDirection: 'row', gap: 5, flexShrink: 1 },
  dot: { width: 7, height: 7, borderRadius: 4, backgroundColor: C.dot },
  dotOn: { width: 18, backgroundColor: C.amber },
  buttons: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  back: { minHeight: 44, paddingHorizontal: 10, justifyContent: 'center' },
  backText: { color: '#B8C6DC', fontSize: 15 },
  next: { backgroundColor: C.amber, borderRadius: 12, minHeight: 44, paddingHorizontal: 18, justifyContent: 'center' },
  nextText: { color: C.ink, fontSize: 16, fontWeight: '700' },
  badge: { width: 74, height: 74, borderRadius: 37, backgroundColor: C.amber, alignItems: 'center', justifyContent: 'center', marginBottom: 18 },
  bigTitle: { color: C.text, fontSize: 25, fontWeight: '800', textAlign: 'center', marginBottom: 10 },
  bigBtn: { alignSelf: 'stretch', backgroundColor: C.amber, borderRadius: 14, minHeight: 52, alignItems: 'center', justifyContent: 'center', marginTop: 22 },
  later: { minHeight: 48, justifyContent: 'center', paddingHorizontal: 24 },
  routineRow: { flexDirection: 'row', gap: 14, marginTop: 16 },
  routineNum: { width: 32, height: 32, borderRadius: 16, backgroundColor: C.amber, alignItems: 'center', justifyContent: 'center' },
  routineNumText: { color: C.ink, fontSize: 16, fontWeight: '800' },
  routineTitle: { color: C.text, fontSize: 17, fontWeight: '700' },
});
