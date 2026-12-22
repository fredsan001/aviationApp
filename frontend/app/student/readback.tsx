import React, { useEffect, useRef, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, Animated, useWindowDimensions, Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useLocalSearchParams } from 'expo-router';
import { createAudioPlayer, setAudioModeAsync, AudioPlayer } from 'expo-audio';
import { useAppStore } from '../../src/store/appStore';
import { apiService } from '../../src/utils/api';
import { nextControllerVoice } from '../../src/utils/controllerVoice';
import { P } from '../../src/utils/pathLevels';
import { ReadbackMapData } from '../../src/components/ReadbackMap';
import ReadbackMap3D from '../../src/components/ReadbackMap3D';

interface Option { text: string; correct: boolean; kind: string; title: string; reason: string }
interface Card {
  id: string;
  template: string;
  airport: { icao: string; name: string };
  facility: string;
  freq_label: string;
  callsign: string;
  atc_text: string;
  atc_spoken: string;
  options: Option[];
  map: ReadbackMapData;
}
interface Result { card: Card; picked: number | null; ms: number }
type Phase = 'loading' | 'listen' | 'answer' | 'feedback' | 'done' | 'error';

const ANSWER_SECONDS = 10;
const LETTERS = ['A', 'B', 'C', 'D'];
const BLUE = '#4FA3FF';

