import React, { useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, TextInput, Platform, Alert, Linking } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useLocalSearchParams } from 'expo-router';
import { AudioModule, useAudioRecorder, RecordingPresets, setAudioModeAsync, createAudioPlayer, AudioPlayer } from 'expo-audio';
import { apiService } from '../../../src/utils/api';
import { useAppStore } from '../../../src/store/appStore';
import { getPack, chartUri, savedScenario } from '../../../src/utils/atcPack';
import ChartViewer from '../../../src/components/ChartViewer';

const C = { bg: '#0A0E14', card: '#121823', border: '#1E2A3A', atc: '#2196F3', pilot: '#00BCD4', text: '#E8EEF5', dim: '#8A99AD', green: '#4CAF50', amber: '#FF9800' };

type MicTest = 'idle' | 'recording' | 'playing' | 'ok' | 'denied' | 'blocked' | 'error';
const MIC_TEST_MS = 3000;

export default function Briefing() {
  const { scenarioId, icao } = useLocalSearchParams<{ scenarioId: string; icao?: string }>();
  const { accessCode } = useAppStore();
  const [sc, setSc] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [aircraft, setAircraft] = useState('Cessna 172');
  const [aircraftList, setAircraftList] = useState<any[]>([]);
  const [callsign, setCallsign] = useState('N428AE');
  const [mode, setMode] = useState<'guided' | 'evaluation'>('guided');
  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const [textMode, setTextMode] = useState(false);
  const [micGranted, setMicGranted] = useState(false);
  const [micTest, setMicTest] = useState<MicTest>('idle');
  const [starting, setStarting] = useState(false);
  const [packSaved, setPackSaved] = useState(false);
  const [viewer, setViewer] = useState<{ uri: string; title: string } | null>(null);
  const [traffic, setTraffic] = useState<'none' | 'low' | 'medium' | 'high'>('low');
  const isWeb = Platform.OS === 'web';
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const testPlayer = useRef<AudioPlayer | null>(null);

  useEffect(() => () => { try { testPlayer.current?.remove(); } catch {} }, []);

  useEffect(() => {
    (async () => {
      const pack = icao ? await getPack(icao) : null;
      if (accessCode) apiService.atcTrainerTrafficLevel(accessCode).then((r) => r?.level && setTraffic(r.level)).catch(() => {});
      setPackSaved(!!pack);
      try {
        const [detail, cfg] = await Promise.all([apiService.atcTrainerScenario(scenarioId!), apiService.atcTrainerConfig()]);
        setSc(detail);
        setAircraftList(cfg.aircraft || []);
        setVoiceEnabled(!!cfg.voice_enabled);
        if (!cfg.voice_enabled || isWeb) setTextMode(true);
      } catch {
        // Offline: briefing + charts come from the copy saved on the phone
        const local = savedScenario(pack, scenarioId!);
        if (local) { setSc(local); setTextMode(true); }
      } finally { setLoading(false); }
    })();
  }, [scenarioId]);

  // Local-only mic test: record ~3 s, play it back. Nothing is uploaded or saved.
  const runMicTest = async () => {
    if (micTest === 'recording' || micTest === 'playing') return;
    try {
      let perm = await AudioModule.getRecordingPermissionsAsync();
      if (!perm.granted) {
        if (!perm.canAskAgain) { setMicTest('blocked'); return; }
        perm = await AudioModule.requestRecordingPermissionsAsync();
        if (!perm.granted) { setMicTest(perm.canAskAgain ? 'denied' : 'blocked'); return; }
      }
      setMicGranted(true);
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
      setMicTest('recording');
      await new Promise((r) => setTimeout(r, MIC_TEST_MS));
      await recorder.stop();
      const uri = recorder.uri;
      if (!uri) { setMicTest('error'); return; }
      await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
      try { testPlayer.current?.remove(); } catch {}
      const p = createAudioPlayer({ uri });
      testPlayer.current = p;
      setMicTest('playing');
      p.play();
      const sub = p.addListener('playbackStatusUpdate', (st: any) => {
        if (st?.didJustFinish) { sub.remove(); setMicTest('ok'); setTextMode(false); }
      });
      // Safety net if the finish event never fires
      setTimeout(() => setMicTest((m) => (m === 'playing' ? 'ok' : m)), MIC_TEST_MS + 2500);
    } catch {
      setMicTest('error');
    }
  };

  const micLabel: Record<MicTest, string> = {
    idle: 'Probar micrófono (graba 3 s y lo reproduce)',
    recording: 'Grabando… habla ahora',
    playing: 'Reproduciendo tu grabación…',
    ok: 'Micrófono listo · probar de nuevo',
    denied: 'Permiso denegado · tocar para reintentar',
    blocked: 'Micrófono bloqueado',
    error: 'No se pudo probar · tocar para reintentar',
  };

  const start = async () => {
    if (!accessCode) return;
    if (!callsign.trim()) { Alert.alert('Callsign', 'Ingresa tu matrícula/callsign.'); return; }
    setStarting(true);
    try {
      const session = await apiService.atcTrainerCreateSession({
        access_code: accessCode, scenario_id: scenarioId!,
        callsign: callsign.trim().toUpperCase(), aircraft_type: aircraft,
        mode, text_mode: textMode || isWeb || !voiceEnabled, radio_realism: true, traffic_level: traffic,
      });
      router.replace({ pathname: '/student/atc/session', params: { sessionId: session.id, scenarioId: scenarioId!, icao: sc.airport_icao } });
    } catch (e: any) {
      Alert.alert('Error', 'No se pudo iniciar la sesión. Verifica tu conexión.');
      setStarting(false);
    }
  };

  if (loading) return <SafeAreaView style={styles.container}><ActivityIndicator color={C.atc} style={{ marginTop: 60 }} /></SafeAreaView>;
  if (!sc) return <SafeAreaView style={styles.container}><Text style={styles.err}>Escenario no disponible</Text></SafeAreaView>;
  // One chart of each kind (the detailed sectional, not the wide overview)
  const charts = CHART_ORDER.map((k) => (sc.charts || []).filter((c: any) => c.kind === k).pop()).filter(Boolean);

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.iconBtn}><Ionicons name="arrow-back" size={22} color={C.text} /></TouchableOpacity>
        <Text style={styles.title} numberOfLines={1}>Briefing</Text>
        <View style={{ width: 38 }} />
      </View>

      <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 40 }}>
        <Text style={styles.scName}>{sc.name}</Text>
        <Text style={styles.brief}>{sc.briefing}</Text>

        <Section title="Aeropuerto de entrenamiento">
          <Row k="Campo" v={`${sc.airport?.name} (${sc.airport?.icao})`} />
          <Row k="Pista activa" v={sc.airport?.runway} />
          <Row k="Altitud de circuito" v={`${sc.airport?.pattern_alt_ft} ft`} />
          <Row k="Meteorología" v={sc.weather} />
          <Row k={sc.wx_key || 'ATIS'} v={sc.atis_letter ? `Información ${sc.atis_letter}` : `${sc.frequencies?.[sc.wx_key]} MHz`} />
        </Section>

        <Section title="Frecuencias">
          {sc.frequencies && Object.entries(sc.frequencies).map(([k, v]: any) => (
            <Row key={k} k={k} v={`${v} MHz`} />
          ))}
        </Section>

        <Section title="Cartas">
          {charts.map((c: any) => (
            <TouchableOpacity key={c.name} testID={`atc-chart-${c.kind}`} style={styles.chartRow}
              onPress={() => setViewer({ uri: chartUri(sc.airport_icao, c, packSaved), title: `${sc.airport_icao} · ${c.label}` })}>
              <Ionicons name={CHART_ICON[c.kind] || 'map-outline'} size={20} color={C.atc} />
              <View style={{ flex: 1 }}>
                <Text style={styles.objTitle}>{CHART_NAME[c.kind] || c.label}</Text>
                <Text style={styles.objDetail}>{c.label}</Text>
              </View>
              <Ionicons name="expand-outline" size={18} color={C.dim} />
            </TouchableOpacity>
          ))}
          <Text style={styles.micHint}>{packSaved ? 'Guardadas en el teléfono: se abren sin conexión.' : 'Se cargan en línea.'} Solo para entrenamiento.</Text>
        </Section>

        <Section title="Objetivos">
          {(sc.objectives || []).map((o: any, i: number) => (
            <View key={o.id} style={styles.objRow}>
              <View style={styles.objNum}><Text style={styles.objNumText}>{i + 1}</Text></View>
              <View style={{ flex: 1 }}>
                <Text style={styles.objTitle}>{o.title}</Text>
                <Text style={styles.objDetail}>{o.detail}</Text>
              </View>
            </View>
          ))}
        </Section>

        <Section title="Configuración">
          <Text style={styles.label}>Aeronave</Text>
          <View style={styles.chipRow}>
            {aircraftList.map((a) => (
              <TouchableOpacity key={a.type} style={[styles.chip, aircraft === a.type && styles.chipActive]} onPress={() => setAircraft(a.type)}>
                <Text style={[styles.chipText, aircraft === a.type && styles.chipTextActive]}>{a.type}</Text>
              </TouchableOpacity>
            ))}
          </View>
          <Text style={styles.label}>Callsign (matrícula)</Text>
          <TextInput style={styles.input} value={callsign} onChangeText={setCallsign} autoCapitalize="characters" maxLength={10} placeholder="N428AE" placeholderTextColor={C.dim} />
          <Text style={styles.label}>Modo</Text>
          <View style={styles.chipRow}>
            <TouchableOpacity style={[styles.chip, mode === 'guided' && styles.chipActive]} onPress={() => setMode('guided')}>
              <Text style={[styles.chipText, mode === 'guided' && styles.chipTextActive]}>Guiado</Text>
            </TouchableOpacity>
            <TouchableOpacity style={[styles.chip, mode === 'evaluation' && styles.chipActive]} onPress={() => setMode('evaluation')}>
              <Text style={[styles.chipText, mode === 'evaluation' && styles.chipTextActive]}>Evaluación</Text>
            </TouchableOpacity>
          </View>
          <Text style={styles.label}>Tráfico en la frecuencia</Text>
          <View style={styles.chipRow}>
            {TRAFFIC_OPTS.map(([k, l]) => (
              <TouchableOpacity key={k} testID={`atc-traffic-${k}`} style={[styles.chip, traffic === k && styles.chipActive]} onPress={() => setTraffic(k)}>
                <Text style={[styles.chipText, traffic === k && styles.chipTextActive]}>{l}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </Section>

        <Section title="Audio y micrófono">
          {!voiceEnabled ? (
            <View style={styles.noticeBox}>
              <Ionicons name="text" size={18} color={C.amber} />
              <Text style={styles.noticeText}>La voz (ElevenLabs) aún no está configurada. Entrenarás en modo texto; el controlador aparece escrito.</Text>
            </View>
          ) : isWeb ? (
            <View style={styles.noticeBox}>
              <Ionicons name="desktop-outline" size={18} color={C.amber} />
              <Text style={styles.noticeText}>En la vista web se usa modo texto. La voz y el micrófono se prueban en la app del teléfono.</Text>
            </View>
          ) : (
            <>
              <Text style={styles.micHint}>Se usa el micrófono solo para hablar con el controlador. La prueba se queda en tu teléfono: no se sube ni se guarda.</Text>
              <TouchableOpacity testID="atc-mic-test" style={[styles.audioBtn, micTest === 'ok' && styles.audioBtnOk, micTest === 'recording' && styles.audioBtnRec]}
                onPress={runMicTest} disabled={micTest === 'recording' || micTest === 'playing'}>
                {micTest === 'recording' || micTest === 'playing'
                  ? <ActivityIndicator size="small" color={micTest === 'recording' ? '#F44336' : C.atc} />
                  : <Ionicons name={micTest === 'ok' ? 'checkmark-circle' : micGranted ? 'mic' : 'mic-outline'} size={20} color={micTest === 'ok' ? C.green : C.atc} />}
                <Text style={[styles.audioBtnText, micTest === 'ok' && { color: C.green }]}>{micLabel[micTest]}</Text>
              </TouchableOpacity>
              {micTest === 'blocked' && (
                <View style={styles.noticeBox}>
                  <Ionicons name="lock-closed" size={18} color={C.amber} />
                  <View style={{ flex: 1 }}>
                    <Text style={styles.noticeText}>El permiso del micrófono está bloqueado. Actívalo en Ajustes o entrena en modo texto.</Text>
                    <TouchableOpacity style={styles.settingsBtn} onPress={() => Linking.openSettings()}>
                      <Text style={styles.settingsBtnText}>Abrir Ajustes</Text>
                    </TouchableOpacity>
                  </View>
                </View>
              )}
              <TouchableOpacity style={styles.textModeRow} onPress={() => setTextMode((v) => !v)}>
                <Ionicons name={textMode ? 'checkbox' : 'square-outline'} size={20} color={textMode ? C.atc : C.dim} />
                <Text style={styles.textModeText}>Usar modo texto (sin micrófono)</Text>
              </TouchableOpacity>
            </>
          )}
        </Section>

        <TouchableOpacity testID="atc-start-btn" style={styles.startBtn} onPress={start} disabled={starting}>
          {starting ? <ActivityIndicator color="#fff" /> : (<><Ionicons name="play" size={20} color="#fff" /><Text style={styles.startBtnText}>Comenzar sesión</Text></>)}
        </TouchableOpacity>
      </ScrollView>
      <ChartViewer visible={!!viewer} uri={viewer?.uri || null} title={viewer?.title || ''} onClose={() => setViewer(null)} />
    </SafeAreaView>
  );
}

const CHART_ICON: Record<string, any> = { sectional: 'map-outline', airport_diagram: 'grid-outline', aerial: 'image-outline', approach: 'trending-down-outline', tac: 'map-outline' };
const CHART_NAME: Record<string, string> = { sectional: 'Seccional', airport_diagram: 'Diagrama del aeropuerto', aerial: 'Aeropuerto (vista aérea)', approach: 'Aproximación', tac: 'Área terminal (TAC)' };
const TRAFFIC_OPTS: ['none' | 'low' | 'medium' | 'high', string][] = [['none', 'Sin tráfico'], ['low', 'Poco'], ['medium', 'Medio'], ['high', 'Mucho']];
const CHART_ORDER = ['sectional', 'tac', 'airport_diagram', 'aerial', 'approach'];

const Section = ({ title, children }: any) => (
  <View style={styles.section}>
    <Text style={styles.sectionTitle}>{title}</Text>
    {children}
  </View>
);
const Row = ({ k, v }: { k: string; v: string }) => (
  <View style={styles.row}><Text style={styles.rowK}>{k}</Text><Text style={styles.rowV}>{v}</Text></View>
);

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: C.bg },
  err: { color: C.dim, textAlign: 'center', marginTop: 60 },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: C.border },
  iconBtn: { padding: 8 },
  title: { color: C.text, fontSize: 18, fontWeight: '700' },
  scName: { color: C.text, fontSize: 20, fontWeight: '700', marginBottom: 8 },
  brief: { color: C.dim, fontSize: 14, lineHeight: 20, marginBottom: 8 },
  section: { backgroundColor: C.card, borderRadius: 14, padding: 14, marginTop: 14, borderWidth: 1, borderColor: C.border },
  sectionTitle: { color: C.atc, fontSize: 13, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.5, marginBottom: 10 },
  row: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 5, gap: 10 },
  rowK: { color: C.dim, fontSize: 13 },
  rowV: { color: C.text, fontSize: 13, fontWeight: '600', flex: 1, textAlign: 'right' },
  objRow: { flexDirection: 'row', gap: 10, paddingVertical: 7 },
  objNum: { width: 24, height: 24, borderRadius: 12, backgroundColor: C.atc, alignItems: 'center', justifyContent: 'center' },
  objNumText: { color: '#fff', fontWeight: '700', fontSize: 12 },
  objTitle: { color: C.text, fontSize: 14, fontWeight: '600' },
  objDetail: { color: C.dim, fontSize: 12, marginTop: 2 },
  label: { color: C.dim, fontSize: 12, marginTop: 10, marginBottom: 6, fontWeight: '600' },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { paddingHorizontal: 14, paddingVertical: 10, borderRadius: 10, backgroundColor: '#1A2230', borderWidth: 1, borderColor: C.border },
  chipActive: { backgroundColor: C.atc, borderColor: C.atc },
  chipText: { color: C.dim, fontSize: 13, fontWeight: '600' },
  chipTextActive: { color: '#fff' },
  input: { backgroundColor: '#1A2230', borderRadius: 10, paddingHorizontal: 14, paddingVertical: 12, color: C.text, fontSize: 16, fontWeight: '700', letterSpacing: 2, borderWidth: 1, borderColor: C.border },
  noticeBox: { flexDirection: 'row', gap: 10, alignItems: 'flex-start', backgroundColor: 'rgba(255,152,0,0.08)', padding: 12, borderRadius: 10 },
  noticeText: { color: C.amber, fontSize: 13, flex: 1, lineHeight: 18 },
  audioBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: '#1A2230', paddingVertical: 14, borderRadius: 10, borderWidth: 1, borderColor: C.border },
  audioBtnOk: { borderColor: C.green },
  audioBtnRec: { borderColor: '#F44336' },
  micHint: { color: C.dim, fontSize: 12, lineHeight: 17, marginBottom: 10 },
  settingsBtn: { alignSelf: 'flex-start', marginTop: 8, backgroundColor: C.amber, paddingHorizontal: 14, paddingVertical: 10, borderRadius: 8 },
  settingsBtnText: { color: '#000', fontWeight: '700', fontSize: 13 },
  audioBtnText: { color: C.atc, fontSize: 14, fontWeight: '600' },
  chartRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 10, minHeight: 48, borderBottomWidth: 1, borderBottomColor: C.border },
  textModeRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 12 },
  textModeText: { color: C.text, fontSize: 14 },
  startBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 10, backgroundColor: C.green, paddingVertical: 16, borderRadius: 12, marginTop: 20 },
  startBtnText: { color: '#fff', fontSize: 16, fontWeight: '700' },
});
