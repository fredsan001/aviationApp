import React, { useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router, useFocusEffect } from 'expo-router';
import { apiService } from '../../../src/utils/api';

const C = { bg: '#0A0E14', card: '#121823', border: '#1E2A3A', atc: '#2196F3', text: '#E8EEF5', dim: '#8A99AD', green: '#4CAF50', amber: '#FF9800' };

export default function ATCCatalog() {
  const [scenarios, setScenarios] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    apiService.atcTrainerScenarios()
      .then((d) => setScenarios(d || []))
      .catch(() => setScenarios([]))
      .finally(() => setLoading(false));
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.iconBtn}>
          <Ionicons name="arrow-back" size={22} color={C.text} />
        </TouchableOpacity>
        <Text style={styles.title}>Entrenador ATC</Text>
        <TouchableOpacity onPress={() => router.push('/student/atc/history')} style={styles.iconBtn}>
          <Ionicons name="time-outline" size={22} color={C.atc} />
        </TouchableOpacity>
      </View>

      {loading ? (
        <ActivityIndicator color={C.atc} style={{ marginTop: 40 }} />
      ) : (
        <ScrollView contentContainerStyle={{ padding: 16 }}>
          <Text style={styles.lead}>Elige un escenario para entrenar comunicaciones ATC reales.</Text>
          {scenarios.map((s) => (
            <TouchableOpacity
              key={s.id}
              testID={`atc-scenario-${s.id}`}
              style={[styles.card, !s.playable && styles.cardLocked]}
              activeOpacity={s.playable ? 0.8 : 1}
              disabled={!s.playable}
              onPress={() => router.push({ pathname: '/student/atc/briefing', params: { scenarioId: s.id } })}
            >
              <View style={styles.cardTop}>
                <Ionicons name="airplane" size={22} color={s.playable ? C.atc : C.dim} />
                <Text style={styles.cardName}>{s.name}</Text>
                {!s.playable && (
                  <View style={styles.soonBadge}><Text style={styles.soonText}>Próximamente</Text></View>
                )}
              </View>
              <Text style={styles.cardObj}>{s.objective}</Text>
              <View style={styles.metaRow}>
                <Meta icon="business-outline" text={`${s.airport_name}`} />
                <Meta icon="speedometer-outline" text={s.difficulty} />
                <Meta icon="time-outline" text={`${s.est_minutes} min`} />
              </View>
              {s.playable && (
                <View style={styles.startRow}>
                  <Text style={styles.startText}>Abrir briefing</Text>
                  <Ionicons name="chevron-forward" size={18} color={C.atc} />
                </View>
              )}
            </TouchableOpacity>
          ))}
          <View style={styles.trainingNote}>
            <Ionicons name="information-circle-outline" size={16} color={C.amber} />
            <Text style={styles.trainingNoteText}>Entorno de entrenamiento ficticio. No usar para navegación real.</Text>
          </View>
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const Meta = ({ icon, text }: { icon: any; text: string }) => (
  <View style={styles.meta}>
    <Ionicons name={icon} size={13} color={C.dim} />
    <Text style={styles.metaText} numberOfLines={1}>{text}</Text>
  </View>
);

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: C.bg },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: C.border },
  iconBtn: { padding: 8 },
  title: { color: C.text, fontSize: 18, fontWeight: '700' },
  lead: { color: C.dim, fontSize: 14, marginBottom: 14 },
  card: { backgroundColor: C.card, borderRadius: 14, padding: 16, marginBottom: 14, borderWidth: 1, borderColor: C.border },
  cardLocked: { opacity: 0.55 },
  cardTop: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  cardName: { color: C.text, fontSize: 16, fontWeight: '700', flex: 1 },
  soonBadge: { backgroundColor: '#2A2A2A', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6 },
  soonText: { color: C.dim, fontSize: 11, fontWeight: '600' },
  cardObj: { color: C.dim, fontSize: 13, marginTop: 8, lineHeight: 18 },
  metaRow: { flexDirection: 'row', gap: 14, marginTop: 12, flexWrap: 'wrap' },
  meta: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  metaText: { color: C.dim, fontSize: 12 },
  startRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', gap: 4, marginTop: 12 },
  startText: { color: C.atc, fontSize: 13, fontWeight: '600' },
  trainingNote: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 6, padding: 12, backgroundColor: 'rgba(255,152,0,0.08)', borderRadius: 10 },
  trainingNoteText: { color: C.amber, fontSize: 12, flex: 1 },
});
