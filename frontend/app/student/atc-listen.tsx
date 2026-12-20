/**
 * ATC Live inside the app: LiveATC.net's own listening page in a WebView (their player, logo and ads untouched),
 * with our study panel below it: phrases to listen for, the airport's frequencies and a short listening exercise.
 */
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, ActivityIndicator, Platform, Linking, Share,
  useWindowDimensions, Keyboard,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useLocalSearchParams } from 'expo-router';
import { WebView } from 'react-native-webview';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { createAudioPlayer, setAudioModeAsync, AudioPlayer } from 'expo-audio';
import { apiService } from '../../src/utils/api';
import { LIVE_FEEDS, LiveFeed, getTypeColor, trainerFeeds } from '../../src/utils/liveFeeds';

const C = { bg: '#121212', card: '#1E1E1E', border: '#2A2A2A', text: '#FFFFFF', dim: '#9E9E9E', soft: '#BDBDBD',
  blue: '#2196F3', green: '#4CAF50', amber: '#FFA726', red: '#E53935' };

type Tab = 'phrases' | 'freqs' | 'practice';

// What each kind of controller says most (English as heard on the radio, Spanish meaning)
const PHRASES: Record<LiveFeed['type'], { en: string; es: string }[]> = {
  tower: [
    { en: 'Cleared to land', es: 'Autorizado a aterrizar' },
    { en: 'Cleared for takeoff', es: 'Autorizado a despegar' },
    { en: 'Line up and wait', es: 'Entre a la pista y espere' },
    { en: 'Hold short of the runway', es: 'Espere antes de la pista' },
    { en: 'Contact departure', es: 'Contacte con Salidas' },
    { en: 'Go around', es: 'Motor y al aire (aproximación frustrada)' },
  ],
  approach: [
    { en: 'Descend and maintain three thousand', es: 'Descienda y mantenga 3000 pies' },
    { en: 'Turn left heading two seven zero', es: 'Vire a la izquierda rumbo 270' },
    { en: 'Reduce speed to one eight zero knots', es: 'Reduzca a 180 nudos' },
    { en: 'Cleared ILS runway two eight left approach', es: 'Autorizado a la aproximación ILS pista 28L' },
    { en: 'Expect vectors for the visual approach', es: 'Espere vectores para la aproximación visual' },
    { en: 'Contact tower', es: 'Contacte con la Torre' },
  ],
  ground: [
    { en: 'Taxi to runway two eight left via Alpha', es: 'Ruede a la pista 28L por Alpha' },
    { en: 'Hold short of runway one six right', es: 'Espere antes de la pista 16R' },
    { en: 'Cross runway one six right', es: 'Cruce la pista 16R' },
    { en: 'Give way to the company traffic', es: 'Ceda el paso al tráfico de su compañía' },
    { en: 'Monitor tower', es: 'Escuche la frecuencia de Torre' },
    { en: 'Taxi to the gate', es: 'Ruede a la puerta (gate)' },
  ],
  center: [
    { en: 'Climb and maintain flight level three five zero', es: 'Ascienda y mantenga nivel de vuelo 350' },
    { en: 'Proceed direct to the fix', es: 'Proceda directo al punto' },
    { en: 'Expect higher in ten miles', es: 'Espere un nivel más alto en 10 millas' },
    { en: 'Report ride conditions', es: 'Informe cómo está la turbulencia' },
    { en: 'Contact Chicago Center', es: 'Contacte con el Centro de Chicago' },
    { en: 'Radar contact', es: 'Contacto radar' },
  ],
};

const PRACTICE: Record<LiveFeed['type'], string> = {
  tower: '¿Qué pista están usando? ¿Oíste algún "cleared to land" o "line up and wait"? Escribe un indicativo que hayas entendido.',
  approach: '¿Qué altitudes y rumbos asignan? Anota una instrucción completa y el indicativo de quien la recibió.',
  ground: '¿Por qué calles de rodaje mandan a los aviones? Anota una ruta de rodaje completa con su "hold short".',
  center: '¿Qué niveles de vuelo oyes? Anota un cambio de frecuencia o un "direct to" con su indicativo.',
};

const FREQ_LABEL: Record<string, string> = { ATIS: 'ATIS', ASOS: 'ASOS', CTAF: 'CTAF', Clearance: 'Clearance', Ground: 'Ground', Tower: 'Tower', Approach: 'Approach', Departure: 'Departure' };
const FREQ_COLOR: Record<string, string> = { Ground: C.amber, Tower: C.green, Approach: '#42A5F5', Departure: '#42A5F5', CTAF: C.green };
const NOTES_KEY = 'atc_live_notes';

