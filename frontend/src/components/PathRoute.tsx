import React from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, RefreshControl, Alert, Platform } from 'react-native';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router } from 'expo-router';
import { tutorialRef } from '../tutorial/targets';
import { P, PathSection, pathSummary, levelProgress } from '../utils/pathLevels';

interface Props {
  sections: PathSection[];
  refreshing: boolean;
  onRefresh: () => void;
}

export default function PathRoute({ sections, refreshing, onRefresh }: Props) {
  const sum = pathSummary(sections);
  const current = sections[sum.currentIndex];
  const allDone = sum.completed === sum.total && sum.total > 0;

  const openLevel = (s: PathSection, i: number) => {
    if (!s.unlocked) {
      const msg = `Completa el nivel ${i} para desbloquear "${s.name}".`;
      if (Platform.OS === 'web') window.alert(msg);
      else Alert.alert('Nivel bloqueado', msg);
      return;
    }
    router.push({ pathname: '/student/level', params: { id: s.id } });
  };

  return (
    <ScrollView
      style={styles.wrap}
      contentContainerStyle={styles.content}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={P.amber} />}
    >
      <Text style={styles.kicker}>PATH · INGLÉS AERONÁUTICO</Text>
      <Text style={styles.h1}>Tu ruta de vuelo</Text>

      <View style={styles.progressCard}>
        <View style={styles.progressTop}>
          <Text style={styles.progressTitle} numberOfLines={1}>
            {allDone ? `¡Ruta completada! · ${sum.total} niveles` : `Nivel ${sum.currentIndex + 1} de ${sum.total} · ${current?.name || ''}`}
          </Text>
          <Text style={styles.progressPct}>{sum.percent}%</Text>
        </View>
        <View style={styles.bar}>
          <View style={[styles.barFill, { width: `${sum.percent}%` }]} />
        </View>
        <Text style={styles.progressMeta}>
          {sum.phrasesLearned} frase{sum.phrasesLearned === 1 ? '' : 's'} aprendida{sum.phrasesLearned === 1 ? '' : 's'} · {sum.completed} nivel{sum.completed === 1 ? '' : 'es'} completado{sum.completed === 1 ? '' : 's'}
        </Text>
      </View>

      <View style={styles.route}>
        {sections.map((s, i) => {
          const st = s.completed ? 'done' : s.unlocked ? 'now' : 'lock';
          const last = i === sections.length - 1;
          const pct = Math.round(levelProgress(s) * 100);
          return (
            <TouchableOpacity key={s.id} ref={i === sum.currentIndex ? tutorialRef('path-level') : undefined} style={styles.row} activeOpacity={0.8} onPress={() => openLevel(s, i)}>
              <View style={styles.rail}>
                <View style={[
                  styles.dot,
                  st === 'done' && { backgroundColor: P.greenDark, borderColor: P.green },
                  st === 'now' && { backgroundColor: P.amber, borderColor: '#FFD58A' },
                ]}>
                  {st === 'done' ? (
                    <Ionicons name="checkmark" size={18} color={P.greenInk} />
                  ) : (
                    <Text style={[styles.dotText, st === 'now' && { color: P.amberInk }]}>{i + 1}</Text>
                  )}
                </View>
                {!last && <View style={[styles.railLine, st === 'done' && { backgroundColor: P.green }]} />}
              </View>
              <View style={styles.rowBody}>
                <View style={{ flex: 1 }}>
                  <Text style={[styles.rowTitle, st === 'lock' && { color: '#9AA8BD' }]} numberOfLines={1}>{s.name}</Text>
                  {!!s.subtitle && <Text style={styles.rowSub} numberOfLines={1}>{s.subtitle}</Text>}
                </View>
                <View style={[
                  styles.tag,
                  st === 'done' && { backgroundColor: P.greenBg },
                  st === 'now' && { backgroundColor: P.amberBg },
                ]}>
                  {st === 'lock' && <Ionicons name="lock-closed" size={10} color={P.muted} />}
                  <Text style={[
                    styles.tagText,
                    st === 'done' && { color: P.greenText },
                    st === 'now' && { color: P.amberSoft },
                  ]}>
                    {st === 'done' ? 'Completado' : st === 'now' ? (pct > 0 ? `En curso · ${pct}%` : 'En curso') : 'Bloqueado'}
                  </Text>
                </View>
              </View>
            </TouchableOpacity>
          );
        })}
      </View>

      {current && !allDone && (
        <TouchableOpacity style={styles.cta} activeOpacity={0.85} onPress={() => openLevel(current, sum.currentIndex)}>
          <Text style={styles.ctaText}>Continuar nivel {sum.currentIndex + 1}</Text>
          <Ionicons name="arrow-forward" size={18} color={P.amberInk} />
        </TouchableOpacity>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  wrap: { flex: 1, backgroundColor: P.bg },
  content: { padding: 16, paddingBottom: 40 },
  kicker: { color: P.amber, fontSize: 11, fontWeight: '700', letterSpacing: 1.2 },
  h1: { color: P.text, fontSize: 26, fontWeight: '700', marginTop: 4, marginBottom: 14 },
  progressCard: { backgroundColor: P.card, borderRadius: 16, borderWidth: 1, borderColor: P.line, padding: 14, marginBottom: 18 },
  progressTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10 },
  progressTitle: { color: P.text, fontSize: 14, fontWeight: '600', flex: 1 },
  progressPct: { color: P.amberSoft, fontSize: 15, fontWeight: '700' },
  bar: { height: 8, borderRadius: 4, backgroundColor: P.line, marginTop: 10, overflow: 'hidden' },
  barFill: { height: 8, borderRadius: 4, backgroundColor: P.amber },
  progressMeta: { color: P.muted, fontSize: 12, marginTop: 8 },
  route: { marginBottom: 8 },
  row: { flexDirection: 'row', minHeight: 64 },
  rail: { width: 40, alignItems: 'center' },
  dot: {
    width: 34, height: 34, borderRadius: 17, borderWidth: 2, borderColor: '#2A3955', backgroundColor: P.card,
    alignItems: 'center', justifyContent: 'center',
  },
  dotText: { color: P.faint, fontSize: 14, fontWeight: '700' },
  railLine: { flex: 1, width: 3, backgroundColor: P.line, marginVertical: 2, borderRadius: 2 },
  rowBody: { flex: 1, flexDirection: 'row', alignItems: 'flex-start', gap: 8, paddingLeft: 10, paddingTop: 5, paddingBottom: 14 },
  rowTitle: { color: P.text, fontSize: 15, fontWeight: '600' },
  rowSub: { color: P.muted, fontSize: 12, marginTop: 2 },
  tag: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: P.cardAlt, borderRadius: 10, paddingHorizontal: 8, paddingVertical: 4 },
  tagText: { color: P.muted, fontSize: 11, fontWeight: '600' },
  cta: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8,
    backgroundColor: P.amber, borderRadius: 14, minHeight: 52, marginTop: 4,
  },
  ctaText: { color: P.amberInk, fontSize: 15, fontWeight: '700' },
});
