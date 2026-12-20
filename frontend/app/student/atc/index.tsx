import React, { useState, useCallback, useEffect, useRef } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, Alert, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { apiService } from '../../../src/utils/api';
import { getPack, downloadPack, deletePack, packSupported, fmtMB } from '../../../src/utils/atcPack';

const C = { bg: '#0A0E14', card: '#121823', border: '#1E2A3A', atc: '#2196F3', text: '#E8EEF5', dim: '#8A99AD', green: '#4CAF50', amber: '#FF9800' };

export default function ATCCatalog() {
  const [airports, setAirports] = useState<any[]>([]);
  const [saved, setSaved] = useState<Record<string, number>>({});
  const [selected, setSelected] = useState<string | null>(null);
  const [scenarios, setScenarios] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [dl, setDl] = useState<{ icao: string; p: number } | null>(null);

  const refreshSaved = useCallback(async (list: any[]) => {
    const out: Record<string, number> = {};
    for (const a of list) {
      const m = await getPack(a.icao);
      if (m) out[a.icao] = m.saved_bytes || m.total_bytes;
    }
    setSaved(out);
  }, []);

  const load = useCallback(() => {
    Promise.all([apiService.atcTrainerAirports(), apiService.atcTrainerScenarios()])
      .then(async ([a, s]) => { setAirports(a || []); setScenarios(s || []); await refreshSaved(a || []); })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [refreshSaved]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const choose = async (icao: string) => {
    if (dl) return;
    if (packSupported && !saved[icao]) {
      setDl({ icao, p: 0 });
      try {
        const m = await downloadPack(icao, (p) => setDl({ icao, p }));
        setSaved((v) => ({ ...v, [icao]: m.total_bytes }));
      } catch {
        Alert.alert('Descarga', 'No se pudieron descargar las cartas. Revisa tu conexión e intenta de nuevo.');
        setDl(null);
        return;
      }
      setDl(null);
    }
    setSelected(icao);
  };

  const remove = (icao: string) => {
    const doIt = async () => {
      await deletePack(icao);
      setSaved((v) => { const n = { ...v }; delete n[icao]; return n; });
      if (selected === icao) setSelected(null);
    };
    if (Platform.OS === 'web') { doIt(); return; }
    Alert.alert('Borrar datos', `¿Borrar las cartas y datos de ${icao} del teléfono?`, [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Borrar', style: 'destructive', onPress: doIt },
    ]);
  };

  // Opened for one airport (e.g. from ATC Live): go straight to its scenarios once the list is loaded
  const { icao: wantIcao } = useLocalSearchParams<{ icao?: string }>();
  const autoOpened = useRef(false);
  useEffect(() => {
    if (!wantIcao || autoOpened.current || loading || !airports.some((a) => a.icao === wantIcao)) return;
    autoOpened.current = true;
    choose(String(wantIcao));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wantIcao, loading, airports]);

  const ap = airports.find((a) => a.icao === selected);
  const list = scenarios.filter((s) => s.airport_icao === selected);

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => (selected ? setSelected(null) : router.back())} style={styles.iconBtn} testID="atc-catalog-back">
          <Ionicons name="arrow-back" size={22} color={C.text} />
        </TouchableOpacity>
        <Text style={styles.title}>{selected ? `${selected} · Escenarios` : 'Entrenador ATC'}</Text>
        <TouchableOpacity onPress={() => router.push('/student/atc/history')} style={styles.iconBtn}>
          <Ionicons name="time-outline" size={22} color={C.atc} />
        </TouchableOpacity>
      </View>

      {loading ? (
        <ActivityIndicator color={C.atc} style={{ marginTop: 40 }} />
      ) : !selected ? (
        <ScrollView contentContainerStyle={{ padding: 16 }}>
          <Text style={styles.lead}>Elige el aeropuerto donde quieres entrenar.</Text>
          {airports.map((a) => {
            const isSaved = !!saved[a.icao];
            const busy = dl?.icao === a.icao;
            return (
              <TouchableOpacity key={a.icao} testID={`atc-airport-${a.icao}`} style={styles.card} activeOpacity={0.8} onPress={() => choose(a.icao)} disabled={!!dl}>
                <View style={styles.cardTop}>
                  <Text style={styles.icao}>{a.icao}</Text>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.cardName} numberOfLines={1}>{a.name}</Text>
                    <Text style={styles.cardCity}>{a.city}</Text>
                  </View>
                  <View style={[styles.typeBadge, { backgroundColor: a.towered ? 'rgba(33,150,243,0.15)' : 'rgba(255,152,0,0.15)' }]}>
                    <Text style={[styles.typeText, { color: a.towered ? C.atc : C.amber }]}>{a.towered ? `Clase ${a.class} · torre` : 'No controlado'}</Text>
                  </View>
                </View>
                <View style={styles.metaRow}>
                  <Meta icon="airplane-outline" text={`${a.scenario_count} escenario${a.scenario_count === 1 ? '' : 's'}`} />
                  <Meta icon="radio-outline" text={a.towered ? `Twr ${a.frequencies.Tower}` : `CTAF ${a.frequencies.CTAF}`} />
                </View>
                {busy ? (
                  <View style={{ marginTop: 12 }}>
                    <Text style={styles.dlText}>Descargando cartas y datos… {Math.round(dl!.p * 100)}%</Text>
                    <View style={styles.bar}><View testID="atc-dl-progress" style={[styles.barFill, { width: `${Math.round(dl!.p * 100)}%` }]} /></View>
                  </View>
                ) : (
                  <View style={styles.dlRow}>
                    {packSupported ? (
                      isSaved ? (
                        <>
                          <Ionicons name="checkmark-circle" size={16} color={C.green} />
                          <Text style={[styles.dlText, { color: C.green, flex: 1 }]}>Guardado en el teléfono · {fmtMB(saved[a.icao])}</Text>
                          <TouchableOpacity testID={`atc-delete-${a.icao}`} style={styles.delBtn} onPress={() => remove(a.icao)} accessibilityLabel="Borrar datos">
                            <Ionicons name="trash-outline" size={18} color="#F44336" />
                          </TouchableOpacity>
                        </>
                      ) : (
                        <>
                          <Ionicons name="cloud-download-outline" size={16} color={C.dim} />
                          <Text style={[styles.dlText, { flex: 1 }]}>Se descarga una vez · {fmtMB(a.pack_bytes)}</Text>
                        </>
                      )
                    ) : (
                      <>
                        <Ionicons name="globe-outline" size={16} color={C.dim} />
                        <Text style={[styles.dlText, { flex: 1 }]}>Vista web: cartas en línea ({fmtMB(a.pack_bytes)})</Text>
                      </>
                    )}
                    <Ionicons name="chevron-forward" size={18} color={C.atc} />
                  </View>
                )}
              </TouchableOpacity>
            );
          })}
          <View style={styles.trainingNote}>
            <Ionicons name="information-circle-outline" size={16} color={C.amber} />
            <Text style={styles.trainingNoteText}>Cartas FAA públicas, solo para entrenamiento. No usar para navegación real.</Text>
          </View>
        </ScrollView>
      ) : (
        <ScrollView contentContainerStyle={{ padding: 16 }}>
          <Text style={styles.lead}>{ap?.name} — elige un escenario.</Text>
          {list.map((s) => (
            <TouchableOpacity
              key={s.id}
              testID={`atc-scenario-${s.id}`}
              style={[styles.card, !s.playable && styles.cardLocked]}
              activeOpacity={s.playable ? 0.8 : 1}
              disabled={!s.playable}
              onPress={() => router.push({ pathname: '/student/atc/briefing', params: { scenarioId: s.id, icao: s.airport_icao } })}
            >
              <View style={styles.cardTop}>
                <Ionicons name="airplane" size={22} color={s.playable ? C.atc : C.dim} />
                <Text style={styles.cardName}>{s.name}</Text>
                {!s.playable && <View style={styles.soonBadge}><Text style={styles.soonText}>Próximamente</Text></View>}
              </View>
              <Text style={styles.cardObj}>{s.objective}</Text>
              <View style={styles.metaRow}>
                <Meta icon="business-outline" text={s.airport_name} />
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
  icao: { color: '#00BCD4', fontSize: 20, fontWeight: '800', letterSpacing: 1 },
  cardName: { color: C.text, fontSize: 16, fontWeight: '700', flex: 1 },
  cardCity: { color: C.dim, fontSize: 12, marginTop: 2 },
  typeBadge: { paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6 },
  typeText: { fontSize: 11, fontWeight: '700' },
  soonBadge: { backgroundColor: '#2A2A2A', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6 },
  soonText: { color: C.dim, fontSize: 11, fontWeight: '600' },
  cardObj: { color: C.dim, fontSize: 13, marginTop: 8, lineHeight: 18 },
  metaRow: { flexDirection: 'row', gap: 14, marginTop: 12, flexWrap: 'wrap' },
  meta: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  metaText: { color: C.dim, fontSize: 12 },
  dlRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 12, minHeight: 44 },
  dlText: { color: C.dim, fontSize: 12, fontWeight: '600' },
  delBtn: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center', borderRadius: 22, backgroundColor: 'rgba(244,67,54,0.1)' },
  bar: { height: 6, backgroundColor: '#1A2230', borderRadius: 3, marginTop: 6, overflow: 'hidden' },
  barFill: { height: 6, backgroundColor: C.atc },
  startRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', gap: 4, marginTop: 12 },
  startText: { color: C.atc, fontSize: 13, fontWeight: '600' },
  trainingNote: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 6, padding: 12, backgroundColor: 'rgba(255,152,0,0.08)', borderRadius: 10 },
  trainingNoteText: { color: C.amber, fontSize: 12, flex: 1 },
});
