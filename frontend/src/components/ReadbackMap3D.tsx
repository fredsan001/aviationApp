import React, { useEffect, useMemo, useRef, useState } from 'react';
import { View, Text, Animated, StyleSheet, Platform } from 'react-native';
import { WebView } from 'react-native-webview';
import ReadbackMap, { ReadbackMapData } from './ReadbackMap';
import { READBACK_MAP_3D_HTML } from './readbackMap3dHtml';

interface Props {
  map: ReadbackMapData;
  icao: string;
  /** unique per card, so the 3D view re-centres when the card changes */
  cardId: string;
  /** 0..1 while the controller talks */
  progress: Animated.Value;
  height: number;
}

const READY_TIMEOUT_MS = 15000;
// The WebView typings reject a ref under React 19's types; the component itself is fine.
const WebViewAny: any = WebView;

/**
 * 3D flyover of the instruction: satellite imagery on real terrain with a chase camera
 * (MapLibre GL in a WebView; an iframe on web). Falls back to the flat tilted map when
 * WebGL or the network is not available.
 */
export default function ReadbackMap3D({ map, icao, cardId, progress, height }: Props) {
  const [failed, setFailed] = useState(false);
  const ready = useRef(false);
  const webRef = useRef<any>(null);
  const frameRef = useRef<any>(null);
  const cardRef = useRef({ map, icao });
  cardRef.current = { map, icao };

  const post = (msg: object) => {
    const s = JSON.stringify(msg);
    if (Platform.OS === 'web') {
      try { frameRef.current?.contentWindow?.postMessage(s, '*'); } catch {}
    } else {
      webRef.current?.injectJavaScript(`window.__rb && window.__rb(${s}); true;`);
    }
  };

  const onMsg = (raw: any) => {
    let m: any = raw;
    if (typeof raw === 'string') { try { m = JSON.parse(raw); } catch { return; } }
    if (!m || !m.t) return;
    if (m.t === 'ready') {
      ready.current = true;
      post({ t: 'card', ...cardRef.current });
    } else if (m.t === 'fail') {
      setFailed(true);
    }
  };

  // No answer from the page in time (no WebGL, CDN unreachable) → flat map
  useEffect(() => {
    const t = setTimeout(() => { if (!ready.current) setFailed(true); }, READY_TIMEOUT_MS);
    return () => clearTimeout(t);
  }, []);

  // iframe messages on web
  useEffect(() => {
    if (Platform.OS !== 'web') return;
    const h = (e: MessageEvent) => {
      if (frameRef.current && e.source === frameRef.current.contentWindow) onMsg(e.data);
    };
    window.addEventListener('message', h);
    return () => window.removeEventListener('message', h);
  }, []);

  // new card
  useEffect(() => {
    if (ready.current) post({ t: 'card', map, icao });
  }, [cardId]);

  // progress → page (throttled; the page smooths between updates)
  useEffect(() => {
    let last = 0, timer: any = null;
    const sendP = (p: number) => { last = Date.now(); if (ready.current) post({ t: 'p', p }); };
    const id = progress.addListener(({ value }) => {
      const now = Date.now();
      if (timer) { clearTimeout(timer); timer = null; }
      if (now - last >= 90 || value === 0 || value === 1) sendP(value);
      else timer = setTimeout(() => sendP(value), 90 - (now - last));
    });
    return () => { progress.removeListener(id); if (timer) clearTimeout(timer); };
  }, [progress]);

  const webSrc = useMemo(
    () => (Platform.OS === 'web' ? URL.createObjectURL(new Blob([READBACK_MAP_3D_HTML], { type: 'text/html' })) : ''),
    [],
  );
  useEffect(() => () => { if (webSrc) URL.revokeObjectURL(webSrc); }, [webSrc]);

  const nativeProps: any = {
    source: { html: READBACK_MAP_3D_HTML, baseUrl: 'https://localhost/' },
    originWhitelist: ['*'],
    javaScriptEnabled: true,
    scrollEnabled: false,
    bounces: false,
    overScrollMode: 'never',
    androidLayerType: 'hardware',
    style: styles.web,
    containerStyle: styles.web,
    onMessage: (e: any) => onMsg(e.nativeEvent.data),
    onError: () => { if (!ready.current) setFailed(true); },
    onContentProcessDidTerminate: () => setFailed(true),
    onRenderProcessGone: () => setFailed(true),
  };

  if (failed) {
    return <ReadbackMap map={map} icao={icao} progress={progress} height={height} />;
  }

  return (
    <View style={[styles.box, { height }]} pointerEvents="none">
      {Platform.OS === 'web'
        ? React.createElement('iframe' as any, {
            ref: frameRef,
            // a blob: URL keeps this page's origin (srcdoc gets an opaque one, which breaks MapLibre's workers)
            src: webSrc,
            style: { border: 0, width: '100%', height: '100%', display: 'block', background: '#0B1220' },
            title: 'Mapa 3D',
          })
        : (
          <WebViewAny ref={webRef} {...nativeProps} />
        )}
      <View style={styles.chip}><Text style={styles.chipText}>{icao}</Text></View>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { overflow: 'hidden', backgroundColor: '#0B1220' },
  web: { flex: 1, backgroundColor: '#0B1220' },
  chip: {
    position: 'absolute', left: 12, top: 10, paddingHorizontal: 9, paddingVertical: 4, borderRadius: 8,
    backgroundColor: 'rgba(11,18,32,0.85)',
  },
  chipText: { color: '#fff', fontSize: 12, fontWeight: '700' },
});
