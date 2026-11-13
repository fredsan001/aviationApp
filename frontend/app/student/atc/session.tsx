import React, { useEffect, useRef, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, TextInput, Platform, Alert, KeyboardAvoidingView, Keyboard } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router, useLocalSearchParams } from 'expo-router';
import { useAudioRecorder, RecordingPresets, setAudioModeAsync, createAudioPlayer, AudioPlayer } from 'expo-audio';
import { apiService } from '../../../src/utils/api';
import ChartMap from '../../../src/components/ChartMap';

const C = { bg: '#0A0E14', card: '#121823', border: '#1E2A3A', atc: '#2196F3', pilot: '#00BCD4', instr: '#FF9800', green: '#4CAF50', red: '#F44336', text: '#E8EEF5', dim: '#8A99AD' };

type Panel = 'map' | 'radio' | 'logs';

function posAt(route: any[], t: number) {
  const segs = Math.max(1, route.length - 1);
  const f = Math.min(1, Math.max(0, t)) * segs;
  const i = Math.min(Math.floor(f), segs - 1);
  const local = f - i;
  const a = route[i], b = route[i + 1] || route[i];
  return {
    x: a.x + (b.x - a.x) * local, y: a.y + (b.y - a.y) * local,
    alt: Math.round((a.alt_ft ?? 0) + ((b.alt_ft ?? 0) - (a.alt_ft ?? 0)) * local),
    hdg: a.hdg ?? 0,
    spd: Math.round((a.spd_kt ?? 0) + ((b.spd_kt ?? 0) - (a.spd_kt ?? 0)) * local),
  };
}

function geoAt(route: any[], t: number) {
  const segs = Math.max(1, route.length - 1);
  const f = Math.min(1, Math.max(0, t)) * segs;
  const i = Math.min(Math.floor(f), segs - 1);
  const local = f - i;
  const a = route[i], b = route[i + 1] || route[i];
  return {
    lat: a.lat + (b.lat - a.lat) * local,
    lon: a.lon + (b.lon - a.lon) * local,
    alt: Math.round((a.alt_ft ?? 0) + ((b.alt_ft ?? 0) - (a.alt_ft ?? 0)) * local),
    hdg: a.hdg ?? 0,
    spd: Math.round((a.spd_kt ?? 0) + ((b.spd_kt ?? 0) - (a.spd_kt ?? 0)) * local),
  };
}

const STATUS_COLOR: Record<string, string> = { pending: '#8A99AD', active: '#2196F3', done: '#4CAF50', needs_correction: '#FF9800' };
const STATUS_ICON: Record<string, any> = { pending: 'ellipse-outline', active: 'radio-button-on', done: 'checkmark-circle', needs_correction: 'alert-circle' };

