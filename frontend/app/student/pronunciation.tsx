/**
 * Pronunciation practice of a level: the student says each phrase aloud, the backend scores it
 * with Azure pronunciation assessment, and we show every word in green / amber / red with a
 * concrete tip in Spanish for the sound to fix.
 */
import React, { useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useLocalSearchParams } from 'expo-router';
import {
  AudioModule, AudioPlayer, RecordingPresets, createAudioPlayer, setAudioModeAsync, useAudioRecorder,
} from 'expo-audio';
import { useAppStore } from '../../src/store/appStore';
import { apiService } from '../../src/utils/api';
import { nextControllerVoice } from '../../src/utils/controllerVoice';
import { P, FACILITY_LABEL } from '../../src/utils/pathLevels';

interface Phrase { id: string; en: string; es: string; facility: string; best: number | null }
interface Phon { p: string; label: string; score: number; heard: string | null }
interface Tip { title: string; steps: string[]; pairs: string[]; focus?: string; heard?: string | null }
interface Word { word: string; score: number; level: 'good' | 'ok' | 'bad'; error: string; phonemes: Phon[]; tip_key: string | null; tip: Tip | null }
interface Result {
  ok: boolean; reason?: string; message?: string;
  score: number; accuracy: number; fluency: number; completeness: number; heard_text: string;
  words: Word[]; tips: { key: string; title: string; words: string[] }[];
}
type Phase = 'loading' | 'error' | 'list' | 'practice' | 'analyzing' | 'result' | 'fix' | 'summary';

const MAX_SECONDS = 15;
const BARS = 22;
const RED = '#E0645A';
const LV = {
  good: { bg: P.greenBg, fg: P.greenInk, dot: P.green },
  ok: { bg: P.amberBg, fg: '#FFE2A8', dot: P.amber },
  bad: { bg: P.redBg, fg: P.redText, dot: RED },
};
const ROLE: Record<string, string> = { ground: 'GROUND TE DICE', tower: 'LA TORRE TE DICE', approach: 'APROXIMACIÓN TE DICE', atis: 'EL ATIS DICE' };

