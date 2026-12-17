// Full-screen FAA chart viewer with pinch-zoom, pan and double-tap (briefing "Cartas").
import React, { useEffect, useState } from 'react';
import { Modal, View, Text, StyleSheet, TouchableOpacity, Image, ActivityIndicator, useWindowDimensions } from 'react-native';
import { GestureHandlerRootView, GestureDetector, usePinchGesture, usePanGesture, useTapGesture, useSimultaneousGestures } from 'react-native-gesture-handler';
import Animated, { useSharedValue, useAnimatedStyle, withTiming } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';

interface Props { visible: boolean; uri: string | null; title: string; onClose: () => void }

export default function ChartViewer({ visible, uri, title, onClose }: Props) {
  const { width, height } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const [ratio, setRatio] = useState(1.5);
  const [loading, setLoading] = useState(true);
  const scale = useSharedValue(1), saved = useSharedValue(1);
  const tx = useSharedValue(0), ty = useSharedValue(0), stx = useSharedValue(0), sty = useSharedValue(0);

  useEffect(() => {
    if (!uri) return;
    setLoading(true);
    scale.value = 1; saved.value = 1; tx.value = 0; ty.value = 0; stx.value = 0; sty.value = 0;
    Image.getSize(uri, (w, h) => setRatio(h / w), () => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [uri]);

  const availH = height - insets.top - insets.bottom - 56;
  const imgW = Math.min(width, availH / ratio);
  const imgH = imgW * ratio;

  const pinch = usePinchGesture({
    onUpdate: (e) => { scale.value = Math.max(1, Math.min(8, saved.value * e.scale)); },
    onDeactivate: () => { saved.value = scale.value; },
  });
  const pan = usePanGesture({
    averageTouches: true,
    onUpdate: (e) => { tx.value = stx.value + e.translationX; ty.value = sty.value + e.translationY; },
    onDeactivate: () => { stx.value = tx.value; sty.value = ty.value; },
  });
  const dbl = useTapGesture({
    numberOfTaps: 2,
    onDeactivate: (e) => {
      if (e.canceled) return;
      const to = scale.value > 1.5 ? 1 : 3;
      scale.value = withTiming(to); saved.value = to;
      if (to === 1) { tx.value = withTiming(0); ty.value = withTiming(0); stx.value = 0; sty.value = 0; }
    },
  });
  const gesture = useSimultaneousGestures(pinch, pan, dbl);
  const aStyle = useAnimatedStyle(() => ({ transform: [{ translateX: tx.value }, { translateY: ty.value }, { scale: scale.value }] }));

  return (
    <Modal visible={visible} animationType="fade" onRequestClose={onClose} statusBarTranslucent supportedOrientations={['portrait', 'landscape']}>
      <GestureHandlerRootView style={[styles.root, { paddingTop: insets.top, paddingBottom: insets.bottom }]}>
        <View style={styles.header}>
          <Text style={styles.title} numberOfLines={1}>{title}</Text>
          <TouchableOpacity testID="chart-viewer-close" style={styles.closeBtn} onPress={onClose} accessibilityLabel="Cerrar carta">
            <Ionicons name="close" size={24} color="#fff" />
          </TouchableOpacity>
        </View>
        <GestureDetector gesture={gesture}>
          <View style={styles.stage} collapsable={false}>
            {uri && (
              <Animated.View style={[{ width: imgW, height: imgH }, aStyle]}>
                <Image testID="chart-viewer-image" source={{ uri }} style={{ width: imgW, height: imgH }} resizeMode="contain"
                  onLoadEnd={() => setLoading(false)} />
              </Animated.View>
            )}
            {loading && <ActivityIndicator style={StyleSheet.absoluteFill} color="#2196F3" />}
          </View>
        </GestureDetector>
        <Text style={styles.hint}>Pellizca para hacer zoom · doble toque para acercar · solo entrenamiento</Text>
      </GestureHandlerRootView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: '#05080C' },
  header: { height: 56, flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, gap: 12 },
  title: { flex: 1, color: '#fff', fontSize: 16, fontWeight: '700' },
  closeBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: 'rgba(255,255,255,0.12)', alignItems: 'center', justifyContent: 'center' },
  stage: { flex: 1, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  hint: { color: '#8A99AD', fontSize: 11, textAlign: 'center', paddingVertical: 8 },
});
