import React, { useState, useEffect, useRef } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useLocalSearchParams } from 'expo-router';
import {
  useAudioRecorder,
  RecordingPresets,
  AudioModule,
  setAudioModeAsync,
  createAudioPlayer,
  AudioPlayer,
} from 'expo-audio';
import { useAppStore } from '../../src/store/appStore';
import { apiService } from '../../src/utils/api';

const MAX_LISTEN_PLAYS = 3;

export default function SectionEvalScreen() {
  const { sectionId, type, name } = useLocalSearchParams<{ sectionId: string; type: string; name: string }>();
  const { accessCode } = useAppStore();
  const isWritten = type === 'written';

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<any>(null);

  // Written eval state
  const [questions, setQuestions] = useState<{ id: string; question: string }[]>([]);
  const [answers, setAnswers] = useState<Record<string, string>>({});

  // Audio eval state
  const [audioItem, setAudioItem] = useState<any>(null);
  const [playsUsed, setPlaysUsed] = useState(0);
  const [listeningAnswer, setListeningAnswer] = useState('');
  const [isRecording, setIsRecording] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [speakingTranscript, setSpeakingTranscript] = useState('');
  const playerRef = useRef<AudioPlayer | null>(null);
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);

  useEffect(() => {
    loadEval();
    return () => {
      if (playerRef.current) playerRef.current.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const loadEval = async () => {
    if (!sectionId || !accessCode) return;
    setLoading(true);
    try {
      if (isWritten) {
        const data = await apiService.getWrittenEval(sectionId);
        setQuestions(data.questions);
      } else {
        const data = await apiService.getAudioEval(sectionId, accessCode);
        setAudioItem(data);
      }
    } catch (error: any) {
      const detail = error.response?.data?.detail || 'No se pudo cargar la evaluación';
      Alert.alert('Evaluación no disponible', detail, [
        { text: 'Volver', onPress: () => router.back() },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const playListeningAudio = async () => {
    if (!audioItem?.audio_base64 || playsUsed >= MAX_LISTEN_PLAYS) return;
    try {
      await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
      if (playerRef.current) {
        playerRef.current.remove();
        playerRef.current = null;
      }
      const player = createAudioPlayer({ uri: `data:audio/mp3;base64,${audioItem.audio_base64}` });
      playerRef.current = player;
      player.play();
      setPlaysUsed(p => p + 1);
    } catch (e) {
      console.error('Play error:', e);
    }
  };

  const toggleRecording = async () => {
    if (isRecording) {
      setIsRecording(false);
      try {
        await recorder.stop();
        const uri = recorder.uri || '';
        if (uri) {
          setIsTranscribing(true);
          const data = await apiService.transcribeAudio(uri);
          setSpeakingTranscript(data.transcription || data.text || '');
        }
      } catch (e) {
        console.error('Recording error:', e);
        Alert.alert('Error', 'No se pudo procesar la grabación');
      } finally {
        setIsTranscribing(false);
      }
      return;
    }
    try {
      const { status } = await AudioModule.requestRecordingPermissionsAsync();
      if (status !== 'granted') {
        Alert.alert('Permiso requerido', 'Necesitamos acceso al micrófono para grabar tu voz');
        return;
      }
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
      setIsRecording(true);
    } catch (e) {
      console.error('Start recording error:', e);
      Alert.alert('Error', 'No se pudo iniciar la grabación');
    }
  };

  const submitWritten = async () => {
    if (!sectionId || !accessCode) return;
    const payload = questions.map(q => ({ question_id: q.id, answer: answers[q.id] || '' }));
    if (payload.some(a => !a.answer.trim())) {
      Alert.alert('Faltan respuestas', 'Responde todas las preguntas antes de enviar.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await apiService.submitWrittenEval(sectionId, accessCode, payload);
      setResult(res);
    } catch (e) {
      Alert.alert('Error', 'No se pudo enviar la evaluación. Intenta de nuevo.');
    } finally {
      setSubmitting(false);
    }
  };

  const submitAudio = async () => {
    if (!sectionId || !accessCode || !audioItem) return;
    if (!listeningAnswer.trim()) {
      Alert.alert('Falta respuesta', 'Escribe lo que entendiste del audio.');
      return;
    }
    if (!speakingTranscript.trim()) {
      Alert.alert('Falta grabación', 'Graba tu voz leyendo la frase indicada.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await apiService.submitAudioEval(
        sectionId, accessCode, audioItem.item_id, listeningAnswer.trim(), speakingTranscript.trim()
      );
      setResult(res);
    } catch (e) {
      Alert.alert('Error', 'No se pudo enviar la evaluación. Intenta de nuevo.');
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color="#9C27B0" />
        <Text style={styles.loadingText}>
          {isWritten ? 'Cargando preguntas...' : 'Generando evaluación de audio...'}
        </Text>
      </View>
    );
  }

  // Result view
  if (result) {
    return (
      <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
        <View style={styles.resultContainer}>
          <View style={[styles.scoreCircle, { borderColor: result.passed ? '#4CAF50' : '#F44336' }]}>
            <Text style={styles.scoreValue}>{result.score}</Text>
            <Text style={styles.scoreLabel}>/ 100</Text>
          </View>
          <Text style={[styles.resultTitle, { color: result.passed ? '#4CAF50' : '#F44336' }]}>
            {result.passed ? '¡Aprobado!' : 'No aprobado'}
          </Text>
          <Text style={styles.resultSubtitle}>Puntaje mínimo: {result.pass_score}%</Text>
          {!isWritten && (
            <View style={styles.subScores}>
              <Text style={styles.subScoreText}>Comprensión: {result.listening_score}</Text>
              <Text style={styles.subScoreText}>Pronunciación: {result.speaking_score}</Text>
            </View>
          )}
          {result.listening_expected ? (
            <View style={styles.expectedBox}>
              <Text style={styles.expectedLabel}>La frase transmitida era:</Text>
              <Text style={styles.expectedText}>{result.listening_expected}</Text>
            </View>
          ) : null}
          {result.feedback ? (
            <Text style={styles.feedbackText}>{result.feedback}</Text>
          ) : null}
          <TouchableOpacity style={styles.doneBtn} onPress={() => router.back()}>
            <Text style={styles.doneBtnText}>{result.passed ? 'Continuar' : 'Volver'}</Text>
          </TouchableOpacity>
          {!result.passed && (
            <TouchableOpacity
              style={styles.retryBtn}
              onPress={() => {
                setResult(null);
                setAnswers({});
                setListeningAnswer('');
                setSpeakingTranscript('');
                setPlaysUsed(0);
                if (!isWritten) loadEval();
              }}
            >
              <Ionicons name="refresh" size={16} color="#9C27B0" />
              <Text style={styles.retryBtnText}>Intentar de nuevo</Text>
            </TouchableOpacity>
          )}
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
      <View style={styles.header}>
        <TouchableOpacity style={styles.backBtn} onPress={() => router.back()}>
          <Ionicons name="arrow-back" size={24} color="#fff" />
        </TouchableOpacity>
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>
            {isWritten ? 'Evaluación Escrita' : 'Evaluación de Audio'}
          </Text>
          <Text style={styles.headerSubtitle} numberOfLines={1}>{name}</Text>
        </View>
      </View>

      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView style={styles.content} contentContainerStyle={{ paddingBottom: 40 }}>
          {isWritten ? (
            <>
              {questions.map((q, idx) => (
                <View key={q.id} style={styles.questionCard}>
                  <Text style={styles.questionNumber}>Pregunta {idx + 1} de {questions.length}</Text>
                  <Text style={styles.questionText}>{q.question}</Text>
                  <TextInput
                    style={styles.answerInput}
                    value={answers[q.id] || ''}
                    onChangeText={(t) => setAnswers(prev => ({ ...prev, [q.id]: t }))}
                    placeholder="Escribe tu respuesta..."
                    placeholderTextColor="#555"
                    multiline
                  />
                </View>
              ))}
              <TouchableOpacity
                style={[styles.submitBtn, submitting && { opacity: 0.6 }]}
                onPress={submitWritten}
                disabled={submitting}
              >
                {submitting ? (
                  <ActivityIndicator size="small" color="#fff" />
                ) : (
                  <>
                    <Ionicons name="checkmark-done" size={18} color="#fff" />
                    <Text style={styles.submitBtnText}>Enviar Evaluación</Text>
                  </>
                )}
              </TouchableOpacity>
            </>
          ) : (
            <>
              {/* Part 1: Listening */}
              <View style={styles.questionCard}>
                <Text style={styles.partLabel}>PARTE 1 · COMPRENSIÓN</Text>
                <Text style={styles.questionText}>
                  Escucha la transmisión ATC y escribe exactamente lo que entendiste.
                </Text>
                <TouchableOpacity
                  style={[styles.playBtn, playsUsed >= MAX_LISTEN_PLAYS && { opacity: 0.4 }]}
                  onPress={playListeningAudio}
                  disabled={playsUsed >= MAX_LISTEN_PLAYS}
                >
                  <Ionicons name="play" size={20} color="#fff" />
                  <Text style={styles.playBtnText}>
                    Reproducir ({MAX_LISTEN_PLAYS - playsUsed} restantes)
                  </Text>
                </TouchableOpacity>
                <TextInput
                  style={styles.answerInput}
                  value={listeningAnswer}
                  onChangeText={setListeningAnswer}
                  placeholder="Escribe lo que escuchaste..."
                  placeholderTextColor="#555"
                  multiline
                />
              </View>

              {/* Part 2: Speaking */}
              <View style={styles.questionCard}>
                <Text style={styles.partLabel}>PARTE 2 · PRONUNCIACIÓN</Text>
                <Text style={styles.questionText}>Graba tu voz leyendo esta transmisión:</Text>
                <View style={styles.phraseBox}>
                  <Text style={styles.phraseText}>{audioItem?.speaking_phrase}</Text>
                </View>
                <TouchableOpacity
                  style={[styles.recordBtn, isRecording && styles.recordBtnActive]}
                  onPress={toggleRecording}
                  disabled={isTranscribing}
                >
                  {isTranscribing ? (
                    <ActivityIndicator size="small" color="#fff" />
                  ) : (
                    <Ionicons name={isRecording ? 'stop' : 'mic'} size={20} color="#fff" />
                  )}
                  <Text style={styles.playBtnText}>
                    {isTranscribing ? 'Procesando...' : isRecording ? 'Detener grabación' : 'Grabar mi voz'}
                  </Text>
                </TouchableOpacity>
                {speakingTranscript ? (
                  <View style={styles.transcriptBox}>
                    <Text style={styles.transcriptLabel}>Se escuchó:</Text>
                    <Text style={styles.transcriptText}>{speakingTranscript}</Text>
                  </View>
                ) : null}
              </View>

              <TouchableOpacity
                style={[styles.submitBtn, submitting && { opacity: 0.6 }]}
                onPress={submitAudio}
                disabled={submitting}
              >
                {submitting ? (
                  <ActivityIndicator size="small" color="#fff" />
                ) : (
                  <>
                    <Ionicons name="checkmark-done" size={18} color="#fff" />
                    <Text style={styles.submitBtnText}>Enviar Evaluación</Text>
                  </>
                )}
              </TouchableOpacity>
            </>
          )}
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#121212',
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: '#121212',
    gap: 14,
  },
  loadingText: {
    color: '#888',
    fontSize: 14,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#2A2A2A',
    gap: 12,
  },
  backBtn: {
    padding: 4,
  },
  headerTitle: {
    color: '#fff',
    fontSize: 17,
    fontWeight: '600',
  },
  headerSubtitle: {
    color: '#888',
    fontSize: 12,
  },
  content: {
    flex: 1,
    padding: 16,
  },
  questionCard: {
    backgroundColor: '#1E1E1E',
    borderRadius: 12,
    padding: 16,
    marginBottom: 14,
  },
  partLabel: {
    color: '#9C27B0',
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1,
    marginBottom: 8,
  },
  questionNumber: {
    color: '#9C27B0',
    fontSize: 12,
    fontWeight: '600',
    marginBottom: 6,
  },
  questionText: {
    color: '#fff',
    fontSize: 15,
    lineHeight: 22,
    marginBottom: 12,
  },
  answerInput: {
    backgroundColor: '#2A2A2A',
    borderRadius: 10,
    padding: 12,
    color: '#fff',
    fontSize: 14,
    minHeight: 70,
    textAlignVertical: 'top',
  },
  playBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    backgroundColor: '#2196F3',
    paddingVertical: 12,
    borderRadius: 10,
    marginBottom: 12,
    minHeight: 44,
  },
  playBtnText: {
    color: '#fff',
    fontSize: 14,
    fontWeight: '600',
  },
  recordBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    backgroundColor: '#F44336',
    paddingVertical: 12,
    borderRadius: 10,
    minHeight: 44,
  },
  recordBtnActive: {
    backgroundColor: '#B71C1C',
  },
  phraseBox: {
    backgroundColor: '#0D2137',
    borderRadius: 10,
    padding: 14,
    marginBottom: 12,
    borderLeftWidth: 3,
    borderLeftColor: '#2196F3',
  },
  phraseText: {
    color: '#BBDEFB',
    fontSize: 15,
    fontStyle: 'italic',
    lineHeight: 22,
  },
  transcriptBox: {
    backgroundColor: '#2A2A2A',
    borderRadius: 10,
    padding: 12,
    marginTop: 12,
  },
  transcriptLabel: {
    color: '#888',
    fontSize: 11,
    marginBottom: 4,
  },
  transcriptText: {
    color: '#CCC',
    fontSize: 14,
  },
  submitBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    backgroundColor: '#9C27B0',
    paddingVertical: 14,
    borderRadius: 12,
    marginTop: 4,
    minHeight: 48,
  },
  submitBtnText: {
    color: '#fff',
    fontSize: 15,
    fontWeight: '700',
  },
  resultContainer: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 24,
  },
  scoreCircle: {
    width: 120,
    height: 120,
    borderRadius: 60,
    borderWidth: 5,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 16,
  },
  scoreValue: {
    color: '#fff',
    fontSize: 36,
    fontWeight: '700',
  },
  scoreLabel: {
    color: '#888',
    fontSize: 13,
  },
  resultTitle: {
    fontSize: 24,
    fontWeight: '700',
    marginBottom: 4,
  },
  resultSubtitle: {
    color: '#888',
    fontSize: 13,
    marginBottom: 16,
  },
  subScores: {
    flexDirection: 'row',
    gap: 20,
    marginBottom: 16,
  },
  subScoreText: {
    color: '#CCC',
    fontSize: 14,
  },
  expectedBox: {
    backgroundColor: '#1E1E1E',
    borderRadius: 10,
    padding: 14,
    marginBottom: 14,
    width: '100%',
  },
  expectedLabel: {
    color: '#888',
    fontSize: 11,
    marginBottom: 4,
  },
  expectedText: {
    color: '#BBDEFB',
    fontSize: 14,
    fontStyle: 'italic',
  },
  feedbackText: {
    color: '#CCC',
    fontSize: 14,
    textAlign: 'center',
    lineHeight: 20,
    marginBottom: 24,
  },
  doneBtn: {
    backgroundColor: '#9C27B0',
    paddingHorizontal: 40,
    paddingVertical: 14,
    borderRadius: 12,
    minHeight: 48,
    justifyContent: 'center',
  },
  doneBtnText: {
    color: '#fff',
    fontSize: 15,
    fontWeight: '700',
  },
  retryBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 16,
    padding: 10,
  },
  retryBtnText: {
    color: '#9C27B0',
    fontSize: 14,
    fontWeight: '600',
  },
});