// LiveATC pages stay in the app; anything else (ad clicks, other sites, playlists) opens outside
const isLiveAtc = (url: string) => /^https?:\/\/([a-z0-9-]+\.)*liveatc\.net(\/|$|\?)/i.test(url);
const isPlaylist = (url: string) => /\.(pls|m3u8?)(\?|$)/i.test(url);
// Cloudflare's "verifying you are human" check that LiveATC uses: its pages must load inside the WebView
const isChallenge = (url: string) => /^https?:\/\/([a-z0-9-]+\.)*(cloudflare\.com|turnstile\.com)(\/|$|\?)/i.test(url);
const CHALLENGE_TITLE = /just a moment|un momento|attention required|verif|checking your browser|cloudflare/i;
// Reports the page title so the app can tell when the verification never finishes
const TITLE_JS = `(function(){function s(){try{window.ReactNativeWebView.postMessage(JSON.stringify({t:document.title||''}))}catch(e){}}
s();setInterval(s,2000);})();true;`;

export default function ATCListen() {
  const { id, icao } = useLocalSearchParams<{ id?: string; icao?: string }>();
  const { height } = useWindowDimensions();
  const [airport, setAirport] = useState<any | null>(null);
  const [tab, setTab] = useState<Tab>('phrases');
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [reload, setReload] = useState(0);
  const [playing, setPlaying] = useState<string | null>(null);
  const [note, setNote] = useState('');
  const [notes, setNotes] = useState<{ feed: string; text: string; at: string }[]>([]);
  const playerRef = useRef<AudioPlayer | null>(null);
  const [stuck, setStuck] = useState(false);
  const challengeSince = useRef(0);

  useEffect(() => {
    if (!icao) return;
    apiService.atcTrainerAirports().then((list) => setAirport((list || []).find((a: any) => a.icao === icao) || null)).catch(() => {});
  }, [icao]);

  const feed: LiveFeed | null = useMemo(() => {
    if (icao) return (airport && trainerFeeds([airport])[0]) || {
      id: `trainer-${icao}`, icao, name: String(icao), location: String(icao), frequency: '',
      url: `https://www.liveatc.net/search/?icao=${String(icao).toLowerCase()}`, type: 'tower',
    };
    return LIVE_FEEDS.find((f) => f.id === id) || null;
  }, [id, icao, airport]);

  useEffect(() => {
    setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true }).catch(() => {});
    AsyncStorage.getItem(NOTES_KEY).then((v) => { try { setNotes(v ? JSON.parse(v) : []); } catch { setNotes([]); } }).catch(() => {});
    return () => { try { playerRef.current?.remove(); } catch { /* already gone */ } };
  }, []);

  if (!feed) {
    return (
      <SafeAreaView style={[styles.container, { alignItems: 'center', justifyContent: 'center' }]}>
        <Text style={styles.dim}>Canal no encontrado.</Text>
        <TouchableOpacity style={[styles.primaryBtn, { marginTop: 16 }]} onPress={() => router.back()}>
          <Text style={styles.primaryBtnText}>Volver</Text>
        </TouchableOpacity>
      </SafeAreaView>
    );
  }

  const openOutside = () => Linking.openURL(feed.url).catch(() => {});
  const share = () => Share.share({ message: `${feed.name} - LiveATC\n${feed.url}`, url: feed.url, title: feed.name }).catch(() => {});

  const play = (text: string, key: string) => {
    try {
      playerRef.current?.remove();
      const fac = feed.type === 'center' ? 'approach' : feed.type;
      const p = createAudioPlayer({ uri: apiService.getPhraseAudioUrl(text, fac, false) });
      playerRef.current = p;
      setPlaying(key);
      p.addListener('playbackStatusUpdate', (st: any) => { if (st?.didJustFinish) setPlaying((k) => (k === key ? null : k)); });
      p.play();
      setTimeout(() => setPlaying((k) => (k === key ? null : k)), 10000);
    } catch {
      setPlaying(null);
    }
  };

  const saveNote = async () => {
    const text = note.trim();
    if (!text) return;
    const next = [{ feed: feed.id, text, at: new Date().toISOString() }, ...notes].slice(0, 100);
    setNotes(next);
    setNote('');
    Keyboard.dismiss();
    AsyncStorage.setItem(NOTES_KEY, JSON.stringify(next)).catch(() => {});
  };

  const freqs = airport
    ? Object.entries(airport.frequencies || {}).map(([k, v]) => ({ k: FREQ_LABEL[k] || k, v: String(v), c: FREQ_COLOR[k] || C.soft }))
    : feed.frequency ? [{ k: feed.name, v: feed.frequency.replace(/\s*MHz/i, ''), c: getTypeColor(feed.type) }] : [];
  const myNotes = notes.filter((n) => n.feed === feed.id).slice(0, 5);
  const webH = Math.max(240, Math.round(height * 0.36));

  return (
    <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity testID="listen-back" accessibilityLabel="Volver" onPress={() => router.back()} style={styles.iconBtn}>
          <Ionicons name="chevron-back" size={24} color={C.text} />
        </TouchableOpacity>
        <View style={{ flex: 1, minWidth: 0 }}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
            <Text style={styles.title} numberOfLines={1}>{feed.name}</Text>
            {!feed.icao && <View style={styles.liveBadge}><Text style={styles.liveBadgeText}>EN VIVO</Text></View>}
          </View>
          <Text style={styles.sub} numberOfLines={1}>
            {[feed.location, feed.frequency].filter(Boolean).join(' · ')} · audio de LiveATC.net
          </Text>
        </View>
        <TouchableOpacity accessibilityLabel="Compartir" onPress={share} style={styles.roundBtn}>
          <Ionicons name="share-outline" size={19} color={C.soft} />
        </TouchableOpacity>
        <TouchableOpacity testID="listen-open-browser" accessibilityLabel="Abrir en el navegador" onPress={openOutside} style={styles.roundBtn}>
          <Ionicons name="open-outline" size={19} color={C.soft} />
        </TouchableOpacity>
      </View>

      {/* LiveATC's own page */}
      <View style={[styles.webBox, { height: webH }]}>
        {Platform.OS === 'web' || failed ? (
          <View style={styles.webFallback}>
            <Ionicons name={failed ? 'cloud-offline-outline' : 'globe-outline'} size={32} color={C.dim} />
            <Text style={[styles.dim, { textAlign: 'center' }]}>
              {failed ? 'No se pudo cargar la página de LiveATC.' : 'En la web, LiveATC se abre en otra pestaña.'}
            </Text>
            <View style={{ flexDirection: 'row', gap: 10 }}>
              {failed && (
                <TouchableOpacity style={styles.secondaryBtn} onPress={() => { setFailed(false); setLoading(true); setReload((r) => r + 1); }}>
                  <Text style={styles.secondaryBtnText}>Reintentar</Text>
                </TouchableOpacity>
              )}
              <TouchableOpacity style={styles.primaryBtn} onPress={openOutside}>
                <Text style={styles.primaryBtnText}>Abrir en el navegador</Text>
              </TouchableOpacity>
            </View>
          </View>
        ) : (
          <>
            <WebView
              key={reload}
              testID="listen-webview"
              source={{ uri: feed.url }}
              style={{ flex: 1, backgroundColor: '#FFFFFF' }}
              javaScriptEnabled
              domStorageEnabled
              allowsInlineMediaPlayback
              mediaPlaybackRequiresUserAction={false}
              allowsAirPlayForMediaPlayback
              setSupportMultipleWindows={false}
              sharedCookiesEnabled
              thirdPartyCookiesEnabled
              cacheEnabled
              originWhitelist={['*']}
              injectedJavaScript={TITLE_JS}
              onMessage={(e) => {
                let t = '';
                try { t = JSON.parse(e.nativeEvent.data).t || ''; } catch { return; }
                if (CHALLENGE_TITLE.test(t)) {
                  if (!challengeSince.current) challengeSince.current = Date.now();
                  else if (Date.now() - challengeSince.current > 15000) setStuck(true);
                } else {
                  challengeSince.current = 0;
                  setStuck(false);
                }
              }}
              onLoadEnd={() => setLoading(false)}
              onError={() => { setLoading(false); setFailed(true); }}
              onShouldStartLoadWithRequest={(req) => {
                if (req.isTopFrame === false) return true;               // ads, players and the verification inside the page
                if (!/^https?:/i.test(req.url)) return true;             // about:blank / blob: / data: used by the verification
                if (isChallenge(req.url)) return true;
                if (isLiveAtc(req.url) && !isPlaylist(req.url)) return true;
                if (/^https?:/i.test(req.url)) Linking.openURL(req.url).catch(() => {});
                return false;
              }}
            />
            {loading && (
              <View style={styles.webLoading} pointerEvents="none">
                <ActivityIndicator color={C.blue} />
                <Text style={styles.dim}>Cargando LiveATC…</Text>
              </View>
            )}
            {stuck && (
              <View testID="listen-stuck" style={styles.stuckBar}>
                <Text style={styles.stuckText}>La verificación de LiveATC no termina dentro de la app.</Text>
                <View style={{ flexDirection: 'row', gap: 8 }}>
                  <TouchableOpacity style={[styles.secondaryBtn, { minHeight: 40 }]}
                    onPress={() => { challengeSince.current = 0; setStuck(false); setLoading(true); setReload((r) => r + 1); }}>
                    <Text style={styles.secondaryBtnText}>Reintentar</Text>
                  </TouchableOpacity>
                  <TouchableOpacity style={[styles.primaryBtn, { minHeight: 40, flex: 1 }]} onPress={openOutside}>
                    <Text style={styles.primaryBtnText}>Abrir en el navegador</Text>
                  </TouchableOpacity>
                </View>
              </View>
            )}
          </>
        )}
      </View>

      <View style={styles.warnRow}>
        <Ionicons name="alert-circle-outline" size={16} color={C.amber} />
        <Text style={styles.warnText}>
          {feed.icao ? 'Elige un canal en la lista de LiveATC. ' : ''}El audio se corta si bloqueas la pantalla o sales de la app.
        </Text>
      </View>

      {/* Study panel */}
      <View style={styles.tabs} accessibilityRole="tablist">
        {([['phrases', 'Frases'], ['freqs', 'Frecuencias'], ['practice', 'Practicar']] as [Tab, string][]).map(([k, label]) => (
          <TouchableOpacity key={k} testID={`listen-tab-${k}`} accessibilityRole="tab" accessibilityState={{ selected: tab === k }}
            style={[styles.tab, tab === k && styles.tabOn]} onPress={() => setTab(k)}>
            <Text style={[styles.tabText, tab === k && { color: C.text }]}>{label}</Text>
          </TouchableOpacity>
        ))}
      </View>

      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: 12, paddingBottom: 24, gap: 8 }} keyboardShouldPersistTaps="handled">
        {tab === 'phrases' && (
          <>
            <Text style={styles.hint}>Frases que vas a oír en {feed.type === 'tower' ? 'Torre' : feed.type === 'ground' ? 'Ground' : feed.type === 'center' ? 'Centro' : 'Approach'}. Toca una para oírla en voz clara.</Text>
            {PHRASES[feed.type].map((p, i) => (
              <TouchableOpacity key={p.en} testID={`listen-phrase-${i}`} style={styles.row} onPress={() => play(p.en, p.en)}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.rowTitle}>{p.en}</Text>
                  <Text style={styles.rowSub}>{p.es}</Text>
                </View>
                <Ionicons name={playing === p.en ? 'volume-high' : 'volume-medium-outline'} size={22} color={C.green} />
              </TouchableOpacity>
            ))}
          </>
        )}

        {tab === 'freqs' && (
          <>
            <Text style={styles.hint}>
              {airport ? `Frecuencias de ${airport.icao} (las mismas del entrenador ATC)` : 'Frecuencia de este canal'}
            </Text>
            {freqs.map((f) => (
              <View key={f.k} style={[styles.row, { minHeight: 46 }]}>
                <Text style={[styles.rowTitle, { flex: 1, fontWeight: '500' }]}>{f.k}</Text>
                <Text style={[styles.freq, { color: f.c }]}>{f.v}</Text>
              </View>
            ))}
            {airport ? (
              <TouchableOpacity testID="listen-go-trainer" style={[styles.primaryBtn, { marginTop: 4 }]}
                onPress={() => router.push({ pathname: '/student/atc', params: { icao: airport.icao } })}>
                <Text style={styles.primaryBtnText}>Practicar {airport.icao} en el entrenador</Text>
              </TouchableOpacity>
            ) : (
              <Text style={styles.hint}>Este aeropuerto no está en el entrenador ATC.</Text>
            )}
          </>
        )}

        {tab === 'practice' && (
          <>
            <Text style={styles.practiceTitle}>Escucha 2 minutos y anota</Text>
            <Text style={styles.practiceText}>{PRACTICE[feed.type]}</Text>
            <Text style={styles.hint}>Lo que entendiste</Text>
            <TextInput
              testID="listen-note"
              value={note}
              onChangeText={setNote}
              multiline
              placeholder="Ej.: Delta 1234, runway 36C, cleared to land"
              placeholderTextColor="#757575"
              style={styles.input}
            />
            <TouchableOpacity testID="listen-save-note" style={[styles.primaryBtn, { backgroundColor: C.green }, !note.trim() && { opacity: 0.5 }]}
              disabled={!note.trim()} onPress={saveNote}>
              <Text style={[styles.primaryBtnText, { color: '#0B1F0C' }]}>Guardar en mis notas</Text>
            </TouchableOpacity>
            {myNotes.length > 0 && <Text style={[styles.hint, { marginTop: 8 }]}>Tus notas de este canal (en este teléfono)</Text>}
            {myNotes.map((n) => (
              <View key={n.at} style={styles.noteCard}>
                <Text style={styles.rowTitle}>{n.text}</Text>
                <Text style={styles.rowSub}>{new Date(n.at).toLocaleString()}</Text>
              </View>
            ))}
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: C.bg },
  header: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingLeft: 2, paddingRight: 10, paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: C.border },
  iconBtn: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  roundBtn: { width: 40, height: 40, borderRadius: 20, backgroundColor: C.card, alignItems: 'center', justifyContent: 'center' },
  title: { color: C.text, fontSize: 16, fontWeight: '700', flexShrink: 1 },
  sub: { color: C.dim, fontSize: 12, marginTop: 2 },
  liveBadge: { backgroundColor: C.red, borderRadius: 4, paddingHorizontal: 6, paddingVertical: 2 },
  liveBadgeText: { color: '#FFFFFF', fontSize: 10, fontWeight: '800', letterSpacing: 0.5 },
  webBox: { marginHorizontal: 12, marginTop: 12, borderRadius: 12, overflow: 'hidden', backgroundColor: '#F4F4F4' },
  webLoading: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: '#1A1A1A' },
  webFallback: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 12, padding: 16, backgroundColor: '#1A1A1A' },
  stuckBar: { position: 'absolute', left: 0, right: 0, bottom: 0, padding: 10, gap: 8, backgroundColor: 'rgba(18,18,18,0.94)' },
  stuckText: { color: C.text, fontSize: 13 },
  warnRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginHorizontal: 12, marginTop: 8 },
  warnText: { color: C.soft, fontSize: 12, flex: 1 },
  tabs: { flexDirection: 'row', gap: 4, padding: 4, marginHorizontal: 12, marginTop: 12, backgroundColor: C.card, borderRadius: 10 },
  tab: { flex: 1, height: 40, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
  tabOn: { backgroundColor: C.blue },
  tabText: { color: C.soft, fontSize: 13, fontWeight: '600' },
  hint: { color: C.dim, fontSize: 12 },
  dim: { color: C.dim, fontSize: 13 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, minHeight: 56, paddingHorizontal: 12, paddingVertical: 10, borderRadius: 10, backgroundColor: C.card },
  rowTitle: { color: C.text, fontSize: 14, fontWeight: '600' },
  rowSub: { color: C.dim, fontSize: 12, marginTop: 2 },
  freq: { fontSize: 14, fontWeight: '700', fontVariant: ['tabular-nums'] },
  primaryBtn: { minHeight: 48, borderRadius: 10, backgroundColor: C.blue, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 16 },
  primaryBtnText: { color: '#FFFFFF', fontSize: 14, fontWeight: '700' },
  secondaryBtn: { minHeight: 48, borderRadius: 10, backgroundColor: C.card, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 16 },
  secondaryBtnText: { color: C.text, fontSize: 14, fontWeight: '600' },
  practiceTitle: { color: C.text, fontSize: 15, fontWeight: '700' },
  practiceText: { color: C.soft, fontSize: 13, lineHeight: 19 },
  input: { minHeight: 96, padding: 12, borderRadius: 10, borderWidth: 1, borderColor: '#333333', backgroundColor: C.card, color: C.text, fontSize: 14, textAlignVertical: 'top' },
  noteCard: { padding: 12, borderRadius: 10, backgroundColor: C.card },
});