export default function PronunciationScreen() {
  const { sectionId, name } = useLocalSearchParams<{ sectionId: string; name?: string }>();
  const { accessCode } = useAppStore();
  const [phase, setPhase] = useState<Phase>('loading');
  const [phrases, setPhrases] = useState<Phrase[]>([]);
  const [configured, setConfigured] = useState(true);
  const [queue, setQueue] = useState<number[]>([]);    // indexes of phrases in this run
  const [pos, setPos] = useState(0);                   // position in queue
  const [results, setResults] = useState<Record<string, Result>>({});
  const [result, setResult] = useState<Result | null>(null);
  const [fixWord, setFixWord] = useState<number>(-1);
  const [recording, setRecording] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [bars, setBars] = useState<number[]>(Array(BARS).fill(0));
  const [notice, setNotice] = useState('');
  const [lastUri, setLastUri] = useState('');

  const recorder = useAudioRecorder({ ...RecordingPresets.HIGH_QUALITY, isMeteringEnabled: true });
  const player = useRef<AudioPlayer | null>(null);
  const [voice] = useState(nextControllerVoice); // one controller voice for the whole practice
  const tick = useRef<any>(null);
  const startedAt = useRef(0);

  const phrase = phrases[queue[pos]];

  // ---------- load ----------
  const load = async () => {
    if (!sectionId || !accessCode) return;
    try {
      const data = await apiService.getPronunciation(sectionId, accessCode);
      setPhrases(data.phrases || []);
      setConfigured(!!data.configured);
      setPhase('list');
    } catch {
      setPhase('error');
    }
  };
  useEffect(() => { load(); }, [sectionId, accessCode]);

  useEffect(() => () => {
    stopPlayer();
    if (tick.current) clearInterval(tick.current);
    try { if (recorder.isRecording) recorder.stop(); } catch {}
  }, []);

  // ---------- audio out ----------
  const stopPlayer = () => {
    try { player.current?.pause(); player.current?.remove(); } catch {}
    player.current = null;
  };
  const play = async (uri: string, rate = 1) => {
    if (recording) return;
    stopPlayer();
    try {
      await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
      const p = createAudioPlayer({ uri });
      player.current = p;
      if (rate !== 1) { try { p.setPlaybackRate(rate, 'high'); } catch {} }
      p.play();
    } catch {}
  };
  const say = (text: string, rate = 1, facility = 'ground') => play(apiService.getPhraseAudioUrl(text, facility, false, voice), rate);

  // ---------- recording ----------
  const startRec = async () => {
    if (!configured) return;
    stopPlayer();
    setNotice('');
    try {
      const { status } = await AudioModule.requestRecordingPermissionsAsync();
      if (status !== 'granted') {
        setNotice('Necesitamos acceso al micrófono para escucharte.');
        return;
      }
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
      startedAt.current = Date.now();
      setRecording(true);
      setElapsed(0);
      setBars(Array(BARS).fill(0));
      tick.current = setInterval(() => {
        const secs = (Date.now() - startedAt.current) / 1000;
        setElapsed(secs);
        let lvl = 0.15 + Math.random() * 0.25;
        try {
          const m = recorder.getStatus().metering;
          if (typeof m === 'number') lvl = Math.max(0.06, Math.min(1, (m + 55) / 50));
        } catch {}
        setBars((b) => [...b.slice(1), lvl]);
        if (secs >= MAX_SECONDS) stopRec();
      }, 110);
    } catch (e) {
      setNotice('No se pudo usar el micrófono. Intenta de nuevo.');
      setRecording(false);
    }
  };

  const stopRec = async () => {
    if (tick.current) { clearInterval(tick.current); tick.current = null; }
    const secs = (Date.now() - startedAt.current) / 1000;
    setRecording(false);
    let uri = '';
    try {
      await recorder.stop();
      uri = recorder.uri || '';
    } catch {}
    try { await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true }); } catch {}
    if (!uri) { setNotice('No se guardó la grabación. Intenta de nuevo.'); return; }
    if (secs < 0.7) { setNotice('Muy corto: toca el micrófono, di la frase completa y toca otra vez.'); return; }
    setLastUri(uri);
    analyze(uri);
  };

  const analyze = async (uri: string) => {
    if (!phrase || !sectionId || !accessCode) return;
    setPhase('analyzing');
    try {
      const r: Result = await apiService.assessPronunciation(sectionId, accessCode, phrase.id, uri);
      if (!r.ok) {
        setNotice(r.message || 'No te escuchamos bien. Intenta de nuevo.');
        setPhase('practice');
        return;
      }
      setResult(r);
      setResults((m) => ({ ...m, [phrase.id]: r }));
      setPhrases((ps) => ps.map((p) => (p.id === phrase.id ? { ...p, best: Math.max(p.best ?? 0, r.score) } : p)));
      setPhase('result');
    } catch (e: any) {
      setNotice(e?.response?.data?.detail || 'No se pudo evaluar. Revisa tu conexión e intenta de nuevo.');
      setPhase('practice');
    }
  };

  // ---------- navigation ----------
  const startRun = (order: number[], at = 0) => {
    setQueue(order);
    setPos(at);
    setResult(null);
    setNotice('');
    setPhase('practice');
  };
  const startFrom = (i: number) => startRun(phrases.map((_, k) => k), i);
  const next = () => {
    stopPlayer();
    if (pos + 1 < queue.length) {
      setPos(pos + 1);
      setResult(null);
      setNotice('');
      setPhase('practice');
    } else {
      setPhase('summary');
    }
  };
  const retry = () => { stopPlayer(); setResult(null); setNotice(''); setPhase('practice'); };
  const exit = () => { stopPlayer(); router.back(); };

  // ---------- pieces ----------
  const header = (kicker: string, showProgress: boolean, onBack = exit, icon: any = 'close') => (
    <View style={styles.header}>
      <TouchableOpacity style={styles.iconBtn} onPress={onBack} accessibilityLabel="Volver">
        <Ionicons name={icon} size={20} color={P.text} />
      </TouchableOpacity>
      <View style={{ flex: 1 }}>
        <Text style={styles.kicker}>{kicker}</Text>
        {showProgress && (
          <View style={styles.bars}>
            {queue.map((q, i) => {
              const r = results[phrases[q]?.id];
              const color = i === pos ? P.amber : r ? (r.score >= 80 ? P.green : r.score >= 60 ? P.amber : RED) : P.line;
              return <View key={i} style={[styles.bar, { backgroundColor: color, opacity: i === pos || r ? 1 : 1 }]} />;
            })}
          </View>
        )}
      </View>
      {showProgress && <Text style={styles.count}>{pos + 1}/{queue.length}</Text>}
    </View>
  );
  const kicker = `PRONUNCIACIÓN · ${(name || '').toUpperCase()}`;

  // ---------- screens ----------
  if (phase === 'loading' || phase === 'analyzing') {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color={P.amber} />
        {phase === 'analyzing' && <Text style={styles.centerText}>Escuchando cada sonido…</Text>}
      </View>
    );
  }
  if (phase === 'error') {
    return (
      <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
        {header(kicker, false, exit, 'arrow-back')}
        <View style={styles.center}>
          <Text style={styles.centerText}>No se pudieron cargar las frases.</Text>
          <TouchableOpacity style={[styles.cta, { marginTop: 16, paddingHorizontal: 24 }]} onPress={() => { setPhase('loading'); load(); }}>
            <Text style={styles.ctaText}>Reintentar</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  // 1 · list of the level's phrases
  if (phase === 'list') {
    const said = phrases.filter((p) => p.best != null);
    const avg = said.length ? Math.round(said.reduce((a, p) => a + (p.best || 0), 0) / said.length) : 0;
    const firstNew = Math.max(0, phrases.findIndex((p) => p.best == null));
    return (
      <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
        {header(`NIVEL · ${(name || '').toUpperCase()}`, false, exit, 'arrow-back')}
        <ScrollView contentContainerStyle={{ paddingBottom: 20 }}>
          <View style={{ paddingHorizontal: 20, paddingTop: 4 }}>
            <Text style={styles.h1}>Pronuncia{'\n'}como piloto</Text>
            <Text style={styles.lead}>Di las frases del nivel en voz alta. Te marcamos cada palabra y te explicamos cómo corregir el sonido.</Text>
          </View>
          {!configured && (
            <View style={styles.warn}>
              <Ionicons name="construct-outline" size={18} color={P.amberSoft} />
              <Text style={styles.warnText}>La evaluación de pronunciación todavía no está activada. Puedes escuchar las frases mientras tanto.</Text>
            </View>
          )}
          <View style={styles.stats}>
            <View style={styles.stat}><Text style={styles.statVal}>{said.length}<Text style={styles.statOf}> / {phrases.length}</Text></Text><Text style={styles.statLbl}>frases dichas</Text></View>
            <View style={styles.stat}><Text style={[styles.statVal, { color: avg >= 80 ? P.greenText : avg ? P.amberSoft : P.text }]}>{said.length ? `${avg}%` : '—'}</Text><Text style={styles.statLbl}>tu promedio</Text></View>
            <View style={styles.stat}><Text style={[styles.statVal, { color: P.amberSoft }]}>{phrases.filter((p) => p.best != null && p.best < 80).length}</Text><Text style={styles.statLbl}>por mejorar</Text></View>
          </View>
          <Text style={styles.section}>FRASES DEL NIVEL</Text>
          <View style={{ gap: 8, paddingHorizontal: 16 }}>
            {phrases.map((p, i) => {
              const b = p.best;
              const lv = b == null ? null : b >= 80 ? LV.good : b >= 60 ? LV.ok : LV.bad;
              return (
                <TouchableOpacity key={p.id} style={styles.row} activeOpacity={0.8} onPress={() => startFrom(i)}>
                  <View style={[styles.badge, lv ? { backgroundColor: lv.bg } : { backgroundColor: P.line }]}>
                    {b == null ? <Ionicons name="mic-outline" size={18} color={P.muted} /> : <Text style={[styles.badgeText, { color: lv!.fg }]}>{b}</Text>}
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.rowTitle}>{p.en}</Text>
                    <Text style={styles.rowSub} numberOfLines={1}>{p.es}</Text>
                  </View>
                  <Ionicons name="chevron-forward" size={18} color={P.muted} />
                </TouchableOpacity>
              );
            })}
          </View>
        </ScrollView>
        {phrases.length > 0 && (
          <View style={styles.footer}>
            <TouchableOpacity style={[styles.cta, { flex: 1 }]} onPress={() => startFrom(firstNew)}>
              <Ionicons name="mic" size={18} color={P.amberInk} />
              <Text style={styles.ctaText}>{said.length ? 'Seguir practicando' : 'Empezar'}</Text>
            </TouchableOpacity>
          </View>
        )}
      </SafeAreaView>
    );
  }

  // 2 · listen and record
  if (phase === 'practice' && phrase) {
    return (
      <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
        {header(kicker, true)}
        <View style={styles.card}>
          <View style={{ flexDirection: 'row' }}>
            <Text style={styles.role}>{ROLE[phrase.facility] || `${(FACILITY_LABEL[phrase.facility] || 'RADIO').toUpperCase()}`}</Text>
          </View>
          <Text style={styles.phrase}>{phrase.en}</Text>
          <Text style={styles.es}>{phrase.es}</Text>
          <View style={styles.listenRow}>
            <TouchableOpacity style={styles.listenBtn} onPress={() => say(phrase.en, 1, phrase.facility)} disabled={recording}>
              <Ionicons name="volume-high-outline" size={18} color="#9CC8FF" />
              <Text style={styles.listenText}>Escuchar</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.listenBtn} onPress={() => say(phrase.en, 0.7, phrase.facility)} disabled={recording}>
              <Ionicons name="time-outline" size={18} color="#9CC8FF" />
              <Text style={styles.listenText}>Más lento</Text>
            </TouchableOpacity>
          </View>
        </View>

        <View style={styles.recArea}>
          <View style={styles.wave} accessibilityElementsHidden>
            {bars.map((h, i) => (
              <View key={i} style={{ width: 5, borderRadius: 3, height: 6 + h * 46, backgroundColor: recording ? P.amber : P.line }} />
            ))}
          </View>
          <Text style={[styles.recHint, recording && { color: P.amberSoft }]}>
            {recording ? `Te escucho… 0:${String(Math.floor(elapsed)).padStart(2, '0')}` : configured ? 'Escucha primero, luego dila tú' : 'Evaluación no activada todavía'}
          </Text>
          <TouchableOpacity
            style={[styles.mic, recording && styles.micOn, !configured && { opacity: 0.4 }]}
            onPress={recording ? stopRec : startRec}
            disabled={!configured}
            accessibilityLabel={recording ? 'Terminar de grabar' : 'Empezar a grabar'}
          >
            <Ionicons name={recording ? 'stop' : 'mic'} size={recording ? 34 : 40} color={P.amberInk} />
          </TouchableOpacity>
          <Text style={styles.recSub}>{recording ? 'Toca para terminar' : 'Toca el micrófono y di la frase'}</Text>
          {!!notice && <Text style={styles.notice}>{notice}</Text>}
        </View>

        <View style={{ alignItems: 'center', paddingBottom: 18 }}>
          <TouchableOpacity onPress={next} disabled={recording} style={{ minHeight: 44, justifyContent: 'center', paddingHorizontal: 18 }}>
            <Text style={styles.skip}>Saltar esta frase</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  // 3 · result word by word
  if (phase === 'result' && result && phrase) {
    const s = result.score;
    const bad = result.words.filter((w) => w.level !== 'good' && w.tip);
    const title = s >= 90 ? '¡Excelente!' : s >= 80 ? '¡Muy bien!' : bad.some((w) => w.level === 'bad') ? 'Casi. Te entendieron, pero…' : s >= 60 ? 'Bien, se puede mejorar' : 'Inténtalo otra vez';
    const sub = bad.length ? 'Toca una palabra marcada para ver cómo corregirla.' : 'Todas las palabras sonaron claras.';
    const ring = s >= 80 ? P.green : s >= 60 ? P.amber : RED;
    const worst = [...bad].sort((a, b) => a.score - b.score).slice(0, 2);
    const last = pos + 1 >= queue.length;
    return (
      <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
        {header(kicker, true)}
        <ScrollView contentContainerStyle={{ paddingBottom: 16 }}>
          <View style={styles.verdict}>
            <View style={[styles.ring, { borderColor: ring }]}><Text style={styles.ringText}>{s}</Text></View>
            <View style={{ flex: 1 }}>
              <Text style={styles.h2}>{title}</Text>
              <Text style={styles.lead2}>{sub}</Text>
            </View>
          </View>
          <View style={styles.card}>
            <View style={styles.chips}>
              {result.words.map((w, i) => {
                const lv = LV[w.level];
                const tappable = !!w.tip;
                return (
                  <TouchableOpacity key={i} disabled={!tappable} onPress={() => { setFixWord(i); setPhase('fix'); }}
                    style={[styles.chip, { backgroundColor: lv.bg }, w.level === 'bad' && { borderWidth: 2, borderColor: RED }]}>
                    <Text style={[styles.chipText, { color: lv.fg }, w.error === 'Omission' && { textDecorationLine: 'line-through' }]}>{w.word}</Text>
                  </TouchableOpacity>
                );
              })}
            </View>
            <View style={styles.legend}>
              <Legend color={P.green} text="Bien" />
              <Legend color={P.amber} text="Mejorable" />
              <Legend color={RED} text="A corregir" />
            </View>
            {!!result.heard_text && (
              <Text style={styles.heard}>Entendimos: “{result.heard_text}”</Text>
            )}
          </View>
          {worst.map((w) => {
            const i = result.words.indexOf(w);
            const isBad = w.level === 'bad';
            return (
              <TouchableOpacity key={i} style={[styles.tipCard, isBad ? styles.tipBad : styles.tipOk]} onPress={() => { setFixWord(i); setPhase('fix'); }}>
                <View style={[styles.tipIcon, { backgroundColor: isBad ? P.redBg : P.amberBg }]}>
                  <Text style={[styles.tipIconText, { color: isBad ? '#FF9B91' : P.amberSoft }]}>{w.tip?.focus || '!'}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.tipTitle}>
                    {w.error === 'Omission' ? `“${w.word}” no se escuchó` : w.tip?.heard ? `“${w.word}”: dijiste ${w.tip.heard}, no ${w.tip.focus}` : `“${w.word}”: ${w.tip?.title}`}
                  </Text>
                  <Text style={[styles.tipSub, { color: isBad ? '#FFB4AA' : '#E8C98A' }]}>Ver cómo corregirlo</Text>
                </View>
                <Ionicons name="chevron-forward" size={18} color={isBad ? '#FFB4AA' : '#E8C98A'} />
              </TouchableOpacity>
            );
          })}
        </ScrollView>
        <View style={[styles.footer, { paddingBottom: 6 }]}>
          <TouchableOpacity style={[styles.ghost, { flex: 1 }]} onPress={() => lastUri && play(lastUri)}>
            <Ionicons name="play" size={16} color={P.body} /><Text style={styles.ghostText}>Mi grabación</Text>
          </TouchableOpacity>
          <TouchableOpacity style={[styles.ghost, { flex: 1 }]} onPress={() => say(phrase.en, 1, phrase.facility)}>
            <Ionicons name="play" size={16} color={P.body} /><Text style={styles.ghostText}>Modelo</Text>
          </TouchableOpacity>
        </View>
        <View style={styles.footer}>
          <TouchableOpacity style={[styles.ghost, { flex: 1 }]} onPress={retry}>
            <Ionicons name="refresh" size={16} color={P.body} /><Text style={styles.ghostText}>Repetir</Text>
          </TouchableOpacity>
          <TouchableOpacity style={[styles.cta, { flex: 1.4 }]} onPress={next}>
            <Text style={styles.ctaText}>{last ? 'Ver resumen' : 'Siguiente frase'}</Text>
            <Ionicons name="arrow-forward" size={18} color={P.amberInk} />
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  // 4 · fix one sound
  if (phase === 'fix' && result && result.words[fixWord]) {
    const w = result.words[fixWord];
    const tip = w.tip!;
    const worstIdx = w.phonemes.length ? w.phonemes.reduce((m, p, i, a) => (p.score < a[m].score ? i : m), 0) : -1;
    return (
      <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
        {header('CORRIGE EL SONIDO', false, () => setPhase('result'), 'arrow-back')}
        <ScrollView contentContainerStyle={{ paddingBottom: 16 }}>
          <View style={{ paddingHorizontal: 20 }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
              <Text style={styles.bigWord}>{w.word}</Text>
              <TouchableOpacity style={styles.roundBtn} onPress={() => say(w.word, 0.8)} accessibilityLabel="Escuchar la palabra">
                <Ionicons name="volume-high" size={20} color="#9CC8FF" />
              </TouchableOpacity>
            </View>
            {w.error === 'Omission' ? null : tip.heard ? (
              <View style={styles.compare}>
                <View style={[styles.cmpBox, { backgroundColor: '#2A1416', borderColor: '#5A2A2A' }]}>
                  <Text style={[styles.cmpLbl, { color: '#FFB4AA' }]}>TÚ DIJISTE</Text>
                  <Text style={styles.cmpVal}>{tip.heard}</Text>
                </View>
                <View style={[styles.cmpBox, { backgroundColor: P.greenBg, borderColor: '#2E6B4E' }]}>
                  <Text style={[styles.cmpLbl, { color: P.greenText }]}>DEBE SONAR</Text>
                  <Text style={styles.cmpVal}>{tip.focus}</Text>
                </View>
              </View>
            ) : (
              <Text style={styles.lead}>Sonido a mejorar: <Text style={{ color: P.amberSoft, fontWeight: '800' }}>{tip.focus}</Text></Text>
            )}
          </View>
          {w.phonemes.length > 0 && (
            <View style={styles.phRow}>
              {w.phonemes.map((p, i) => {
                const lv = LV[p.score >= 80 ? 'good' : p.score >= 60 ? 'ok' : 'bad'];
                return (
                  <View key={i} style={[styles.ph, { backgroundColor: lv.bg }, i === worstIdx && p.score < 80 && { borderWidth: 2, borderColor: lv.dot }]}>
                    <Text style={[styles.phText, { color: lv.fg }]}>{p.label}</Text>
                    <Text style={[styles.phScore, { color: lv.fg }]}>{p.score}%</Text>
                  </View>
                );
              })}
            </View>
          )}
          <View style={styles.card}>
            <Text style={styles.cardLbl}>{tip.title.toUpperCase()}</Text>
            <View style={{ gap: 10, marginTop: 10 }}>
              {tip.steps.map((st, i) => (
                <View key={i} style={{ flexDirection: 'row', gap: 10 }}>
                  <View style={styles.stepN}><Text style={styles.stepNText}>{i + 1}</Text></View>
                  <Text style={styles.stepText}>{st}</Text>
                </View>
              ))}
            </View>
          </View>
          {tip.pairs.length > 0 && (
            <>
              <Text style={styles.section}>ESCUCHA Y REPITE</Text>
              <View style={{ gap: 6, paddingHorizontal: 16 }}>
                {tip.pairs.map((pr, i) => (
                  <TouchableOpacity key={i} style={styles.pair} onPress={() => say(pr.split(' · ').join('. ') + '.', 0.85)}>
                    <Ionicons name="play" size={16} color="#9CC8FF" />
                    <Text style={styles.pairText}>{pr}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            </>
          )}
        </ScrollView>
        <View style={styles.footer}>
          <TouchableOpacity style={[styles.cta, { flex: 1 }]} onPress={retry}>
            <Ionicons name="mic" size={18} color={P.amberInk} />
            <Text style={styles.ctaText}>Decir la frase otra vez</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  // 5 · summary of the run
  if (phase === 'summary') {
    const done = queue.map((q) => phrases[q]).filter((p) => p && results[p.id]);
    const scores = done.map((p) => results[p.id].score);
    const avg = scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : 0;
    const good = scores.filter((x) => x >= 80).length;
    const hard = queue.filter((q) => phrases[q] && results[phrases[q].id] && results[phrases[q].id].score < 80);
    const agg: Record<string, { title: string; words: string[] }> = {};
    done.forEach((p) => results[p.id].tips.forEach((t) => {
      agg[t.key] = agg[t.key] || { title: t.title, words: [] };
      agg[t.key].words.push(...t.words);
    }));
    const sounds = Object.entries(agg).sort((a, b) => b[1].words.length - a[1].words.length).slice(0, 4);
    return (
      <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
        <ScrollView contentContainerStyle={{ paddingBottom: 16 }}>
          <View style={{ alignItems: 'center', paddingTop: 40, paddingHorizontal: 20 }}>
            <View style={[styles.bigRing, { borderColor: avg >= 80 ? P.green : avg >= 60 ? P.amber : RED }]}>
              <Text style={styles.bigRingText}>{scores.length ? `${avg}%` : '—'}</Text>
              <Text style={styles.statLbl}>promedio</Text>
            </View>
            <Text style={[styles.h2, { marginTop: 18, textAlign: 'center' }]}>{avg >= 80 ? '¡Buen trabajo!' : scores.length ? 'Vas bien, sigue practicando' : 'Sin grabaciones todavía'}</Text>
            <Text style={[styles.lead, { textAlign: 'center' }]}>
              {scores.length ? `Dijiste ${scores.length} ${scores.length === 1 ? 'frase' : 'frases'}. ${good} ${good === 1 ? 'quedó' : 'quedaron'} sobre 80%.` : 'Graba al menos una frase para ver tu resultado.'}
            </Text>
          </View>
          {sounds.length > 0 && (
            <>
              <Text style={styles.section}>TUS SONIDOS A PRACTICAR</Text>
              <View style={{ gap: 8, paddingHorizontal: 16 }}>
                {sounds.map(([k, v]) => (
                  <View key={k} style={styles.row}>
                    <View style={[styles.badge, { backgroundColor: P.amberBg, borderRadius: 12 }]}>
                      <Ionicons name="mic-outline" size={18} color={P.amberSoft} />
                    </View>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.rowTitle}>{v.title}</Text>
                      <Text style={styles.rowSub} numberOfLines={1}>{Array.from(new Set(v.words)).join(' · ')} · {v.words.length} {v.words.length === 1 ? 'vez' : 'veces'}</Text>
                    </View>
                  </View>
                ))}
              </View>
            </>
          )}
        </ScrollView>
        <View style={[styles.footer, { flexDirection: 'column' }]}>
          {hard.length > 0 && (
            <TouchableOpacity style={styles.ghost} onPress={() => startRun(hard, 0)}>
              <Text style={styles.ghostText}>Repetir {hard.length === 1 ? 'la frase difícil' : `las ${hard.length} frases difíciles`}</Text>
            </TouchableOpacity>
          )}
          <TouchableOpacity style={styles.cta} onPress={exit}>
            <Text style={styles.ctaText}>Volver al nivel</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  return <View style={styles.center}><ActivityIndicator color={P.amber} /></View>;
}

function Legend({ color, text }: { color: string; text: string }) {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
      <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: color }} />
      <Text style={{ color: '#A9B6C9', fontSize: 12 }}>{text}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: P.bg },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: P.bg, padding: 24 },
  centerText: { color: P.body, fontSize: 15, marginTop: 14, textAlign: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16, paddingTop: 8, paddingBottom: 10 },
  iconBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: P.card, alignItems: 'center', justifyContent: 'center' },
  kicker: { color: P.amberSoft, fontSize: 11, fontWeight: '700', letterSpacing: 1.2 },
  bars: { flexDirection: 'row', gap: 4, marginTop: 8 },
  bar: { flex: 1, height: 4, borderRadius: 2 },
  count: { color: P.muted, fontSize: 13, fontWeight: '600', width: 40, textAlign: 'right' },
  h1: { color: P.text, fontSize: 30, lineHeight: 34, fontWeight: '800' },
  h2: { color: P.text, fontSize: 22, lineHeight: 27, fontWeight: '800' },
  lead: { color: '#A9B6C9', fontSize: 15, lineHeight: 22, marginTop: 10 },
  lead2: { color: '#A9B6C9', fontSize: 14, lineHeight: 20, marginTop: 4 },
  warn: { flexDirection: 'row', gap: 10, margin: 16, marginBottom: 0, padding: 12, borderRadius: 14, backgroundColor: P.amberBg },
  warnText: { flex: 1, color: '#FFE2A8', fontSize: 13, lineHeight: 19 },
  stats: { flexDirection: 'row', gap: 10, marginHorizontal: 16, marginTop: 18 },
  stat: { flex: 1, padding: 12, borderRadius: 14, backgroundColor: P.card, borderWidth: 1, borderColor: P.line },
  statVal: { color: P.text, fontSize: 22, fontWeight: '800' },
  statOf: { color: P.muted, fontSize: 14 },
  statLbl: { color: P.muted, fontSize: 12, marginTop: 2 },
  section: { color: P.muted, fontSize: 11, fontWeight: '700', letterSpacing: 1, marginHorizontal: 20, marginTop: 20, marginBottom: 8 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 12, paddingHorizontal: 14, borderRadius: 16, backgroundColor: P.card, borderWidth: 1, borderColor: P.line, minHeight: 64 },
  badge: { width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center' },
  badgeText: { fontSize: 13, fontWeight: '800' },
  rowTitle: { color: P.text, fontSize: 14, fontWeight: '600', lineHeight: 19 },
  rowSub: { color: P.muted, fontSize: 12, marginTop: 2 },
  footer: { flexDirection: 'row', gap: 8, paddingHorizontal: 16, paddingTop: 8, paddingBottom: 12 },
  cta: { minHeight: 52, borderRadius: 16, backgroundColor: P.amber, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 8 },
  ctaText: { color: P.amberInk, fontSize: 16, fontWeight: '800' },
  ghost: { minHeight: 48, borderRadius: 14, borderWidth: 1, borderColor: P.line, backgroundColor: P.card, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 8, paddingHorizontal: 14 },
  ghostText: { color: P.body, fontSize: 14, fontWeight: '600' },
  card: { marginHorizontal: 16, marginTop: 14, padding: 18, borderRadius: 20, backgroundColor: P.card, borderWidth: 1, borderColor: P.line },
  cardLbl: { color: '#9CC8FF', fontSize: 11, fontWeight: '700', letterSpacing: 1 },
  role: { color: '#9CC8FF', backgroundColor: '#142443', fontSize: 11, fontWeight: '800', letterSpacing: 1, paddingHorizontal: 10, paddingVertical: 4, borderRadius: 8, overflow: 'hidden' },
  phrase: { color: P.text, fontSize: 26, lineHeight: 33, fontWeight: '800', marginTop: 14 },
  es: { color: P.muted, fontSize: 14, lineHeight: 20, marginTop: 8 },
  listenRow: { flexDirection: 'row', gap: 8, marginTop: 16 },
  listenBtn: { flex: 1, minHeight: 44, borderRadius: 12, borderWidth: 1, borderColor: '#2E4A78', backgroundColor: '#142443', alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 8 },
  listenText: { color: '#9CC8FF', fontSize: 14, fontWeight: '700' },
  recArea: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 16, paddingHorizontal: 20 },
  wave: { flexDirection: 'row', alignItems: 'center', gap: 4, height: 56 },
  recHint: { color: P.muted, fontSize: 14, fontWeight: '600' },
  mic: { width: 104, height: 104, borderRadius: 52, backgroundColor: P.amber, alignItems: 'center', justifyContent: 'center' },
  micOn: { borderWidth: 10, borderColor: 'rgba(245,165,36,0.25)' },
  recSub: { color: P.muted, fontSize: 13 },
  notice: { color: '#FFB4AA', fontSize: 14, lineHeight: 20, textAlign: 'center' },
  skip: { color: P.muted, fontSize: 14, fontWeight: '600' },
  verdict: { flexDirection: 'row', alignItems: 'center', gap: 16, marginHorizontal: 20, marginTop: 8 },
  ring: { width: 84, height: 84, borderRadius: 42, borderWidth: 7, alignItems: 'center', justifyContent: 'center' },
  ringText: { color: P.text, fontSize: 26, fontWeight: '800' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { paddingHorizontal: 12, paddingVertical: 7, borderRadius: 10, minHeight: 40, justifyContent: 'center' },
  chipText: { fontSize: 18, fontWeight: '700' },
  legend: { flexDirection: 'row', gap: 14, marginTop: 14 },
  heard: { color: P.muted, fontSize: 12, marginTop: 10, fontStyle: 'italic' },
  tipCard: { flexDirection: 'row', alignItems: 'center', gap: 12, marginHorizontal: 16, marginTop: 10, padding: 14, borderRadius: 16, borderWidth: 1 },
  tipBad: { backgroundColor: '#2A1416', borderColor: '#5A2A2A' },
  tipOk: { backgroundColor: '#1E1A0C', borderColor: '#4A3A10' },
  tipIcon: { width: 44, height: 44, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  tipIconText: { fontSize: 16, fontWeight: '800' },
  tipTitle: { color: P.text, fontSize: 15, fontWeight: '700', lineHeight: 20 },
  tipSub: { fontSize: 13, marginTop: 2 },
  bigWord: { color: P.text, fontSize: 40, lineHeight: 46, fontWeight: '800', flexShrink: 1 },
  roundBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: '#142443', borderWidth: 1, borderColor: '#2E4A78', alignItems: 'center', justifyContent: 'center' },
  compare: { flexDirection: 'row', gap: 8, marginTop: 10 },
  cmpBox: { flex: 1, padding: 12, borderRadius: 12, borderWidth: 1 },
  cmpLbl: { fontSize: 11, fontWeight: '700', letterSpacing: 0.6 },
  cmpVal: { color: P.text, fontSize: 20, fontWeight: '800', marginTop: 2 },
  phRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginHorizontal: 20, marginTop: 14 },
  ph: { minWidth: 52, paddingVertical: 8, paddingHorizontal: 10, borderRadius: 10, alignItems: 'center' },
  phText: { fontSize: 16, fontWeight: '800' },
  phScore: { fontSize: 11, marginTop: 1, opacity: 0.85 },
  stepN: { width: 22, height: 22, borderRadius: 11, backgroundColor: P.line, alignItems: 'center', justifyContent: 'center', marginTop: 1 },
  stepNText: { color: P.text, fontSize: 12, fontWeight: '800' },
  stepText: { flex: 1, color: P.body, fontSize: 14, lineHeight: 20 },
  pair: { minHeight: 44, borderRadius: 12, borderWidth: 1, borderColor: P.line, backgroundColor: P.card, flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 14 },
  pairText: { color: P.body, fontSize: 15, fontWeight: '600' },
  bigRing: { width: 132, height: 132, borderRadius: 66, borderWidth: 10, alignItems: 'center', justifyContent: 'center' },
  bigRingText: { color: P.text, fontSize: 34, fontWeight: '800' },
});
