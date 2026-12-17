import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useLocalSearchParams } from 'expo-router';
import { apiService } from '../../../src/utils/api';

const C = { bg: '#0A0E14', card: '#121823', border: '#1E2A3A', atc: '#2196F3', pilot: '#00BCD4', instr: '#FF9800', green: '#4CAF50', red: '#F44336', text: '#E8EEF5', dim: '#8A99AD' };

const DIM_LABELS: Record<string, string> = { procedure: 'Procedimiento', comprehension: 'Comprensión', phraseology: 'Fraseología', delivery: 'Entrega' };

function scoreColor(s: any) {
  if (typeof s !== 'number') return C.dim;
  if (s >= 80) return C.green;
  if (s >= 60) return C.instr;
  return C.red;
}

export default function Debrief() {
  const { attemptId } = useLocalSearchParams<{ attemptId: string }>();
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiService.atcTrainerDebrief(attemptId!)
      .then(setData).catch(() => setData(null)).finally(() => setLoading(false));
  }, [attemptId]);

  if (loading) return <SafeAreaView style={styles.container}><ActivityIndicator color={C.atc} style={{ marginTop: 60 }} /></SafeAreaView>;
  if (!data) return <SafeAreaView style={styles.container}><Text style={styles.err}>No se pudo cargar el debrief</Text></SafeAreaView>;

  const d = data.debrief;
  const unavailable = data.debrief_status !== 'ready' || !d;
  const overall = d?.overall_score;

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.replace('/student/atc')} style={styles.iconBtn}><Ionicons name="arrow-back" size={22} color={C.text} /></TouchableOpacity>
        <Text style={styles.title}>Debrief</Text>
        <View style={{ width: 38 }} />
      </View>

      <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 40 }}>
        <Text style={styles.scName}>{data.scenario_name}</Text>
        <Text style={styles.sub}>{data.callsign} · {data.mode === 'guided' ? 'Guiado' : 'Evaluación'} · {data.duration_s}s</Text>

        {unavailable ? (
          <View style={styles.unavailBox}>
            <Ionicons name="cloud-offline-outline" size={40} color={C.instr} />
            <Text style={styles.unavailTitle}>Evaluación no disponible</Text>
            <Text style={styles.unavailText}>No pudimos generar la evaluación esta vez. Tu intento quedó registrado. Puedes reintentar el escenario.</Text>
            <TouchableOpacity style={styles.retryBtn} onPress={() => router.replace('/student/atc')}>
              <Text style={styles.retryText}>Volver al catálogo</Text>
            </TouchableOpacity>
          </View>
        ) : (
          <>
            {/* Overall ring */}
            <View style={styles.ringWrap}>
              <View style={[styles.ring, { borderColor: scoreColor(overall) }]}>
                <Text style={[styles.ringScore, { color: scoreColor(overall) }]}>{typeof overall === 'number' ? overall : 'N/A'}</Text>
                <Text style={styles.ringMax}>/100</Text>
              </View>
              <Text style={styles.overallRating}>{d.overall_rating}</Text>
            </View>

            {/* Dimensions */}
            <Text style={styles.sectionTitle}>Dimensiones</Text>
            {Object.keys(DIM_LABELS).map((key) => {
              const dim = d.dimensions?.[key] || {};
              const sc = dim.score;
              return (
                <View key={key} style={styles.dimCard}>
                  <View style={styles.dimHead}>
                    <Text style={styles.dimName}>{DIM_LABELS[key]}</Text>
                    <Text style={[styles.dimScore, { color: scoreColor(sc) }]}>{typeof sc === 'number' ? sc : 'N/A'}</Text>
                  </View>
                  {typeof sc === 'number' && (
                    <View style={styles.bar}><View style={[styles.barFill, { width: `${sc}%`, backgroundColor: scoreColor(sc) }]} /></View>
                  )}
                  {(dim.findings || []).map((f: any, i: number) => (
                    <View key={i} style={styles.finding}>
                      <Ionicons name="ellipse" size={6} color={C.dim} style={{ marginTop: 6 }} />
                      <View style={{ flex: 1 }}>
                        <Text style={styles.findingComment}>{f.comment}</Text>
                        {!!f.evidence && <Text style={styles.findingEvidence}>“{f.evidence}”</Text>}
                      </View>
                    </View>
                  ))}
                </View>
              );
            })}

            {/* Metrics */}
            <Text style={styles.sectionTitle}>Métricas</Text>
            <View style={styles.metricsRow}>
              <Metric label="Tiempo de respuesta" value={fmt(data.metrics?.avg_response_s, 's')} />
              <Metric label="Brevedad (palabras)" value={fmt(data.metrics?.brevity)} />
              <Metric label="Transmisiones" value={fmt(data.metrics?.transmissions)} />
            </View>

            {/* Radio usage */}
            {data.radio && (
              <>
                <Text style={styles.sectionTitle}>Uso de la radio</Text>
                <View testID="atc-radio-usage" style={styles.dimCard}>
                  <RadioRow label="Llamadas en frecuencia incorrecta" n={data.radio.wrong_freq?.length || 0}
                    extra={(data.radio.wrong_freq || []).length ? `(${[...new Set(data.radio.wrong_freq)].join(', ')})` : ''} />
                  <RadioRow label="Transmisiones con la frecuencia ocupada" n={data.radio.busy_tx || 0} />
                  <RadioRow label="Avisos de comunicar recibidos" n={data.radio.hint_shown || 0} warn />
                  <RadioRow label="Veces que usaste 'Mostrar qué debo decir'" n={data.radio.phrase_shown || 0} warn />
                  <RadioRow label="Llamadas del ATC sin responder" n={data.radio.unanswered || 0} />
                  <RadioRow label="Avisos de tráfico respondidos bien" n={data.radio.advisories_ok || 0} good />
                  <RadioRow label="Avisos de tráfico mal o sin responder" n={data.radio.advisories_bad || 0} />
                </View>
              </>
            )}

            {/* Recommendations */}
            {(d.recommendations || []).length > 0 && (
              <>
                <Text style={styles.sectionTitle}>Recomendaciones</Text>
                {d.recommendations.map((r: string, i: number) => (
                  <View key={i} style={styles.recRow}>
                    <Ionicons name="bulb-outline" size={16} color={C.instr} />
                    <Text style={styles.recText}>{r}</Text>
                  </View>
                ))}
              </>
            )}

            {/* Annotated transcript */}
            <Text style={styles.sectionTitle}>Transcripción anotada</Text>
            {(d.annotated_transcript || data.transcript || []).map((m: any, i: number) => (
              <View key={i} style={styles.logItem}>
                <Text style={[styles.logRole, { color: m.role === 'pilot' ? C.pilot : m.role === 'atc' ? C.atc : C.instr }]}>
                  {m.role === 'pilot' ? 'PILOTO' : m.role === 'atc' ? 'ATC' : 'INSTRUCTOR'}
                </Text>
                <Text style={styles.logText}>{m.text}</Text>
                {!!m.note && <Text style={styles.logNote}>→ {m.note}</Text>}
              </View>
            ))}
          </>
        )}

        <TouchableOpacity style={styles.againBtn} onPress={() => router.replace('/student/atc')}>
          <Ionicons name="refresh" size={18} color="#fff" />
          <Text style={styles.againText}>Practicar de nuevo</Text>
        </TouchableOpacity>
      </ScrollView>
    </SafeAreaView>
  );
}

