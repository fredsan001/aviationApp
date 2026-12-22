import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useLocalSearchParams, useFocusEffect } from 'expo-router';
import { useAppStore } from '../../src/store/appStore';
import { apiService } from '../../src/utils/api';
import { P, PathSection, LevelStep, levelSteps } from '../../src/utils/pathLevels';
import { useTutorialAutoStart } from '../../src/tutorial/store';
import { tutorialRef, useTutorialScroll } from '../../src/tutorial/targets';

const STEP_ICON: Record<string, any> = {
  intro: 'school-outline',
  vocab: 'book-outline',
  videos: 'play-circle-outline',
  practice: 'headset-outline',
  pron: 'mic-outline',
  sim: 'radio-outline',
  eval: 'ribbon-outline',
};

export default function LevelScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { accessCode } = useAppStore();
  const [sections, setSections] = useState<PathSection[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [open, setOpen] = useState<string | null>(null);

  const load = async () => {
    if (!accessCode) return;
    try {
      const data = await apiService.getStudentPathSections(accessCode);
      setSections(data.sections || []);
    } catch (e) {
      console.error('Error loading level:', e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useFocusEffect(useCallback(() => { load(); }, [accessCode, id]));

  const index = sections.findIndex((s) => s.id === id);
  const level = sections[index];
  const scroll = useTutorialScroll('/student/level');
  useTutorialAutoStart('level', !loading && !!level, { pass: level?.pass_score });

  if (loading) {
    return <View style={styles.center}><ActivityIndicator size="large" color={P.amber} /></View>;
  }
  if (!level) {
    return (
      <SafeAreaView style={styles.container}>
        <TouchableOpacity onPress={() => router.back()} style={styles.back}><Ionicons name="arrow-back" size={22} color={P.text} /></TouchableOpacity>
        <Text style={[styles.desc, { padding: 16 }]}>Este nivel ya no está disponible.</Text>
      </SafeAreaView>
    );
  }

  const steps = levelSteps(level);
  const now = steps.find((s) => s.state === 'now');
  const chips = (level.keywords && level.keywords.length ? level.keywords : (level.phrases || []).map((p) => p.en)).slice(0, 8);
  const videosDone = (level.videos?.length || 0) === 0 || level.videos_completed >= level.videos.length;

  const runStep = (st: LevelStep) => {
    if (st.state === 'lock') return;
    switch (st.key) {
      case 'intro':
        if (level.intro_video) router.push({ pathname: '/student/lesson' as any, params: { id: level.intro_video.id } });
        break;
      case 'vocab':
        router.push({ pathname: '/student/phrases', params: { sectionId: level.id, mode: 'learn' } });
        break;
      case 'practice':
        router.push({ pathname: '/student/readback' as any, params: { sectionId: level.id, name: level.name } });
        break;
      case 'pron':
        router.push({ pathname: '/student/pronunciation' as any, params: { sectionId: level.id, name: level.name } });
        break;
      case 'sim':
        router.push('/student/atc');
        break;
      case 'videos':
      case 'eval':
        setOpen(open === st.key ? null : st.key);
        break;
    }
  };

  const ctaLabel: Record<string, string> = {
    intro: 'Ver la clase',
    vocab: (level.learned?.length || 0) > 0 ? 'Seguir con el vocabulario' : 'Empezar el vocabulario',
    videos: 'Ver los videos',
    practice: (level.quiz_best || 0) > 0 ? 'Seguir con la práctica' : 'Empezar la práctica',
    pron: 'Practicar la pronunciación',
    eval: 'Ir a la evaluación',
  };

  return (
    <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
      <View style={styles.topBar}>
        <TouchableOpacity onPress={() => router.back()} style={styles.back}>
          <Ionicons name="arrow-back" size={22} color={P.text} />
        </TouchableOpacity>
        <Text style={styles.topKicker}>NIVEL {index + 1} DE {sections.length}</Text>
        <View style={{ width: 40 }} />
      </View>

      <ScrollView
        {...scroll}
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={P.amber} />}
      >
        <Text style={styles.h1}>{level.name}</Text>
        {!!(level.description || level.subtitle) && <Text style={styles.desc}>{level.description || level.subtitle}</Text>}

        {chips.length > 0 && (
          <View style={styles.chips}>
            {chips.map((c, i) => (
              <View key={i} style={styles.chip}><Text style={styles.chipText}>{c}</Text></View>
            ))}
          </View>
        )}

        {steps.map((st, i) => (
          <View key={st.key}>
            <TouchableOpacity
              ref={tutorialRef(`level-step-${st.key}`)}
              activeOpacity={st.state === 'lock' ? 1 : 0.8}
              onPress={() => runStep(st)}
              style={[styles.step, st.state === 'now' && { borderColor: P.amber }]}
            >
              <View style={[
                styles.stepIcon,
                st.state === 'done' && { backgroundColor: P.greenDark },
                st.state === 'now' && { backgroundColor: P.amber },
              ]}>
                {st.state === 'done' ? (
                  <Ionicons name="checkmark" size={18} color={P.greenInk} />
                ) : st.state === 'lock' ? (
                  <Ionicons name="lock-closed" size={16} color={P.muted} />
                ) : (
                  <Ionicons name={STEP_ICON[st.key]} size={18} color={st.state === 'now' ? P.amberInk : P.muted} />
                )}
              </View>
              <View style={{ flex: 1 }}>
                <Text style={[styles.stepTitle, st.state === 'lock' && { color: '#9AA8BD' }]}>{i + 1}. {st.title}</Text>
                <Text style={styles.stepSub}>{st.sub}</Text>
              </View>
              {!!st.label && (
                <Text style={[
                  styles.stepState,
                  st.state === 'done' && { color: P.greenText },
                  st.state === 'now' && { color: P.amberSoft },
                ]}>{st.label}</Text>
              )}
              {(st.key === 'videos' || st.key === 'eval') && st.state !== 'lock' && (
                <Ionicons name={open === st.key ? 'chevron-up' : 'chevron-down'} size={16} color={P.muted} />
              )}
            </TouchableOpacity>

            {open === 'videos' && st.key === 'videos' && (
              <View style={styles.subList}>
                {level.videos.map((v: any) => (
                  <TouchableOpacity
                    key={v.id}
                    style={styles.subRow}
                    onPress={() => router.push({ pathname: '/student/player', params: { id: v.id } })}
                  >
                    <Ionicons name={v.completed ? 'checkmark-circle' : 'play-circle-outline'} size={20} color={v.completed ? P.greenText : P.amber} />
                    <Text style={styles.subRowText} numberOfLines={1}>{v.title}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            )}

            {open === 'eval' && st.key === 'eval' && (
              <View style={styles.evalRow}>
                {(['written', 'audio'] as const).map((type) => {
                  const passed = type === 'written' ? level.written_passed : level.audio_passed;
                  return (
                    <TouchableOpacity
                      key={type}
                      style={[styles.evalBtn, passed && { borderColor: P.green, backgroundColor: P.greenBg }]}
                      disabled={passed || !videosDone}
                      onPress={() => router.push({ pathname: '/student/section-eval', params: { sectionId: level.id, type, name: level.name } })}
                    >
                      <Ionicons
                        name={passed ? 'checkmark-circle' : type === 'written' ? 'create-outline' : 'headset-outline'}
                        size={16}
                        color={passed ? P.greenText : P.text}
                      />
                      <Text style={[styles.evalText, passed && { color: P.greenText }]}>{type === 'written' ? 'Escrita' : 'Audio'}</Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
            )}
          </View>
        ))}

        {level.completed ? (
          <View style={styles.doneBox}>
            <Ionicons name="trophy" size={20} color={P.greenText} />
            <Text style={styles.doneText}>Nivel completado. El siguiente ya está desbloqueado.</Text>
          </View>
        ) : now ? (
          <TouchableOpacity style={styles.cta} activeOpacity={0.85} onPress={() => runStep(now)}>
            <Text style={styles.ctaText}>{ctaLabel[now.key] || 'Continuar'}</Text>
            <Ionicons name="arrow-forward" size={18} color={P.amberInk} />
          </TouchableOpacity>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: P.bg },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: P.bg },
  topBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 8, paddingVertical: 4 },
  back: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center' },
  topKicker: { color: P.amber, fontSize: 12, fontWeight: '700', letterSpacing: 1.2 },
  content: { padding: 16, paddingTop: 4, paddingBottom: 40 },
  h1: { color: P.text, fontSize: 28, fontWeight: '700' },
  desc: { color: P.muted, fontSize: 14, lineHeight: 20, marginTop: 6 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 14, marginBottom: 6 },
  chip: { backgroundColor: P.cardAlt, borderRadius: 14, paddingHorizontal: 10, paddingVertical: 6, borderWidth: 1, borderColor: P.line },
  chipText: { color: P.body, fontSize: 12, fontWeight: '500' },
  step: {
    flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: P.card, borderRadius: 14,
    borderWidth: 1, borderColor: P.line, padding: 12, marginTop: 10, minHeight: 64,
  },
  stepIcon: { width: 36, height: 36, borderRadius: 10, backgroundColor: P.cardAlt, alignItems: 'center', justifyContent: 'center' },
  stepTitle: { color: P.text, fontSize: 15, fontWeight: '600' },
  stepSub: { color: P.muted, fontSize: 12, marginTop: 2 },
  stepState: { color: P.muted, fontSize: 12, fontWeight: '600' },
  subList: { backgroundColor: P.card, borderRadius: 12, marginTop: 6, paddingVertical: 4, borderWidth: 1, borderColor: P.line },
  subRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 12, minHeight: 44 },
  subRowText: { color: P.body, fontSize: 14, flex: 1 },
  evalRow: { flexDirection: 'row', gap: 10, marginTop: 6 },
  evalBtn: {
    flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, minHeight: 44,
    borderRadius: 12, borderWidth: 1, borderColor: P.amber, backgroundColor: P.amberBg,
  },
  evalText: { color: P.text, fontSize: 14, fontWeight: '600' },
  cta: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8,
    backgroundColor: P.amber, borderRadius: 14, minHeight: 52, marginTop: 20,
  },
  ctaText: { color: P.amberInk, fontSize: 15, fontWeight: '700' },
  doneBox: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: P.greenBg, borderRadius: 14, padding: 14, marginTop: 20 },
  doneText: { color: P.greenText, fontSize: 14, flex: 1 },
});