export default function Session() {
  const { sessionId, scenarioId } = useLocalSearchParams<{ sessionId: string; scenarioId: string }>();
  const isWeb = Platform.OS === 'web';
  const [session, setSession] = useState<any>(null);
  const [sc, setSc] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [panel, setPanel] = useState<Panel>('map');
  const [objectives, setObjectives] = useState<any[]>([]);
  const [transcript, setTranscript] = useState<any[]>([]);
  const [comActive, setComActive] = useState('127.250');
  const [comStandby, setComStandby] = useState('118.300');
  const [expectedFreq, setExpectedFreq] = useState('118.300');
  const [expectedFacility, setExpectedFacility] = useState('');
  const [paused, setPaused] = useState(false);
  const [kbVisible, setKbVisible] = useState(false);
  const [xpdr, setXpdr] = useState('1200');
  const [message, setMessage] = useState('');
  const [sending, setSending] = useState(false);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const [textMode, setTextMode] = useState(true);
  const [finishing, setFinishing] = useState(false);
  const [progress, setProgress] = useState(0);
  const [timeScale, setTimeScale] = useState(1);
  const [trail, setTrail] = useState<{ lat: number; lon: number }[]>([]);
  const [mapSize, setMapSize] = useState({ w: 300, h: 220 });

  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const playerRef = useRef<AudioPlayer | null>(null);
  const objRef = useRef<any[]>([]);
  objRef.current = objectives;
  const doneRef = useRef(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [held, setHeld] = useState(false);

  // Session clock: runs independently of route holds, frozen while paused or after completion
  useEffect(() => {
    if (paused || !sc) return;
    const id = setInterval(() => { if (!doneRef.current) setElapsedSec((t) => t + timeScale); }, 1000);
    return () => clearInterval(id);
  }, [paused, sc, timeScale]);

  useEffect(() => {
    Promise.all([
      apiService.atcTrainerGetSession(sessionId!),
      apiService.atcTrainerScenario(scenarioId!),
    ]).then(([s, detail]) => {
      setSession(s); setSc(detail);
      setObjectives(s.objectives || []);
      setTranscript(s.transcript || []);
      setExpectedFreq(s.active_frequency); setExpectedFacility(s.active_facility);
      setComActive(detail.frequencies?.ATIS || s.tuned_frequency || s.active_frequency);
      setComStandby(s.active_frequency);
      setXpdr(s.transponder || '1200');
      setTextMode(!!s.text_mode || isWeb);
      setVoiceEnabled(!!detail.voice_enabled);
    }).catch(() => {}).finally(() => setLoading(false));
    if (!isWeb) setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true }).catch(() => {});
    return () => { try { playerRef.current?.remove(); } catch {} };
  }, [sessionId]);

  // Keyboard visibility (to offer a "hide keyboard" control)
  useEffect(() => {
    const show = Keyboard.addListener(Platform.OS === 'ios' ? 'keyboardWillShow' : 'keyboardDidShow', () => setKbVisible(true));
    const hide = Keyboard.addListener(Platform.OS === 'ios' ? 'keyboardWillHide' : 'keyboardDidHide', () => setKbVisible(false));
    return () => { show.remove(); hide.remove(); };
  }, []);

  // Aircraft animation (frozen while paused; pausing never touches evaluation)
  useEffect(() => {
    const route = sc?.geo_route || sc?.route;
    if (!route || paused) return;
    const total = (sc.est_minutes || 7) * 60;
    const id = setInterval(() => {
      setProgress((prev) => {
        // Hold points (e.g. stay at the ramp until taxi is read back)
        // A hold is released when its objective is done, a later objective has started, or the flight is complete
        const objs = objRef.current;
        const hold = doneRef.current ? null : (sc.route_holds || []).find((h: any) => {
          const idx = objs.findIndex((o) => o.id === h.until);
          if (idx < 0 || objs[idx].status === 'done') return false;
          return !objs.slice(idx + 1).some((o) => o.status !== 'pending');
        });
        const cap = hold ? hold.at : 1;
        setHeld(prev >= cap);
        if (prev >= cap) return prev;
        const next = Math.min(cap, prev + timeScale / total);
        if (sc?.geo_route) {
          const g = geoAt(sc.geo_route, next);
          setTrail((tr) => {
            const nt = [...tr, { lat: g.lat, lon: g.lon }];
            return nt.length > 40 ? nt.slice(nt.length - 40) : nt;
          });
        }
        return next;
      });
    }, 1000);
    return () => clearInterval(id);
  }, [sc, timeScale, paused]);

  const playAudio = useCallback((b64: string | null) => {
    if (!b64 || isWeb) return;
    try {
      playerRef.current?.remove();
      const p = createAudioPlayer({ uri: `data:audio/mp3;base64,${b64}` });
      playerRef.current = p;
      p.play();
    } catch (e) { /* ignore */ }
  }, [isWeb]);

  const promptFinishReady = () => {
    Alert.alert('Vuelo completado', 'Has completado los objetivos. ¿Ver tu evaluación?', [
      { text: 'Seguir', style: 'cancel' },
      { text: 'Ver debrief', onPress: doFinish },
    ]);
  };

  const transmit = async (text: string, isText: boolean) => {
    if (!text.trim()) return;
    setSending(true);
    try {
      const r = await apiService.atcTrainerTransmit(sessionId!, { message: text.trim(), frequency: comActive, is_text: isText });
      // optimistic transcript refresh
      const s = await apiService.atcTrainerGetSession(sessionId!);
      setTranscript(s.transcript || []);
      setObjectives(r.objectives || s.objectives || []);
      setExpectedFreq(s.active_frequency); setExpectedFacility(s.active_facility);
      if (r.no_response) {
        if (isWeb || !voiceEnabled) { /* instructor hint already in transcript */ }
      } else if (r.atc) {
        playAudio(r.audio_base64);
      }
      if (s.complete) { doneRef.current = true; promptFinishReady(); }
      setMessage('');
      Keyboard.dismiss();
    } catch (e) {
      Alert.alert('Error', 'No se pudo enviar la transmisión.');
    } finally {
      setSending(false);
    }
  };

  const onPTT = async () => {
    if (textMode || isWeb || !voiceEnabled) return;
    if (!recording) {
      try {
        await recorder.prepareToRecordAsync();
        recorder.record();
        setRecording(true);
      } catch { Alert.alert('Micrófono', 'No se pudo iniciar la grabación.'); }
    } else {
      try {
        setRecording(false);
        await recorder.stop();
        const uri = recorder.uri;
        if (!uri) return;
        setTranscribing(true);
        const res = await apiService.atcTrainerStt(uri);
        setTranscribing(false);
        if (res?.text) await transmit(res.text, false);
      } catch {
        setTranscribing(false);
        Alert.alert('Voz', 'No se pudo transcribir. Intenta de nuevo o usa texto.');
      }
    }
  };

  const playAtis = async () => {
    try {
      const r = await apiService.atcTrainerAtis(sessionId!);
      setObjectives(r.objectives || objectives);
      if (r.audio_base64) playAudio(r.audio_base64);
      else Alert.alert('ATIS', r.text);
    } catch {}
  };

  const swapFreq = () => { setComActive(comStandby); setComStandby(comActive); };
  const autotune = () => setComStandby(expectedFreq);

  const doFinish = async () => {
    setFinishing(true);
    try {
      const r = await apiService.atcTrainerFinish(sessionId!);
      if (r.debrief_status === 'unavailable') {
        Alert.alert('Evaluación', r.message || 'No disponible por ahora. Puedes reintentar.', [
          { text: 'OK', onPress: () => router.replace('/student/atc') },
        ]);
      } else {
        router.replace({ pathname: '/student/atc/debrief', params: { attemptId: r.attempt_id } });
      }
    } catch {
      Alert.alert('Error', 'No se pudo generar la evaluación.');
      setFinishing(false);
    }
  };

  const confirmExit = () => {
    Alert.alert('Salir', 'Si sales ahora el vuelo no contará como completado.', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Terminar y evaluar', onPress: doFinish },
      { text: 'Salir sin guardar', style: 'destructive', onPress: () => router.replace('/student/atc') },
    ]);
  };

  if (loading || !sc) return <SafeAreaView style={styles.container}><ActivityIndicator color={C.atc} style={{ marginTop: 60 }} /></SafeAreaView>;

  const isGeo = sc.map_type === 'faa_charts' && Array.isArray(sc.geo_route) && sc.geo_route.length > 0;
  const g = isGeo ? geoAt(sc.geo_route, progress) : null;
  const p = posAt(sc.route || [{ x: 0.5, y: 0.5 }], progress);
  const spd = held ? 0 : g ? g.spd : p.spd;
  const alt = g ? g.alt : p.alt;
  const hdg = g ? g.hdg : p.hdg;
  const trafficLL = isGeo && sc.geo_traffic?.[0]?.path
    ? [geoAt(sc.geo_traffic[0].path.map((q: any) => ({ ...q, alt_ft: 0, hdg: 0, spd_kt: 0 })), (progress * 1.3) % 1)]
    : [];
  const elapsed = elapsedSec;
  const mmss = `${String(Math.floor(elapsed / 60)).padStart(2, '0')}:${String(elapsed % 60).padStart(2, '0')}`;
  const freqOk = Math.abs(parseFloat(comActive) - parseFloat(expectedFreq)) < 0.0005;
  const canVoice = !isWeb && voiceEnabled;
  const closeChart = sc.close_chart ? {
    uri: apiService.atcTrainerChartUrl(sc.close_chart.name),
    label: sc.close_chart.label,
    minZoom: sc.close_chart.min_zoom ?? 14,
    approx: !!sc.close_chart.approx,
    bounds: sc.close_chart.bounds,
  } : null;
  const switchPanel = (p: Panel) => { Keyboard.dismiss(); setPanel(p); };
  const toVoice = () => { Keyboard.dismiss(); setTextMode(false); };
  const toText = () => setTextMode(true);

  return (
    <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
      {/* Top bar */}
      <View style={styles.topBar}>
        <TouchableOpacity onPress={confirmExit} style={styles.iconBtn}><Ionicons name="close" size={22} color={C.text} /></TouchableOpacity>
        <Text style={styles.topTitle} numberOfLines={1}>{session?.callsign} · {sc.name}</Text>
        <TouchableOpacity testID="atc-pause-btn" onPress={() => setPaused((v) => !v)} style={[styles.pauseBtn, paused && styles.pauseBtnOn]}
          accessibilityLabel={paused ? 'Reanudar' : 'Pausa'}>
          <Ionicons name={paused ? 'play' : 'pause'} size={16} color="#fff" />
          <Text style={styles.pauseText}>{paused ? 'Reanudar' : 'Pausa'}</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={doFinish} style={styles.finishBtn} disabled={finishing}>
          {finishing ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.finishText}>Terminar</Text>}
        </TouchableOpacity>
      </View>

      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : 'height'}>
      {/* HUD */}
      <View style={styles.hud}>
        <TouchableOpacity style={styles.hudItem} onPress={() => setTimeScale((t) => (t === 1 ? 4 : t === 4 ? 16 : 1))}>
          <Text style={styles.hudLabel}>T ·{timeScale}x</Text><Text testID="atc-hud-time" style={[styles.hudValue, paused && { color: C.instr }]}>{paused ? 'PAUSA' : mmss}</Text>
        </TouchableOpacity>
        <Hud label="GS" value={`${spd}`} />
        <Hud label="ALT" value={`${alt}`} />
        <Hud label="HDG" value={`${String(hdg).padStart(3, '0')}°`} />
        <Hud label="FREQ" value={comActive} />
      </View>

      <View style={{ flex: 1 }}>
        {/* Geo map stays mounted (hidden) on other tabs so zoom/pan are preserved */}
        {(panel === 'map' || isGeo) && (
          isGeo ? (
            <View style={[styles.mapWrap, panel !== 'map' && { display: 'none' }]}>
              <ChartMap
                aircraft={{ lat: g!.lat, lon: g!.lon, hdg: g!.hdg }}
                traffic={trafficLL}
                runways={sc.runways || []}
                trail={trail}
                initialCenter={{ lat: g!.lat, lon: g!.lon }}
                initialZoom={sc.initial_zoom ?? 12}
                closeChart={closeChart}
              />
              {/* Flight strip */}
              <View style={styles.flightStrip}>
                <Text style={styles.stripAirport}>{sc.airport?.icao}</Text>
                <View>
                  <Text style={styles.stripOp}>{sc.operation}</Text>
                  <Text style={styles.stripMeta}>ATIS {sc.atis_letter} · RWY {sc.airport?.runway}</Text>
                </View>
              </View>
            </View>
          ) : (
          <View style={styles.mapWrap} onLayout={(e) => setMapSize({ w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height })}>
            <View style={styles.trainingTag}><Text style={styles.trainingTagText}>ENTRENAMIENTO — {sc.airport?.icao}</Text></View>
            <View style={[styles.runway, { left: mapSize.w * 0.22, top: mapSize.h * 0.60, width: mapSize.w * 0.30 }]} />
            <Text style={[styles.rwLabel, { left: mapSize.w * 0.22, top: mapSize.h * 0.60 + 10 }]}>RWY {sc.airport?.runway}</Text>
            {(sc.route || []).map((w: any, i: number) => (
              <View key={i} style={[styles.wp, { left: mapSize.w * w.x - 3, top: mapSize.h * w.y - 3 }]} />
            ))}
            <View style={[styles.ownAc, { left: mapSize.w * p.x - 10, top: mapSize.h * p.y - 10 }]}>
              <Ionicons name="navigate" size={20} color={C.pilot} style={{ transform: [{ rotate: `${(p.hdg || 0) - 45}deg` }] }} />
            </View>
          </View>
          )
        )}

        {panel === 'radio' && (
          <ScrollView contentContainerStyle={{ padding: 14 }} keyboardShouldPersistTaps="handled" keyboardDismissMode="on-drag">
            {/* COM radio */}
            <View style={styles.radioPanel}>
              <Text style={styles.panelLabel}>COM1</Text>
              <View style={styles.freqRow}>
                <View style={styles.freqBox}>
                  <Text style={styles.freqTag}>ACTIVA</Text>
                  <Text style={[styles.freqVal, { color: freqOk ? C.green : C.atc }]}>{comActive}</Text>
                </View>
                <TouchableOpacity testID="atc-swap-btn" style={styles.swapBtn} onPress={swapFreq}><Ionicons name="swap-horizontal" size={22} color={C.text} /></TouchableOpacity>
                <View style={styles.freqBox}>
                  <Text style={styles.freqTag}>STANDBY</Text>
                  <Text style={[styles.freqVal, { color: C.dim }]}>{comStandby}</Text>
                </View>
              </View>
              <View style={styles.expectRow}>
                <Ionicons name={freqOk ? 'checkmark-circle' : 'alert-circle'} size={14} color={freqOk ? C.green : C.instr} />
                <Text style={[styles.expectText, { color: freqOk ? C.green : C.instr }]}>
                  {freqOk ? `Sintonizado: ${expectedFacility}` : `${expectedFacility} está en ${expectedFreq}`}
                </Text>
              </View>
              {/* keypad to edit standby */}
              <Keypad value={comStandby} onChange={setComStandby} />
              <TouchableOpacity testID="atc-autotune-btn" style={styles.autotuneBtn} onPress={autotune}>
                <Ionicons name="flash" size={16} color="#fff" />
                <Text style={styles.autotuneText}>Autotune standby ({expectedFreq})</Text>
              </TouchableOpacity>
              <TouchableOpacity testID="atc-atis-btn" style={styles.atisBtn} onPress={playAtis}>
                <Ionicons name="volume-high" size={16} color={C.atc} />
                <Text style={styles.atisText}>ATIS ({sc.frequencies?.ATIS}) — escuchar / repetir</Text>
              </TouchableOpacity>
            </View>

            {/* Transponder */}
            <View style={styles.radioPanel}>
              <Text style={styles.panelLabel}>TRANSPONDEDOR</Text>
              <Text style={styles.xpdrVal}>{xpdr}</Text>
              <Keypad value={xpdr} onChange={(v) => setXpdr(v.replace('.', '').slice(0, 4))} digitsOnly />
              <View style={styles.xpdrBtns}>
                <TouchableOpacity style={styles.xpdrBtn} onPress={() => { setXpdr('1200'); apiService.atcTrainerTransponder(sessionId!, '1200'); }}>
                  <Text style={styles.xpdrBtnText}>VFR 1200</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.xpdrBtn} onPress={() => { apiService.atcTrainerTransponder(sessionId!, xpdr, true); Alert.alert('IDENT', 'IDENT enviado.'); }}>
                  <Text style={styles.xpdrBtnText}>IDENT</Text>
                </TouchableOpacity>
              </View>
            </View>
          </ScrollView>
        )}

        {panel === 'logs' && (
          <ScrollView contentContainerStyle={{ padding: 14 }} keyboardShouldPersistTaps="handled" keyboardDismissMode="on-drag">
            <Text style={styles.panelLabel}>OBJETIVOS</Text>
            {objectives.map((o) => (
              <View key={o.id} style={styles.objItem}>
                <Ionicons name={STATUS_ICON[o.status] || 'ellipse-outline'} size={18} color={STATUS_COLOR[o.status] || C.dim} />
                <Text style={[styles.objItemText, { color: o.status === 'done' ? C.green : C.text }]}>{o.title}</Text>
              </View>
            ))}
            <Text style={[styles.panelLabel, { marginTop: 16 }]}>COMUNICACIONES</Text>
            {transcript.length === 0 && <Text style={styles.emptyLog}>Aún no hay transmisiones. Obtén el ATIS y haz tu primera llamada.</Text>}
            {transcript.map((m, i) => (
              <View key={i} style={styles.logItem}>
                <Text style={[styles.logRole, { color: m.role === 'pilot' ? C.pilot : m.role === 'atc' ? C.atc : C.instr }]}>
                  {m.role === 'pilot' ? 'PILOTO' : m.role === 'atc' ? (m.facility || 'ATC') : 'INSTRUCTOR'}
                </Text>
                <Text style={styles.logText}>{m.text}</Text>
              </View>
            ))}
          </ScrollView>
        )}
      </View>

      {/* PTT / text input */}
      <View style={styles.inputBar}>
        {(textMode || !canVoice) ? (
          <>
            {canVoice && (
              <TouchableOpacity testID="atc-to-voice" style={styles.textToggle} onPress={toVoice} accessibilityLabel="Usar micrófono">
                <Ionicons name="mic" size={20} color={C.pilot} />
              </TouchableOpacity>
            )}
            <TextInput
              testID="atc-msg-input"
              style={styles.msgInput}
              value={message}
              onChangeText={setMessage}
              placeholder="Escribe tu transmisión…"
              placeholderTextColor={C.dim}
              returnKeyType="send"
              blurOnSubmit
              onSubmitEditing={() => transmit(message, true)}
            />
            {kbVisible && (
              <TouchableOpacity testID="atc-hide-kb" style={styles.textToggle} onPress={Keyboard.dismiss} accessibilityLabel="Ocultar teclado">
                <Ionicons name="chevron-down" size={22} color={C.text} />
              </TouchableOpacity>
            )}
            <TouchableOpacity testID="atc-send-btn" style={styles.sendBtn} onPress={() => transmit(message, true)} disabled={sending || !message.trim()}>
              {sending ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="send" size={20} color="#fff" />}
            </TouchableOpacity>
          </>
        ) : (
          <>
            <TouchableOpacity
              style={[styles.pttBtn, recording && styles.pttRec]}
              onPress={onPTT}
              disabled={sending || transcribing}
            >
              {transcribing || sending ? <ActivityIndicator color="#fff" /> : (
                <>
                  <Ionicons name="mic" size={22} color="#fff" />
                  <Text style={styles.pttText}>{recording ? 'Toca para ENVIAR' : 'Toca para HABLAR'}</Text>
                </>
              )}
            </TouchableOpacity>
            <TouchableOpacity testID="atc-to-text" style={styles.textToggle} onPress={toText}>
              <Ionicons name="text" size={20} color={C.dim} />
            </TouchableOpacity>
          </>
        )}
      </View>
      </KeyboardAvoidingView>

      {/* Bottom nav (hidden while typing so the field stays visible) */}
      {!kbVisible && (
      <View style={styles.nav}>
        <NavBtn icon="map" label="Mapa" active={panel === 'map'} onPress={() => switchPanel('map')} />
        <NavBtn icon="radio" label="Radio" active={panel === 'radio'} onPress={() => switchPanel('radio')} />
        <NavBtn icon="list" label="Logs" active={panel === 'logs'} onPress={() => switchPanel('logs')} />
      </View>
      )}
    </SafeAreaView>
  );
}