const fmt = (v: any, suffix = '') => (v === undefined || v === null || v === 'N/A') ? 'N/A' : `${v}${suffix}`;
const Metric = ({ label, value }: { label: string; value: string }) => (
  <View style={styles.metric}><Text style={styles.metricValue}>{value}</Text><Text style={styles.metricLabel}>{label}</Text></View>
);

const RadioRow = ({ label, n, extra, good, warn }: { label: string; n: number; extra?: string; good?: boolean; warn?: boolean }) => {
  const color = good ? (n > 0 ? '#4CAF50' : '#8A99AD') : n === 0 ? '#4CAF50' : warn ? '#FF9800' : '#F44336';
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', paddingVertical: 7, gap: 10 }}>
      <View style={{ minWidth: 32, height: 28, borderRadius: 14, alignItems: 'center', justifyContent: 'center', backgroundColor: `${color}22` }}>
        <Text style={{ color, fontWeight: '800', fontSize: 14 }}>{n}</Text>
      </View>
      <Text style={{ color: '#E8EEF5', fontSize: 13, flex: 1 }}>{label} {extra ? <Text style={{ color: '#8A99AD' }}>{extra}</Text> : null}</Text>
    </View>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: C.bg },
  err: { color: C.dim, textAlign: 'center', marginTop: 60 },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: C.border },
  iconBtn: { padding: 8 },
  title: { color: C.text, fontSize: 18, fontWeight: '700' },
  scName: { color: C.text, fontSize: 20, fontWeight: '700' },
  sub: { color: C.dim, fontSize: 13, marginTop: 4 },
  ringWrap: { alignItems: 'center', marginVertical: 20 },
  ring: { width: 120, height: 120, borderRadius: 60, borderWidth: 8, alignItems: 'center', justifyContent: 'center' },
  ringScore: { fontSize: 36, fontWeight: '800' },
  ringMax: { color: C.dim, fontSize: 12 },
  overallRating: { color: C.text, fontSize: 15, textAlign: 'center', marginTop: 14, lineHeight: 21 },
  sectionTitle: { color: C.atc, fontSize: 13, fontWeight: '700', letterSpacing: 0.5, marginTop: 20, marginBottom: 10, textTransform: 'uppercase' },
  dimCard: { backgroundColor: C.card, borderRadius: 12, padding: 14, marginBottom: 10, borderWidth: 1, borderColor: C.border },
  dimHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  dimName: { color: C.text, fontSize: 15, fontWeight: '700' },
  dimScore: { fontSize: 18, fontWeight: '800' },
  bar: { height: 6, backgroundColor: '#1A2230', borderRadius: 3, marginTop: 8, overflow: 'hidden' },
  barFill: { height: '100%', borderRadius: 3 },
  finding: { flexDirection: 'row', gap: 8, marginTop: 10 },
  findingComment: { color: C.text, fontSize: 13, lineHeight: 18 },
  findingEvidence: { color: C.dim, fontSize: 12, fontStyle: 'italic', marginTop: 3 },
  metricsRow: { flexDirection: 'row', gap: 10 },
  metric: { flex: 1, backgroundColor: C.card, borderRadius: 12, padding: 12, alignItems: 'center', borderWidth: 1, borderColor: C.border },
  metricValue: { color: C.text, fontSize: 18, fontWeight: '800' },
  metricLabel: { color: C.dim, fontSize: 11, textAlign: 'center', marginTop: 4 },
  recRow: { flexDirection: 'row', gap: 8, alignItems: 'flex-start', marginBottom: 8 },
  recText: { color: C.text, fontSize: 13, flex: 1, lineHeight: 18 },
  logItem: { backgroundColor: C.card, borderRadius: 10, padding: 10, marginBottom: 8, borderWidth: 1, borderColor: C.border },
  logRole: { fontSize: 11, fontWeight: '700', marginBottom: 3 },
  logText: { color: C.text, fontSize: 14, lineHeight: 19 },
  logNote: { color: C.instr, fontSize: 12, marginTop: 5, fontStyle: 'italic' },
  unavailBox: { alignItems: 'center', backgroundColor: C.card, borderRadius: 14, padding: 24, marginTop: 20, borderWidth: 1, borderColor: C.border },
  unavailTitle: { color: C.text, fontSize: 17, fontWeight: '700', marginTop: 12 },
  unavailText: { color: C.dim, fontSize: 13, textAlign: 'center', marginTop: 8, lineHeight: 19 },
  retryBtn: { backgroundColor: C.atc, paddingHorizontal: 20, paddingVertical: 12, borderRadius: 10, marginTop: 16 },
  retryText: { color: '#fff', fontWeight: '700' },
  againBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: C.green, paddingVertical: 15, borderRadius: 12, marginTop: 24 },
  againText: { color: '#fff', fontSize: 15, fontWeight: '700' },
});
