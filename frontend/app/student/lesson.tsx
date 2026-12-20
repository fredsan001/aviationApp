import React, { useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useLocalSearchParams } from 'expo-router';
import { VideoView, useVideoPlayer } from 'expo-video';
import { useAppStore } from '../../src/store/appStore';
import { apiService } from '../../src/utils/api';
import { P } from '../../src/utils/pathLevels';

/**
 * Full-screen player for a level's lesson video ("Clase" step).
 * Lesson videos are vertical, so they get the whole screen instead of the
 * 16:9 box with subtitles used for the radio videos.
 */
export default function LessonScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { accessCode } = useAppStore();
  const [title, setTitle] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const doneRef = useRef(false);
  const isWeb = Platform.OS === 'web';
  const url = id ? apiService.getVideoStreamUrl(id) : null;

  const player = useVideoPlayer(isWeb ? null : url, (p) => {
    p.timeUpdateEventInterval = 1;
    p.play();
  });

  useEffect(() => {
    if (!id) return;
    apiService.getVideo(id).then((v: any) => setTitle(v?.title || '')).catch(() => {});
  }, [id]);

  const markDone = async () => {
    if (doneRef.current || !accessCode || !id) return;
    doneRef.current = true;
    setDone(true);
    try {
      await apiService.updateProgress(accessCode, id, { watched_count: 1, completed: true });
    } catch (e) {
      doneRef.current = false;
      setDone(false);
    }
  };

  // Counts as watched at the end, or once 90% has played
  const onTime = (t: number, d: number) => {
    if (d > 0 && t / d >= 0.9) markDone();
  };

  useEffect(() => {
    if (isWeb) return;
    const subs = [
      player.addListener('statusChange', (e) => {
        if (e.status === 'readyToPlay') { setLoading(false); setError(null); }
        if (e.status === 'error') { setLoading(false); setError('No se pudo cargar la clase'); }
      }),
      player.addListener('timeUpdate', (e) => onTime(e.currentTime, player.duration)),
      player.addListener('playToEnd', () => markDone()),
    ];
    return () => subs.forEach((s) => s.remove());
  }, [player, accessCode, id]);

  return (
    <View style={styles.container}>
      {isWeb ? (
        url ? (
          <video
            src={url}
            controls
            autoPlay
            playsInline
            style={{ width: '100%', height: '100%', backgroundColor: '#000', objectFit: 'contain' }}
            onLoadedData={() => setLoading(false)}
            onError={() => { setLoading(false); setError('No se pudo cargar la clase'); }}
            onTimeUpdate={(e: any) => onTime(e.currentTarget.currentTime, e.currentTarget.duration)}
            onEnded={markDone}
          />
        ) : null
      ) : (
        <VideoView player={player} style={styles.video} contentFit="contain" nativeControls />
      )}

      {loading && !error && (
        <View style={styles.overlay} pointerEvents="none">
          <ActivityIndicator size="large" color={P.amber} />
        </View>
      )}
      {!!error && (
        <View style={styles.overlay}>
          <Ionicons name="alert-circle" size={40} color="#F44336" />
          <Text style={styles.errorText}>{error}</Text>
        </View>
      )}

      <SafeAreaView edges={['top']} style={styles.top} pointerEvents="box-none">
        <View style={styles.topRow}>
          <TouchableOpacity onPress={() => router.back()} style={styles.back} accessibilityLabel="Volver">
            <Ionicons name="arrow-back" size={22} color="#fff" />
          </TouchableOpacity>
          <View style={{ flex: 1 }}>
            <Text style={styles.kicker}>CLASE</Text>
            {!!title && <Text style={styles.title} numberOfLines={1}>{title}</Text>}
          </View>
          {done && (
            <View style={styles.doneChip}>
              <Ionicons name="checkmark" size={14} color={P.greenInk} />
              <Text style={styles.doneText}>Vista</Text>
            </View>
          )}
        </View>
      </SafeAreaView>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#000' },
  video: { flex: 1, backgroundColor: '#000' },
  overlay: {
    position: 'absolute', top: 0, left: 0, right: 0, bottom: 0,
    alignItems: 'center', justifyContent: 'center', gap: 10,
  },
  errorText: { color: '#fff', fontSize: 14 },
  top: { position: 'absolute', top: 0, left: 0, right: 0 },
  topRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 8, paddingVertical: 6 },
  back: {
    width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center',
    backgroundColor: 'rgba(0,0,0,0.45)',
  },
  kicker: { color: P.amberSoft, fontSize: 11, fontWeight: '700', letterSpacing: 1 },
  title: { color: '#fff', fontSize: 15, fontWeight: '600', textShadowColor: 'rgba(0,0,0,0.6)', textShadowRadius: 4 },
  doneChip: {
    flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: P.greenDark,
    paddingHorizontal: 10, paddingVertical: 5, borderRadius: 14,
  },
  doneText: { color: P.greenInk, fontSize: 12, fontWeight: '700' },
});