const Hud = ({ label, value }: { label: string; value: string }) => (
  <View style={styles.hudItem}><Text style={styles.hudLabel}>{label}</Text><Text style={styles.hudValue}>{value}</Text></View>
);
const NavBtn = ({ icon, label, active, onPress }: any) => (
  <TouchableOpacity testID={`atc-nav-${String(label).toLowerCase()}`} style={styles.navBtn} onPress={onPress}>
    <Ionicons name={icon} size={22} color={active ? C.atc : C.dim} />
    <Text style={[styles.navLabel, { color: active ? C.atc : C.dim }]}>{label}</Text>
  </TouchableOpacity>
);
const Keypad = ({ value, onChange, digitsOnly }: { value: string; onChange: (v: string) => void; digitsOnly?: boolean }) => {
  const keys = ['1', '2', '3', '4', '5', '6', '7', '8', '9', digitsOnly ? '' : '.', '0', '⌫'];
  const press = (k: string) => {
    if (k === '') return;
    if (k === '⌫') onChange(value.slice(0, -1));
    else onChange((value + k));
  };
  return (
    <View style={styles.keypad}>
      {keys.map((k, i) => (
        <TouchableOpacity key={i} style={[styles.key, k === '' && { opacity: 0 }]} onPress={() => press(k)} disabled={k === ''}>
          <Text style={styles.keyText}>{k}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: C.bg },
  topBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 10, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: C.border },
  iconBtn: { padding: 6 },
  topTitle: { color: C.text, fontSize: 14, fontWeight: '600', flex: 1, marginHorizontal: 8 },
  finishBtn: { backgroundColor: C.red, paddingHorizontal: 14, paddingVertical: 8, borderRadius: 8 },
  pauseBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#1A2230', paddingHorizontal: 10, minHeight: 36, borderRadius: 8, marginRight: 8, borderWidth: 1, borderColor: C.border },
  pauseBtnOn: { backgroundColor: C.instr, borderColor: C.instr },
  pauseText: { color: '#fff', fontWeight: '700', fontSize: 12 },
  finishText: { color: '#fff', fontWeight: '700', fontSize: 13 },
  hud: { flexDirection: 'row', backgroundColor: C.card, borderBottomWidth: 1, borderBottomColor: C.border },
  hudItem: { flex: 1, alignItems: 'center', paddingVertical: 8 },
  hudLabel: { color: C.dim, fontSize: 10, fontWeight: '700' },
  hudValue: { color: C.text, fontSize: 15, fontWeight: '700', marginTop: 2 },
  mapWrap: { flex: 1, backgroundColor: '#070B10', margin: 10, borderRadius: 12, borderWidth: 1, borderColor: C.border, overflow: 'hidden' },
  flightStrip: { position: 'absolute', bottom: 8, left: 8, flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: 'rgba(10,14,20,0.85)', paddingHorizontal: 10, paddingVertical: 8, borderRadius: 8, borderLeftWidth: 3, borderLeftColor: C.atc },
  stripAirport: { color: C.pilot, fontSize: 18, fontWeight: '800' },
  stripOp: { color: C.text, fontSize: 13, fontWeight: '700' },
  stripMeta: { color: C.dim, fontSize: 11, marginTop: 1 },
  trainingTag: { position: 'absolute', top: 8, left: 8, backgroundColor: 'rgba(255,152,0,0.15)', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 5, zIndex: 5 },
  trainingTagText: { color: C.instr, fontSize: 10, fontWeight: '700' },
  runway: { position: 'absolute', height: 10, backgroundColor: '#3A4656', borderRadius: 2, transform: [{ rotate: '0deg' }] },
  rwLabel: { position: 'absolute', color: C.dim, fontSize: 10, fontWeight: '600' },
  wp: { position: 'absolute', width: 6, height: 6, borderRadius: 3, backgroundColor: '#2A3A4F' },
  traffic: { position: 'absolute', width: 12, height: 12, borderRadius: 6, backgroundColor: C.red, borderWidth: 1, borderColor: '#fff' },
  ownAc: { position: 'absolute', width: 20, height: 20, alignItems: 'center', justifyContent: 'center' },
  mapLegend: { position: 'absolute', bottom: 8, right: 8, gap: 4 },
  legRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  dot: { width: 10, height: 10, borderRadius: 5 },
  legText: { color: C.dim, fontSize: 11 },
  radioPanel: { backgroundColor: C.card, borderRadius: 12, padding: 14, marginBottom: 14, borderWidth: 1, borderColor: C.border },
  panelLabel: { color: C.atc, fontSize: 12, fontWeight: '700', letterSpacing: 0.5, marginBottom: 10 },
  freqRow: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  freqBox: { flex: 1, backgroundColor: '#070B10', borderRadius: 10, padding: 12, alignItems: 'center' },
  freqTag: { color: C.dim, fontSize: 10, fontWeight: '700' },
  freqVal: { fontSize: 24, fontWeight: '800', marginTop: 4, letterSpacing: 1 },
  swapBtn: { padding: 10, backgroundColor: '#1A2230', borderRadius: 10 },
  expectRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 10 },
  expectText: { fontSize: 12, fontWeight: '600' },
  keypad: { flexDirection: 'row', flexWrap: 'wrap', marginTop: 12, gap: 6 },
  key: { width: '31%', backgroundColor: '#1A2230', paddingVertical: 14, borderRadius: 8, alignItems: 'center' },
  keyText: { color: C.text, fontSize: 18, fontWeight: '700' },
  autotuneBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: C.atc, paddingVertical: 12, borderRadius: 10, marginTop: 12 },
  autotuneText: { color: '#fff', fontWeight: '700', fontSize: 13 },
  atisBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, paddingVertical: 12, borderRadius: 10, marginTop: 10, borderWidth: 1, borderColor: C.atc },
  atisText: { color: C.atc, fontWeight: '600', fontSize: 13 },
  xpdrVal: { color: C.green, fontSize: 32, fontWeight: '800', textAlign: 'center', letterSpacing: 4 },
  xpdrBtns: { flexDirection: 'row', gap: 10, marginTop: 12 },
  xpdrBtn: { flex: 1, backgroundColor: '#1A2230', paddingVertical: 12, borderRadius: 10, alignItems: 'center' },
  xpdrBtnText: { color: C.text, fontWeight: '700', fontSize: 13 },
  objItem: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 7 },
  objItemText: { fontSize: 14, fontWeight: '500' },
  emptyLog: { color: C.dim, fontSize: 13, fontStyle: 'italic', marginTop: 6 },
  logItem: { backgroundColor: C.card, borderRadius: 10, padding: 10, marginTop: 8, borderWidth: 1, borderColor: C.border },
  logRole: { fontSize: 11, fontWeight: '700', marginBottom: 3 },
  logText: { color: C.text, fontSize: 14, lineHeight: 19 },
  inputBar: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 10, borderTopWidth: 1, borderTopColor: C.border },
  msgInput: { flex: 1, backgroundColor: C.card, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 10, color: C.text, fontSize: 15, maxHeight: 100, borderWidth: 1, borderColor: C.border },
  sendBtn: { width: 48, height: 48, borderRadius: 24, backgroundColor: C.pilot, alignItems: 'center', justifyContent: 'center' },
  pttBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 10, backgroundColor: C.pilot, paddingVertical: 16, borderRadius: 12, minHeight: 56 },
  pttRec: { backgroundColor: C.red },
  pttText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  textToggle: { width: 48, height: 48, borderRadius: 24, backgroundColor: C.card, alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: C.border },
  nav: { flexDirection: 'row', borderTopWidth: 1, borderTopColor: C.border, backgroundColor: C.card },
  navBtn: { flex: 1, alignItems: 'center', paddingVertical: 10, gap: 3 },
  navLabel: { fontSize: 11, fontWeight: '600' },
});
