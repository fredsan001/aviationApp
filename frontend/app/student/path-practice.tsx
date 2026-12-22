import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useFocusEffect } from 'expo-router';
import { useAppStore } from '../../src/store/appStore';
import { apiService } from '../../src/utils/api';
import { P, PathSection } from '../../src/utils/pathLevels';

/**
 * Practice hub (Práctica tab): the exercises of every path level in one place, to repeat them at any time
 * without going through the level screen. Same screens and the same saved progress as in the path.
 */
export default function PathPracticeScreen() {
  const { accessCode } = useAppStore();
  const [sections, setSections] = useState<PathSection[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(false);

  const load = async () => {
    if (!accessCode) return;
    try {
      const data = await apiService.getStudentPathSections(accessCode);
      setSections(data.sections || []);
      setError(false);
    } catch {
      setError(true);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useFocusEffect(useCallback(() => { load(); }, [accessCode]));

  const go = (lv: PathSection, kind: 'vocab' | 'readback' | 'pron') => {
    if (kind === 'vocab') router.push({ pathname: '/student/phrases', params: { sectionId: lv.id, mode: 'learn' } });
    else if (kind === 'readback') router.push({ pathname: '/student/readback' as any, params: { sectionId: lv.id, name: lv.name } });
    else router.push({ pathname: '/student/pronunciation' as any, params: { sectionId: lv.id, name: lv.name } });
  };

  return (
    <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
      <View style={styles.topBar}>
        <TouchableOpacity onPress={() => router.back()} style={styles.back} accessibilityLabel="Volver">
          <Ionicons name="arrow-back" size={22} color={P.text} />
        </TouchableOpacity>
        <Text style={styles.topKicker}>PRÁCTICAS DE LAS CLASES</Text>
        <View style={{ width: 40 }} />
      </View>

      {loading ? (
        <View style={styles.center}><ActivityIndicator size="large" color={P.amber} /></View>
      ) : (
        <ScrollView
          contentContainerStyle={styles.content}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={P.amber} />}
        >
          <Text style={styles.h1}>Repasa cada nivel</Text>
          <Text style={styles.desc}>
            Los mismos ejercicios de las clases de tu ruta. Tu progreso se guarda igual que en el nivel.
          </Text>

          {error && (
            <View style={styles.note}>
              <Ionicons name="cloud-offline-outline" size={18} color={P.redText} />
              <Text style={styles.noteText}>No se pudieron cargar los niveles. Desliza hacia abajo para reintentar.</Text>
            </View>
          )}
          {!error && sections.length === 0 && (
            <Text style={[styles.desc, { marginTop: 24 }]}>Todavía no hay niveles en tu ruta.</Text>
          )}

          {sections.map((lv, i) => {
            const nP = lv.phrases?.length || 0;
            const locked = !lv.unlocked;
            const scores = Object.values(lv.pron || {});
            const pronAvg = scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : 0;
            const learned = lv.learned?.length || 0;
            return (
              <View key={lv.id} testID={`path-practice-level-${i + 1}`} style={[styles.card, locked && { opacity: 0.55 }]}>
                <View style={styles.cardHead}>
                  <View style={[styles.num, lv.completed && { backgroundColor: P.greenDark }]}>
                    {lv.completed
                      ? <Ionicons name="checkmark" size={16} color={P.greenInk} />
                      : locked
                        ? <Ionicons name="lock-closed" size={14} color={P.muted} />
                        : <Text style={styles.numText}>{i + 1}</Text>}
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.kicker}>NIVEL {i + 1}</Text>
                    <Text style={styles.name} numberOfLines={2}>{lv.name}</Text>
                  </View>
                </View>

                {locked ? (
                  <Text style={styles.lockText}>Se desbloquea al completar el nivel anterior en tu ruta.</Text>
                ) : nP === 0 ? (
                  <Text style={styles.lockText}>Este nivel aún no tiene frases para practicar.</Text>
                ) : (
                  <View style={styles.row}>
                    <Btn icon="book-outline" title="Vocabulario" sub={`${learned}/${nP}`} onPress={() => go(lv, 'vocab')} testID={`pp-vocab-${i + 1}`} />
                    <Btn icon="headset-outline" title="Readback" sub={lv.quiz_best ? `Mejor ${lv.quiz_best}%` : 'Nuevo'}
                      done={(lv.quiz_best || 0) >= lv.pass_score} onPress={() => go(lv, 'readback')} testID={`pp-readback-${i + 1}`} />
                    <Btn icon="mic-outline" title="Pronunciación" sub={scores.length ? `${pronAvg}%` : 'Nuevo'}
                      done={scores.length >= nP} onPress={() => go(lv, 'pron')} testID={`pp-pron-${i + 1}`} />
                  </View>
                )}
              </View>
            );
          })}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

function Btn({ icon, title, sub, done, onPress, testID }: { icon: any; title: string; sub: string; done?: boolean; onPress: () => void; testID?: string }) {
  return (
    <TouchableOpacity style={[styles.btn, done && { borderColor: P.green }]} activeOpacity={0.8} onPress={onPress} testID={testID}>
      <Ionicons name={icon} size={20} color={done ? P.greenText : P.amber} />
      <Text style={styles.btnTitle} numberOfLines={1}>{title}</Text>
      <Text style={[styles.btnSub, done && { color: P.greenText }]} numberOfLines={1}>{sub}</Text>
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: P.bg },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  topBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 8, paddingVertical: 4 },
  back: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center' },
  topKicker: { color: P.amber, fontSize: 12, fontWeight: '700', letterSpacing: 1.2 },
  content: { padding: 16, paddingTop: 4, paddingBottom: 40 },
  h1: { color: P.text, fontSize: 26, fontWeight: '700' },
  desc: { color: P.muted, fontSize: 14, lineHeight: 20, marginTop: 6 },
  note: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: P.redBg, borderRadius: 12, padding: 12, marginTop: 16 },
  noteText: { color: P.redText, fontSize: 13, flex: 1 },
  card: { backgroundColor: P.card, borderRadius: 14, borderWidth: 1, borderColor: P.line, padding: 12, marginTop: 12 },
  cardHead: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  num: { width: 32, height: 32, borderRadius: 10, backgroundColor: P.cardAlt, alignItems: 'center', justifyContent: 'center' },
  numText: { color: P.amber, fontSize: 14, fontWeight: '700' },
  kicker: { color: P.faint, fontSize: 11, fontWeight: '700', letterSpacing: 1 },
  name: { color: P.text, fontSize: 16, fontWeight: '600', marginTop: 1 },
  lockText: { color: P.muted, fontSize: 13, marginTop: 10 },
  row: { flexDirection: 'row', gap: 8, marginTop: 12 },
  btn: {
    flex: 1, alignItems: 'center', gap: 3, backgroundColor: P.cardAlt, borderRadius: 12, borderWidth: 1, borderColor: P.line,
    paddingVertical: 10, paddingHorizontal: 4, minHeight: 72,
  },
  btnTitle: { color: P.text, fontSize: 12, fontWeight: '600' },
  btnSub: { color: P.muted, fontSize: 11 },
});