export default function ReadbackScreen() {
  const { sectionId, name } = useLocalSearchParams<{ sectionId: string; name?: string }>();
  const { accessCode } = useAppStore();
  const { height: winH } = useWindowDimensions();

  const [cards, setCards] = useState<Card[]>([]);
  const [passScore, setPassScore] = useState(70);
  const [queue, setQueue] = useState<Card[]>([]); // current run (all cards, or the mistakes to review)
  const [reviewing, setReviewing] = useState(false);
  const [idx, setIdx] = useState(0);
  const [phase, setPhase] = useState<Phase>('loading');
  const [shown, setShown] = useState(0); // characters of the transmission shown (karaoke)
  const [timeLeft, setTimeLeft] = useState(ANSWER_SECONDS);
  const [picked, setPicked] = useState<number | null>(null);
  const [replays, setReplays] = useState(1);
  const [results, setResults] = useState<Result[]>([]);
  const [runStart, setRunStart] = useState(0); // index in results where the current run began
  const [noAudio, setNoAudio] = useState(false);

  const progress = useRef(new Animated.Value(0)).current;
  const timerBar = useRef(new Animated.Value(1)).current;
  const playerRef = useRef<AudioPlayer | null>(null);
  const [voice] = useState(nextControllerVoice); // one controller voice for the whole practice
  const rafRef = useRef<any>(null);
  const answerStart = useRef(0);
  const savedRef = useRef(false);

  const card = queue[idx];

  // ---------- load ----------
  const load = async () => {
    setPhase('loading');
    try {
      const data = await apiService.getReadbackQuiz(sectionId as string);
      setCards(data.cards || []);
      setQueue(data.cards || []);
      setPassScore(data.pass_score ?? 70);
      setIdx(0);
      setResults([]);
      setRunStart(0);
      setReviewing(false);
      savedRef.current = false;
      if ((data.cards || []).length) setPhase('listen');
      else setPhase('error');
    } catch {
      setPhase('error');
    }
  };

  useEffect(() => {
    setAudioModeAsync({ playsInSilentMode: true }).catch(() => {});
    load();
    return () => stopAudio();
  }, [sectionId]);

  // ---------- audio + karaoke ----------
  const stopAudio = () => {
    if (rafRef.current) clearInterval(rafRef.current);
    rafRef.current = null;
    try { playerRef.current?.remove(); } catch {}
    playerRef.current = null;
  };

  /** Plays the transmission; onTick gets 0..1. Falls back to a timed reveal when audio is unavailable. */
  const playTransmission = (c: Card, onTick: (p: number) => void, onEnd: () => void) => {
    stopAudio();
    const estimate = Math.max(3500, c.atc_spoken.split(' ').length * 330);
    let startedAt = 0;
    let ended = false;
    const finish = () => {
      if (ended) return;
      ended = true;
      onTick(1);
      if (rafRef.current) clearInterval(rafRef.current);
      rafRef.current = null;
      onEnd();
    };
    const runTimer = (getP: () => number) => {
      rafRef.current = setInterval(() => {
        const p = Math.min(1, getP());
        onTick(p);
        if (p >= 1) finish();
      }, 60);
    };
    let fallbackStarted = false;
    const fallback = () => {
      if (fallbackStarted || ended) return;
      fallbackStarted = true;
      setNoAudio(true);
      if (rafRef.current) clearInterval(rafRef.current);
      const t0 = Date.now();
      runTimer(() => (Date.now() - t0) / estimate);
    };
    try {
      const p = createAudioPlayer({ uri: apiService.getPhraseAudioUrl(c.atc_spoken, c.facility, true, voice) });
      playerRef.current = p;
      p.addListener('playbackStatusUpdate', (st: any) => {
        if (st?.didJustFinish) finish();
      });
      p.play();
      // Drive the karaoke from the player's clock once it is playing
      runTimer(() => {
        const d = p.duration || 0;
        const t = p.currentTime || 0;
        if (t > 0) {
          if (!startedAt) startedAt = Date.now();
          return d > 0 ? t / d : (t * 1000) / estimate; // some streams report no duration
        }
        return 0;
      });
      // No sound after a while (TTS down, autoplay blocked) → timed reveal
      setTimeout(() => { if (!startedAt && !ended) fallback(); }, 6000);
    } catch {
      fallback();
    }
  };

  const startCard = (c: Card) => {
    setPhase('listen');
    setPicked(null);
    setShown(0);
    setReplays(1);
    setNoAudio(false);
    progress.setValue(0);
    const len = c.atc_text.length;
    let lastShown = -1;
    playTransmission(
      c,
      (p) => {
        progress.setValue(p);
        const n = Math.round(len * p);
        if (n !== lastShown) { lastShown = n; setShown(n); }
      },
      () => setTimeout(() => startAnswer(), 500),
    );
  };

  useEffect(() => {
    if (phase === 'listen' && card) {
      const t = setTimeout(() => startCard(card), 450);
      return () => clearTimeout(t);
    }
  }, [idx, queue]);

  // ---------- answering ----------
  const startAnswer = () => {
    setPhase('answer');
    setTimeLeft(ANSWER_SECONDS);
    answerStart.current = Date.now();
    timerBar.setValue(1);
    Animated.timing(timerBar, { toValue: 0, duration: ANSWER_SECONDS * 1000, useNativeDriver: false }).start();
  };

  useEffect(() => {
    if (phase !== 'answer') return;
    const t = setInterval(() => {
      const left = ANSWER_SECONDS - Math.floor((Date.now() - answerStart.current) / 1000);
      setTimeLeft(Math.max(0, left));
      if (left <= 0) {
        clearInterval(t);
        choose(null);
      }
    }, 250);
    return () => clearInterval(t);
  }, [phase, idx]);

  const choose = (i: number | null) => {
    if (!card) return;
    timerBar.stopAnimation();
    stopAudio();
    setPicked(i);
    setResults((r) => [...r, { card, picked: i, ms: Date.now() - answerStart.current }]);
    setPhase('feedback');
  };

  const replay = () => {
    if (!card) return;
    playTransmission(card, () => {}, () => {});
  };

  const replayInAnswer = () => {
    if (!card || replays <= 0) return;
    setReplays(0);
    replay();
  };

  const next = () => {
    stopAudio();
    if (idx + 1 < queue.length) {
      setIdx(idx + 1);
      setPhase('listen');
    } else {
      setPhase('done');
    }
  };

  // ---------- results ----------
  const runResults = results.slice(runStart);
  const right = runResults.filter((r) => r.picked !== null && r.card.options[r.picked].correct).length;
  const score = queue.length ? Math.round((right / queue.length) * 100) : 0;
  const mistakes = runResults.filter((r) => r.picked === null || !r.card.options[r.picked].correct);
  const avg = runResults.length ? runResults.reduce((a, r) => a + r.ms, 0) / runResults.length / 1000 : 0;
  let streak = 0, best = 0;
  runResults.forEach((r) => {
    const ok = r.picked !== null && r.card.options[r.picked].correct;
    streak = ok ? streak + 1 : 0;
    best = Math.max(best, streak);
  });

  useEffect(() => {
    if (phase === 'done' && !reviewing && !savedRef.current && accessCode && sectionId) {
      savedRef.current = true;
      apiService.savePathPractice(sectionId as string, accessCode, { score }).catch(() => {});
    }
  }, [phase]);

  const reviewMistakes = () => {
    const again = mistakes.map((m) => m.card);
    if (!again.length) return;
    setReviewing(true);
    setRunStart(results.length);
    setQueue(again);
    setIdx(0);
    setPhase('listen');
  };

  // ---------- render ----------
  const kicker = `PRÁCTICA · ${(name || 'NIVEL').toString().toUpperCase()}`;

  if (phase === 'loading') {
    return <View style={styles.center}><ActivityIndicator size="large" color={P.amber} /></View>;
  }
  if (phase === 'error' || (!card && phase !== 'done')) {
    return (
      <SafeAreaView style={[styles.container, { padding: 16 }]}>
        <TouchableOpacity onPress={() => router.back()} style={styles.iconBtn} accessibilityLabel="Volver">
          <Ionicons name="arrow-back" size={20} color="#fff" />
        </TouchableOpacity>
        <Text style={[styles.sub, { marginTop: 24 }]}>No se pudo cargar la práctica.</Text>
        <TouchableOpacity style={[styles.cta, { marginTop: 16 }]} onPress={load}><Text style={styles.ctaText}>Reintentar</Text></TouchableOpacity>
      </SafeAreaView>
    );
  }

  if (phase === 'done') {
    const passed = score >= passScore;
    return (
      <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
        <View style={styles.doneTop}>
          <Text style={styles.kicker}>{reviewing ? 'REPASO DE ERRORES' : kicker}</Text>
          <TouchableOpacity onPress={() => router.back()} style={styles.iconBtn} accessibilityLabel="Cerrar">
            <Ionicons name="close" size={20} color="#fff" />
          </TouchableOpacity>
        </View>
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 24 }}>
          <View style={{ alignItems: 'center' }}>
            <View style={[styles.ring, { borderColor: passed ? P.green : P.amber }]}>
              <Text style={styles.ringPct}>{score}%</Text>
              <Text style={styles.ringSub}>{right} de {queue.length}</Text>
            </View>
            <Text style={styles.h1c}>
              {reviewing ? (mistakes.length ? 'Sigue practicando' : '¡Errores corregidos!') : passed ? '¡Práctica aprobada!' : 'Casi lo tienes'}
            </Text>
            {!reviewing && <Text style={styles.sub}>Mínimo del nivel: {passScore}%</Text>}
          </View>
          <View style={styles.stats}>
            <Stat value={String(right)} label="Correctas" />
            <Stat value={`${avg.toFixed(1).replace('.', ',')} s`} label="Tiempo medio" />
            <Stat value={String(best)} label="Racha" />
          </View>
          {mistakes.length > 0 && (
            <>
              <Text style={styles.section}>TUS ERRORES</Text>
              {mistakes.map((m, i) => {
                const o = m.picked !== null ? m.card.options[m.picked] : null;
                return (
                  <View key={i} style={styles.mistake}>
                    <View style={styles.mistakeIcon}>
                      <Ionicons name={o ? 'close' : 'time-outline'} size={18} color="#FF9B91" />
                    </View>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.mistakeTitle}>{o ? o.title : 'Se acabó el tiempo'}</Text>
                      <Text style={styles.mistakeSub} numberOfLines={2}>{m.card.atc_text}</Text>
                    </View>
                  </View>
                );
              })}
            </>
          )}
        </ScrollView>
        <View style={{ padding: 16, gap: 10 }}>
          <TouchableOpacity style={styles.cta} onPress={() => router.back()}><Text style={styles.ctaText}>Volver al nivel</Text></TouchableOpacity>
          {mistakes.length > 0 ? (
            <TouchableOpacity style={styles.ghost} onPress={reviewMistakes}>
              <Text style={styles.ghostText}>Repasar mis {mistakes.length} error{mistakes.length === 1 ? '' : 'es'}</Text>
            </TouchableOpacity>
          ) : (
            <TouchableOpacity style={styles.ghost} onPress={load}><Text style={styles.ghostText}>Otra ronda</Text></TouchableOpacity>
          )}
        </View>
      </SafeAreaView>
    );
  }

  const header = (
    <View style={styles.top}>
      <TouchableOpacity onPress={() => { stopAudio(); router.back(); }} style={styles.iconBtn} accessibilityLabel="Volver">
        <Ionicons name="arrow-back" size={20} color="#fff" />
      </TouchableOpacity>
      <View style={{ flex: 1 }}>
        <Text style={styles.kicker} numberOfLines={1}>{reviewing ? 'REPASO DE ERRORES' : kicker}</Text>
        <View style={styles.bars}>
          {queue.map((q, i) => {
            const r = runResults[i];
            const done = i < idx || (i === idx && phase === 'feedback');
            const ok = done && r && r.picked !== null && r.card.options[r.picked]?.correct;
            return (
              <View key={q.id + i} style={[styles.bar, { backgroundColor: done ? (ok ? P.green : '#E0645A') : i === idx ? P.amber : P.line }]} />
            );
          })}
        </View>
      </View>
      <Text style={styles.count}>{idx + 1}/{queue.length}</Text>
    </View>
  );

  const said = card.atc_text;

  if (phase === 'feedback') {
    const ok = picked !== null && card.options[picked].correct;
    const mine = picked !== null ? card.options[picked] : null;
    return (
      <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
        {header}
        <ScrollView contentContainerStyle={{ paddingHorizontal: 16, paddingBottom: 16 }}>
          <View style={styles.verdictRow}>
            <View style={[styles.verdictIcon, { backgroundColor: ok ? P.greenBg : P.redBg }]}>
              <Ionicons name={ok ? 'checkmark' : picked === null ? 'time-outline' : 'close'} size={22} color={ok ? P.greenText : '#FF9B91'} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.h2}>{ok ? '¡Correcto!' : mine ? `Casi: ${mine.title.toLowerCase()}` : 'Se acabó el tiempo'}</Text>
              <Text style={styles.sub}>{ok ? 'Así se lee de vuelta.' : mine ? mine.reason : 'Tienes 10 segundos: en la radio hay que responder rápido.'}</Text>
            </View>
          </View>

          <View style={styles.saidBox}>
            <Text style={styles.saidLabel}>{card.freq_label.split(' · ')[0] === 'TORRE' ? 'LA TORRE DIJO' : 'EL CONTROLADOR DIJO'}</Text>
            <Text style={styles.saidText}>{said}</Text>
          </View>

          <View style={{ gap: 8, marginTop: 14 }}>
            {card.options.map((o, i) => {
              const isMine = picked === i;
              const tone = o.correct ? 'ok' : isMine ? 'bad' : 'dim';
              return (
                <View key={i} style={[styles.fbOpt, tone === 'ok' && styles.fbOk, tone === 'bad' && styles.fbBad, tone === 'dim' && { opacity: 0.8 }]}>
                  <View style={{ flexDirection: 'row', gap: 10 }}>
                    <Text style={[styles.fbLetter, tone === 'ok' && { color: P.greenText }, tone === 'bad' && { color: '#FF9B91' }]}>{LETTERS[i]}</Text>
                    <Text style={[styles.fbText, tone !== 'dim' && { fontWeight: '600' }]}>{o.text}</Text>
                  </View>
                  <Text style={[styles.fbReason, tone === 'ok' && { color: P.greenText }, tone === 'bad' && { color: '#FF9B91' }]}>
                    {isMine && !o.correct ? `Tu respuesta. ${o.reason}` : o.reason}
                  </Text>
                </View>
              );
            })}
          </View>
        </ScrollView>
        <View style={styles.footer}>
          <TouchableOpacity style={styles.ghostSm} onPress={replay} accessibilityLabel="Oír otra vez">
            <Ionicons name="play" size={16} color={P.body} />
            <Text style={styles.ghostText}>Oír</Text>
          </TouchableOpacity>
          <TouchableOpacity style={[styles.cta, { flex: 1 }]} onPress={next}>
            <Text style={styles.ctaText}>{idx + 1 < queue.length ? 'Siguiente' : 'Ver resultado'}</Text>
            <Ionicons name="arrow-forward" size={18} color={P.amberInk} />
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  // listen / answer
  const answering = phase === 'answer';
  const mapH = Math.round(Math.max(200, Math.min(winH * (answering ? 0.3 : 0.44), answering ? 280 : 400)));
  return (
    <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
      {header}
      <ScrollView contentContainerStyle={{ paddingBottom: 20 }} bounces={false}>
        {answering ? (
          <View style={styles.qRow}>
            <View style={styles.timer}>
              <Text style={[styles.timerText, timeLeft <= 3 && { color: '#FF9B91' }]}>{timeLeft}</Text>
            </View>
            <Text style={styles.h1q}>¿Cuál es tu readback?</Text>
          </View>
        ) : (
          <Text style={styles.h1}>¿Puedes hacer{'\n'}bien el readback?</Text>
        )}
        {answering && (
          <View style={styles.timerTrack}>
            <Animated.View style={[styles.timerFill, { width: timerBar.interpolate({ inputRange: [0, 1], outputRange: ['0%', '100%'] }) }]} />
          </View>
        )}

        <View style={{ marginTop: 8 }}>
          <ReadbackMap3D map={card.map} icao={card.airport.icao} cardId={`${runStart}-${idx}-${card.id}`} progress={progress} height={mapH} />
        </View>

        {!answering ? (
          <View style={styles.tx}>
            <View style={styles.txHead}>
              <View style={styles.freq}><Text style={styles.freqText}>{card.freq_label}</Text></View>
              <View style={{ flex: 1 }} />
              {noAudio && <Text style={styles.noAudio}>Sin audio</Text>}
            </View>
            <Text style={styles.txText}>
              {said.slice(0, shown)}
              <Text style={{ color: BLUE }}>{shown < said.length ? '▍' : ''}</Text>
              <Text style={{ color: 'rgba(255,255,255,0.22)' }}>{said.slice(shown)}</Text>
            </Text>
          </View>
        ) : (
          <View style={styles.opts}>
            {card.options.map((o, i) => (
              <TouchableOpacity key={i} style={styles.opt} activeOpacity={0.8} onPress={() => choose(i)}>
                <View style={styles.letter}><Text style={styles.letterText}>{LETTERS[i]}</Text></View>
                <Text style={styles.optText}>{o.text}</Text>
              </TouchableOpacity>
            ))}
            <TouchableOpacity style={[styles.replay, replays <= 0 && { opacity: 0.4 }]} disabled={replays <= 0} onPress={replayInAnswer}>
              <Ionicons name="refresh" size={16} color="#9CC8FF" />
              <Text style={styles.replayText}>{replays > 0 ? 'Oír otra vez (una vez)' : 'Ya lo volviste a oír'}</Text>
            </TouchableOpacity>
          </View>
        )}
        {!answering && (
          <View style={styles.hint}>
            <Ionicons name="headset-outline" size={16} color={P.muted} />
            <Text style={styles.hintText}>Escucha la instrucción completa</Text>
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <View style={styles.stat}>
      <Text style={styles.statVal}>{value}</Text>
      <Text style={styles.statLabel}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: P.bg },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: P.bg },
  top: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16, paddingTop: 8, paddingBottom: 10 },
  iconBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: P.card, alignItems: 'center', justifyContent: 'center' },
  kicker: { color: P.amberSoft, fontSize: 11, fontWeight: '700', letterSpacing: 1.2 },
  bars: { flexDirection: 'row', gap: 4, marginTop: 8 },
  bar: { flex: 1, height: 4, borderRadius: 2 },
  count: { color: P.muted, fontSize: 13, fontWeight: '600', minWidth: 36, textAlign: 'right' },
  h1: { color: '#fff', fontSize: 28, lineHeight: 33, fontWeight: '800', marginHorizontal: 16, marginTop: 4 },
  h1q: { color: '#fff', fontSize: 24, lineHeight: 29, fontWeight: '800', flex: 1 },
  h1c: { color: '#fff', fontSize: 26, fontWeight: '800', marginTop: 16, textAlign: 'center' },
  h2: { color: '#fff', fontSize: 22, lineHeight: 27, fontWeight: '800' },
  sub: { color: P.muted, fontSize: 14, lineHeight: 20, marginTop: 2 },
  qRow: { flexDirection: 'row', alignItems: 'center', gap: 12, marginHorizontal: 16, marginTop: 4 },
  timer: { width: 48, height: 48, borderRadius: 24, borderWidth: 4, borderColor: P.amber, alignItems: 'center', justifyContent: 'center' },
  timerText: { color: '#fff', fontSize: 18, fontWeight: '800' },
  timerTrack: { height: 4, borderRadius: 2, backgroundColor: P.line, marginHorizontal: 16, marginTop: 10, overflow: 'hidden' },
  timerFill: { height: 4, backgroundColor: P.amber },
  tx: { zIndex: 5, elevation: 5, marginHorizontal: 16, marginTop: -28, backgroundColor: 'rgba(19,29,48,0.97)', borderWidth: 1, borderColor: P.line, borderRadius: 18, padding: 14 },
  txHead: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  freq: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6, backgroundColor: '#1B3A66' },
  freqText: { color: '#9CC8FF', fontSize: 11, fontWeight: '700', letterSpacing: 0.6 },
  noAudio: { color: P.muted, fontSize: 12 },
  txText: { color: '#fff', fontSize: 17, lineHeight: 25, fontWeight: '500', marginTop: 8 },
  hint: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, marginTop: 16 },
  hintText: { color: P.muted, fontSize: 13 },
  opts: { zIndex: 5, elevation: 5, gap: 10, marginHorizontal: 16, marginTop: -10 },
  opt: { flexDirection: 'row', alignItems: 'center', gap: 12, minHeight: 58, paddingVertical: 11, paddingHorizontal: 14, borderRadius: 16, borderWidth: 1, borderColor: P.line, backgroundColor: P.card },
  letter: { width: 28, height: 28, borderRadius: 14, backgroundColor: P.line, alignItems: 'center', justifyContent: 'center' },
  letterText: { color: '#fff', fontSize: 13, fontWeight: '700' },
  optText: { color: '#fff', fontSize: 15, lineHeight: 21, fontWeight: '500', flex: 1 },
  replay: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, minHeight: 44, marginTop: 2 },
  replayText: { color: '#9CC8FF', fontSize: 14, fontWeight: '600' },
  verdictRow: { flexDirection: 'row', alignItems: 'center', gap: 12, marginTop: 6 },
  verdictIcon: { width: 44, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center' },
  saidBox: { marginTop: 16, padding: 14, borderRadius: 14, backgroundColor: P.card, borderWidth: 1, borderColor: P.line },
  saidLabel: { color: '#9CC8FF', fontSize: 11, fontWeight: '700', letterSpacing: 0.6 },
  saidText: { color: P.body, fontSize: 14, lineHeight: 20, marginTop: 6 },
  fbOpt: { padding: 12, borderRadius: 14, backgroundColor: P.card, borderWidth: 1, borderColor: P.line },
  fbOk: { backgroundColor: P.greenBg, borderColor: P.green, borderWidth: 1.5 },
  fbBad: { backgroundColor: P.redBg, borderColor: '#E0645A', borderWidth: 1.5 },
  fbLetter: { color: P.muted, fontSize: 14, fontWeight: '800', width: 12 },
  fbText: { color: '#fff', fontSize: 14, lineHeight: 20, flex: 1 },
  fbReason: { color: '#A9B5C7', fontSize: 12, lineHeight: 17, marginTop: 4, marginLeft: 22 },
  footer: { flexDirection: 'row', gap: 10, paddingHorizontal: 16, paddingBottom: 12, paddingTop: 8 },
  cta: { minHeight: 52, borderRadius: 16, backgroundColor: P.amber, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 8 },
  ctaText: { color: P.amberInk, fontSize: 16, fontWeight: '700' },
  ghost: { minHeight: 48, borderRadius: 16, borderWidth: 1, borderColor: P.line, alignItems: 'center', justifyContent: 'center' },
  ghostSm: { minHeight: 52, paddingHorizontal: 18, borderRadius: 16, borderWidth: 1, borderColor: P.line, backgroundColor: P.card, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 8 },
  ghostText: { color: P.body, fontSize: 15, fontWeight: '600' },
  doneTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingTop: 8 },
  ring: { width: 160, height: 160, borderRadius: 80, borderWidth: 12, alignItems: 'center', justifyContent: 'center', marginTop: 8 },
  ringPct: { color: '#fff', fontSize: 40, fontWeight: '800' },
  ringSub: { color: P.muted, fontSize: 13 },
  stats: { flexDirection: 'row', gap: 8, marginTop: 22 },
  stat: { flex: 1, padding: 12, borderRadius: 14, backgroundColor: P.card, alignItems: 'center' },
  statVal: { color: '#fff', fontSize: 20, fontWeight: '800' },
  statLabel: { color: P.muted, fontSize: 12, marginTop: 2 },
  section: { color: P.muted, fontSize: 12, fontWeight: '700', letterSpacing: 1, marginTop: 22, marginBottom: 10 },
  mistake: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 12, borderRadius: 14, backgroundColor: P.card, borderWidth: 1, borderColor: P.line, marginBottom: 8 },
  mistakeIcon: { width: 36, height: 36, borderRadius: 10, backgroundColor: P.redBg, alignItems: 'center', justifyContent: 'center' },
  mistakeTitle: { color: '#fff', fontSize: 14, fontWeight: '600' },
  mistakeSub: { color: '#A9B5C7', fontSize: 12, marginTop: 2 },
});
