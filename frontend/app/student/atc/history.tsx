import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useFocusEffect } from 'expo-router';
import { apiService } from '../../../src/utils/api';
import { useAppStore } from '../../../src/store/appStore';

const C = { bg: '#0A0E14', card: '#121823', border: '#1E2A3A', atc: '#2196F3', green: '#4CAF50', instr: '#FF9800', red: '#F44336', text: '#E8EEF5', dim: '#8A99AD' };

function scoreColor(s: any) {
  if (typeof s !== 'number') return C.dim;
  if (s >= 80) return C.green; if (s >= 60) return C.instr; return C.red;
}

export default function History() {
  const { accessCode } = useAppStore();
  const [rows, setRows] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useFocusEffect(useCallback(() => {
    if (!accessCode) { setLoading(false); return; }
    setLoading(true);
    apiService.atcTrainerHistory(accessCode)
      .then((d) => setRows(d || [])).catch(() => setRows([])).finally(() => setLoading(false));
  }, [accessCode]));

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.iconBtn}><Ionicons name="arrow-back" size={22} color={C.text} /></TouchableOpacity>
        <Text style={styles.title}>Historial ATC</Text>
        <View style={{ width: 38 }} />
      </View>

      {loading ? (
        <ActivityIndicator color={C.atc} style={{ marginTop: 40 }} />
      ) : rows.length === 0 ? (
        <View style={styles.empty}>
          <Ionicons name="time-outline" size={56} color={C.dim} />
          <Text style={styles.emptyText}>Aún no tienes intentos</Text>
          <Text style={styles.emptySub}>Completa un escenario para ver tu progreso aquí.</Text>
        </View>
      ) : (
        <ScrollView contentContainerStyle={{ padding: 16 }}>
          {rows.map((r) => (
            <TouchableOpacity
              key={r.id}
              style={styles.row}
              onPress={() => router.push({ pathname: '/student/atc/debrief', params: { attemptId: r.id } })}
            >
              <View style={[styles.scoreBubble, { borderColor: scoreColor(r.overall_score) }]}>
                <Text style={[styles.scoreText, { color: scoreColor(r.overall_score) }]}>
                  {r.debrief_status === 'ready' && typeof r.overall_score === 'number' ? r.overall_score : '—'}
                </Text>
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.rowName} numberOfLines={1}>{r.scenario_name}</Text>
                <Text style={styles.rowMeta}>{new Date(r.created_at).toLocaleDateString()} · {r.duration_s}s · {r.mode === 'guided' ? 'Guiado' : 'Evaluación'}</Text>
                {!!r.radio && (
                  <Text style={styles.rowMeta}>
                    Radio: {r.radio.wrong_freq?.length || 0} frec. incorrecta · {r.radio.busy_tx || 0} ocupada · {r.radio.unanswered || 0} sin responder
                  </Text>
                )}
                {r.debrief_status !== 'ready' && <Text style={styles.rowUnavail}>Evaluación no disponible</Text>}
              </View>
              <Ionicons name="chevron-forward" size={20} color={C.dim} />
            </TouchableOpacity>
          ))}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: C.bg },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: C.border },
  iconBtn: { padding: 8 },
  title: { color: C.text, fontSize: 18, fontWeight: '700' },
  empty: { alignItems: 'center', marginTop: 80, paddingHorizontal: 40 },
  emptyText: { color: C.text, fontSize: 17, fontWeight: '600', marginTop: 14 },
  emptySub: { color: C.dim, fontSize: 13, textAlign: 'center', marginTop: 8 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 14, backgroundColor: C.card, borderRadius: 12, padding: 14, marginBottom: 10, borderWidth: 1, borderColor: C.border },
  scoreBubble: { width: 48, height: 48, borderRadius: 24, borderWidth: 3, alignItems: 'center', justifyContent: 'center' },
  scoreText: { fontSize: 16, fontWeight: '800' },
  rowName: { color: C.text, fontSize: 15, fontWeight: '700' },
  rowMeta: { color: C.dim, fontSize: 12, marginTop: 3 },
  rowUnavail: { color: C.instr, fontSize: 12, marginTop: 3 },
});
