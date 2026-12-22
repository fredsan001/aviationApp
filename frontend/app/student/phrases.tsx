import React, { useEffect, useMemo, useRef, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useLocalSearchParams } from 'expo-router';
import { createAudioPlayer, setAudioModeAsync, AudioPlayer } from 'expo-audio';
import { useAppStore } from '../../src/store/appStore';
import { apiService } from '../../src/utils/api';
import { nextControllerVoice } from '../../src/utils/controllerVoice';
import { P, PathSection, PathPhrase, FACILITY_LABEL } from '../../src/utils/pathLevels';

type Mode = 'learn' | 'quiz';

interface QuizItem {
  phrase: PathPhrase;
  kind: 'hear' | 'meaning';
  prompt: string;
  options: string[];
  correct: number;
}

function shuffle<T>(arr: T[]): T[] {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

/** Listening quiz: hear the phrase on the radio and pick it (or its meaning) among three. */
function buildQuiz(phrases: PathPhrase[]): QuizItem[] {
  return shuffle(phrases).map((p, i) => {
    const others = shuffle(phrases.filter((o) => o.id !== p.id));
    const canHear = others.length >= 2;
    if (canHear && (i % 2 === 0 || !p.options?.length)) {
      const opts = shuffle([p.en, others[0].en, others[1].en]);
      return { phrase: p, kind: 'hear', prompt: '¿Qué frase escuchaste?', options: opts, correct: opts.indexOf(p.en) };
    }
    if (canHear) {
      const opts = shuffle([p.es, others[0].es, others[1].es]);
      return { phrase: p, kind: 'meaning', prompt: '¿Qué significa lo que escuchaste?', options: opts, correct: opts.indexOf(p.es) };
    }
    return { phrase: p, kind: 'meaning', prompt: p.question || '¿Qué significa?', options: p.options, correct: p.correct };
  });
}

export default function PhrasesScreen() {
  const { sectionId, mode: modeParam } = useLocalSearchParams<{ sectionId: string; mode: Mode }>();
  const mode: Mode = modeParam === 'quiz' ? 'quiz' : 'learn';
  const { accessCode } = useAppStore();
  const [level, setLevel] = useState<PathSection | null>(null);
  const [loading, setLoading] = useState(true);
  const [idx, setIdx] = useState(0);
  const [picked, setPicked] = useState<number | null>(null);
  const [correctCount, setCorrectCount] = useState(0);
  const [finished, setFinished] = useState(false);
  const [saving, setSaving] = useState(false);
  const [playing, setPlaying] = useState<string | null>(null);
  const [round, setRound] = useState(0);
  const playerRef = useRef<AudioPlayer | null>(null);
  const [voice] = useState(nextControllerVoice); // one controller voice for the whole practice
  const learnedRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true }).catch(() => {});
    return () => { try { playerRef.current?.remove(); } catch {} };
  }, []);

  useEffect(() => {
    (async () => {
      if (!accessCode) return;
      try {
        const data = await apiService.getStudentPathSections(accessCode);
        const s = (data.sections || []).find((x: PathSection) => x.id === sectionId) || null;
        setLevel(s);
        (s?.learned || []).forEach((i: string) => learnedRef.current.add(i));
      } catch (e) {
        console.error('Error loading phrases:', e);
      } finally {
        setLoading(false);
      }
    })();
  }, [accessCode, sectionId]);

  const phrases = level?.phrases || [];
  const quiz = useMemo(() => (mode === 'quiz' ? buildQuiz(phrases) : []), [level, mode, round]);
  const total = mode === 'quiz' ? quiz.length : phrases.length;
  const phrase: PathPhrase | undefined = mode === 'quiz' ? quiz[idx]?.phrase : phrases[idx];
  const item = mode === 'quiz' ? quiz[idx] : undefined;
  const options = mode === 'quiz' ? item?.options || [] : phrase?.options || [];
  const correct = mode === 'quiz' ? item?.correct ?? 0 : phrase?.correct ?? 0;
  const question = mode === 'quiz' ? item?.prompt : phrase?.question;

  const play = (text: string, facility: string, radio: boolean, key: string, uri?: string) => {
    if (!text && !uri) return;
    try {
      playerRef.current?.remove();
      const p = createAudioPlayer({ uri: uri || apiService.getPhraseAudioUrl(text, facility, radio, voice) });
      playerRef.current = p;
      setPlaying(key);
      p.addListener('playbackStatusUpdate', (st: any) => {
        if (st?.didJustFinish) setPlaying((k) => (k === key ? null : k));
      });
      p.play();
      setTimeout(() => setPlaying((k) => (k === key ? null : k)), 15000);
    } catch {
      setPlaying(null);
    }
  };

  // In the quiz the phrase is heard first (no text until answered)
  useEffect(() => {
    if (mode === 'quiz' && phrase && !finished) {
      const t = setTimeout(() => play(phrase.en, phrase.facility, true, 'main'), 400);
      return () => clearTimeout(t);
    }
  }, [idx, mode, quiz, finished]);

  const choose = (i: number) => {
    if (picked !== null) return;
    setPicked(i);
    if (i === correct) setCorrectCount((c) => c + 1);
  };

  const finish = async (finalCorrect: number) => {
    setFinished(true);
    try { playerRef.current?.pause(); } catch {}
    if (!accessCode || !level) return;
    setSaving(true);
    try {
      if (mode === 'learn') {
        await apiService.savePathPractice(level.id, accessCode, { learned: Array.from(learnedRef.current) });
      } else {
        await apiService.savePathPractice(level.id, accessCode, { score: total ? Math.round((finalCorrect / total) * 100) : 0 });
      }
    } catch (e) {
      console.error('Error saving practice:', e);
    } finally {
      setSaving(false);
    }
  };

  const next = () => {
    if (!phrase) return;
    if (mode === 'learn') {
      learnedRef.current.add(phrase.id);
      if (accessCode && level && (idx + 1) % 4 === 0 && idx + 1 < total) {
        apiService.savePathPractice(level.id, accessCode, { learned: Array.from(learnedRef.current) }).catch(() => {});
      }
    }
    if (idx + 1 >= total) {
      finish(correctCount);
      return;
    }
    setIdx(idx + 1);
    setPicked(null);
  };

  const restart = () => {
    setIdx(0);
    setPicked(null);
    setCorrectCount(0);
    setFinished(false);
    setRound((r) => r + 1);
  };

  if (loading) {
    return <View style={styles.center}><ActivityIndicator size="large" color={P.amber} /></View>;
  }

  if (!level || total === 0) {
    return (
      <SafeAreaView style={styles.container}>
        <TouchableOpacity onPress={() => router.back()} style={styles.back}><Ionicons name="arrow-back" size={22} color={P.text} /></TouchableOpacity>
        <Text style={[styles.es, { padding: 16 }]}>Este nivel todavía no tiene frases.</Text>
      </SafeAreaView>
    );
  }

  const title = mode === 'quiz' ? 'Práctica' : 'Vocabulario';

  if (finished) {
    const score = total ? Math.round((correctCount / total) * 100) : 0;
    const passed = score >= level.pass_score;
    return (
      <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
        <View style={styles.resultWrap}>
          <View style={[styles.resultIcon, { backgroundColor: mode === 'learn' || passed ? P.greenBg : P.amberBg }]}>
            <Ionicons name={mode === 'learn' || passed ? 'checkmark-done' : 'refresh'} size={40} color={mode === 'learn' || passed ? P.greenText : P.amberSoft} />
          </View>
          {mode === 'learn' ? (
            <>
              <Text style={styles.resultTitle}>Vocabulario completado</Text>
              <Text style={styles.resultSub}>Repasaste {total} frases de {level.name}. Ahora pon a prueba tu oído en la práctica.</Text>
            </>
          ) : (
            <>
              <Text style={styles.resultTitle}>{score}%</Text>
              <Text style={styles.resultSub}>
                {correctCount} de {total} correctas. {passed ? '¡Práctica superada!' : `Necesitas ${level.pass_score}% para superarla.`}
              </Text>
            </>
          )}
          {saving && <ActivityIndicator color={P.amber} style={{ marginTop: 12 }} />}
          <TouchableOpacity style={[styles.primary, { alignSelf: 'stretch', marginTop: 28 }]} onPress={() => router.back()}>
            <Text style={styles.primaryText}>Volver al nivel</Text>
          </TouchableOpacity>
          {mode === 'quiz' && (
            <TouchableOpacity style={[styles.secondary, { alignSelf: 'stretch', marginTop: 10 }]} onPress={restart}>
              <Ionicons name="refresh" size={16} color={P.body} />
              <Text style={styles.secondaryText}>Repetir práctica</Text>
            </TouchableOpacity>
          )}
        </View>
      </SafeAreaView>
    );
  }

  if (!phrase) return null;
  const answered = picked !== null;
  const reveal = mode === 'learn' || answered;

  return (
    <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
      <View style={styles.topBar}>
        <TouchableOpacity onPress={() => router.back()} style={styles.back}>
          <Ionicons name="close" size={24} color={P.text} />
        </TouchableOpacity>
        <Text style={styles.topTitle} numberOfLines={1}>{level.name} · {title} {idx + 1} / {total}</Text>
        <View style={{ width: 40 }} />
      </View>
      <View style={styles.bar}><View style={[styles.barFill, { width: `${((idx + (answered || mode === 'learn' ? 1 : 0)) / total) * 100}%` }]} /></View>

      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.card}>
          <View style={styles.cardTop}>
            <Text style={styles.cardKicker}>{mode === 'quiz' ? 'ESCUCHA LA RADIO' : 'FRASE CLAVE'}</Text>
            <View style={styles.facTag}><Text style={styles.facText}>{FACILITY_LABEL[phrase.facility] || 'Ground'}</Text></View>
          </View>

          {reveal ? (
            <>
              <Text style={styles.en}>{phrase.en}</Text>
              {!!phrase.es && <Text style={styles.es}>{phrase.es}</Text>}
            </>
          ) : (
            <View style={styles.hidden}>
              <Ionicons name="radio-outline" size={30} color={P.amberSoft} />
              <Text style={styles.hiddenText}>Escucha y responde. La frase aparece cuando contestes.</Text>
            </View>
          )}

          <View style={styles.audioRow}>
            <TouchableOpacity style={styles.audioBtn} onPress={() => play(phrase.en, phrase.facility, true, 'main')}>
              {playing === 'main' ? <ActivityIndicator size="small" color={P.amberSoft} /> : <Ionicons name="radio" size={18} color={P.amberSoft} />}
              <Text style={styles.audioText}>Escuchar como en la radio</Text>
            </TouchableOpacity>
            {reveal && (
              <TouchableOpacity style={styles.audioClear} onPress={() => play(phrase.en, phrase.facility, false, 'clear')}>
                {playing === 'clear' ? <ActivityIndicator size="small" color={P.body} /> : <Ionicons name="volume-high" size={18} color={P.body} />}
              </TouchableOpacity>
            )}
          </View>
        </View>

        {reveal && (!!phrase.atc || !!phrase.pilot) && (
          <TouchableOpacity
            style={styles.exchange}
            activeOpacity={0.8}
            testID="phrase-exchange"
            // The whole exchange as heard on the frequency: controller, then the pilot's readback (two voices)
            onPress={() => (phrase.atc && phrase.pilot
              ? play('', phrase.facility, true, 'atc', apiService.getExchangeAudioUrl(phrase.atc, phrase.pilot, phrase.facility, voice))
              : play(phrase.atc || phrase.pilot, phrase.facility, true, 'atc'))}
          >
            {!!phrase.atc && (
              <View style={styles.exLine}>
                <Text style={styles.exWho}>ATC</Text>
                <Text style={styles.exText}>{phrase.atc}</Text>
                {playing === 'atc' ? <ActivityIndicator size="small" color={P.muted} /> : <Ionicons name="play-circle-outline" size={18} color={P.muted} />}
              </View>
            )}
            {!!phrase.pilot && (
              <View style={styles.exLine}>
                <Text style={[styles.exWho, { color: P.greenText }]}>Piloto</Text>
                <Text style={styles.exText}>{phrase.pilot}</Text>
              </View>
            )}
          </TouchableOpacity>
        )}

        {!!question && options.length > 0 && (
          <View style={{ marginTop: 16 }}>
            <Text style={styles.question}>{question}</Text>
            {options.map((op, i) => {
              const ok = answered && i === correct;
              const bad = answered && i === picked && i !== correct;
              return (
                <TouchableOpacity
                  key={i}
                  activeOpacity={answered ? 1 : 0.8}
                  onPress={() => choose(i)}
                  style={[
                    styles.option,
                    ok && { backgroundColor: P.greenBg, borderColor: P.green },
                    bad && { backgroundColor: P.redBg, borderColor: P.red },
                  ]}
                >
                  <Text style={[styles.optionText, ok && { color: '#BFF0D6' }, bad && { color: P.redText }]}>{op}</Text>
                  {ok && <Text style={[styles.badge, { color: P.greenText }]}>Correcto</Text>}
                  {bad && <Text style={[styles.badge, { color: P.redText }]}>No</Text>}
                </TouchableOpacity>
              );
            })}
          </View>
        )}
      </ScrollView>

      <View style={styles.footer}>
        <TouchableOpacity style={[styles.secondary, { flex: 1 }]} onPress={() => play(phrase.en, phrase.facility, true, 'main')}>
          <Ionicons name="repeat" size={16} color={P.body} />
          <Text style={styles.secondaryText}>Repetir audio</Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.primary, { flex: 1 }, mode === 'quiz' && !answered && { opacity: 0.4 }]}
          disabled={mode === 'quiz' && !answered}
          onPress={next}
        >
          <Text style={styles.primaryText}>{idx + 1 >= total ? 'Terminar' : 'Siguiente'}</Text>
          <Ionicons name="arrow-forward" size={16} color={P.amberInk} />
        </TouchableOpacity>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: P.bg },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: P.bg },
  topBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 8, paddingVertical: 4 },
  back: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center' },
  topTitle: { color: P.body, fontSize: 14, fontWeight: '600', flex: 1, textAlign: 'center' },
  bar: { height: 4, backgroundColor: P.line, marginHorizontal: 16, borderRadius: 2, overflow: 'hidden' },
  barFill: { height: 4, backgroundColor: P.amber },
  content: { padding: 16, paddingBottom: 24 },
  card: { backgroundColor: P.card, borderRadius: 16, borderWidth: 1, borderColor: P.line, padding: 16 },
  cardTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 },
  cardKicker: { color: P.amber, fontSize: 11, fontWeight: '700', letterSpacing: 1.2 },
  facTag: { backgroundColor: P.cardAlt, borderRadius: 10, paddingHorizontal: 8, paddingVertical: 3 },
  facText: { color: P.muted, fontSize: 11, fontWeight: '600' },
  en: { color: P.text, fontSize: 24, fontWeight: '700', lineHeight: 30 },
  es: { color: P.muted, fontSize: 14, lineHeight: 20, marginTop: 8 },
  hidden: { alignItems: 'center', gap: 10, paddingVertical: 18 },
  hiddenText: { color: P.muted, fontSize: 13, textAlign: 'center' },
  audioRow: { flexDirection: 'row', gap: 8, marginTop: 14 },
  audioBtn: {
    flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, minHeight: 46,
    borderRadius: 12, borderWidth: 1, borderColor: P.amber, backgroundColor: P.amberBg,
  },
  audioText: { color: P.amberSoft, fontSize: 14, fontWeight: '600' },
  audioClear: { width: 46, minHeight: 46, borderRadius: 12, borderWidth: 1, borderColor: P.line, alignItems: 'center', justifyContent: 'center' },
  exchange: { backgroundColor: P.card, borderRadius: 14, borderWidth: 1, borderColor: P.line, padding: 12, marginTop: 12, gap: 10 },
  exLine: { flexDirection: 'row', alignItems: 'flex-start', gap: 8 },
  exWho: { color: P.amberSoft, fontSize: 12, fontWeight: '700', width: 44, marginTop: 1 },
  exText: { color: P.body, fontSize: 13, lineHeight: 19, flex: 1 },
  question: { color: P.text, fontSize: 15, fontWeight: '600', marginBottom: 8 },
  option: {
    flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: P.card, borderWidth: 1, borderColor: P.line,
    borderRadius: 12, paddingHorizontal: 14, paddingVertical: 12, marginBottom: 8, minHeight: 48,
  },
  optionText: { color: P.body, fontSize: 14, flex: 1 },
  badge: { fontSize: 12, fontWeight: '700' },
  footer: { flexDirection: 'row', gap: 10, padding: 16, paddingTop: 8, borderTopWidth: 1, borderTopColor: P.line },
  primary: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6,
    backgroundColor: P.amber, borderRadius: 12, minHeight: 48,
  },
  primaryText: { color: P.amberInk, fontSize: 15, fontWeight: '700' },
  secondary: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6,
    backgroundColor: P.cardAlt, borderRadius: 12, minHeight: 48, borderWidth: 1, borderColor: P.line,
  },
  secondaryText: { color: P.body, fontSize: 14, fontWeight: '600' },
  resultWrap: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24 },
  resultIcon: { width: 84, height: 84, borderRadius: 42, alignItems: 'center', justifyContent: 'center', marginBottom: 16 },
  resultTitle: { color: P.text, fontSize: 28, fontWeight: '700' },
  resultSub: { color: P.muted, fontSize: 14, lineHeight: 20, textAlign: 'center', marginTop: 8 },
});
