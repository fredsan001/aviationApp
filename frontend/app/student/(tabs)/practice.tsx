import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  TextInput,
  Alert,
  Platform,
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { useAudioRecorder, RecordingPresets, AudioModule, setAudioModeAsync, createAudioPlayer, AudioPlayer } from 'expo-audio';
import { useFocusEffect, router } from 'expo-router';
import { useAppStore } from '../../../src/store/appStore';
import { apiService } from '../../../src/utils/api';
import { useTutorialStep } from '../../../src/tutorial/store';
import { tutorialRef, useTutorialScroll } from '../../../src/tutorial/targets';

// ============== Types ==============

interface ListeningSegment {
  video_id: string;
  video_title: string;
  subtitle_id: string;
  start_time: number;
  end_time: number;
  text: string;
  stream_url: string;
}

type PracticeMode = 'menu' | 'listening';

// ============== Main Component ==============

export default function PracticeScreen() {
  const tutorialStep = useTutorialStep();
  const menuScroll = useTutorialScroll('/student/practice');
  const [mode, setMode] = useState<PracticeMode>('menu');
  const [loading, setLoading] = useState(false);
  
  // Listening Test State
  const [isEvaluating, setIsEvaluating] = useState(false);
  const [listeningSegment, setListeningSegment] = useState<ListeningSegment | null>(null);
  const [replayCount, setReplayCount] = useState(0);
  const [userResponse, setUserResponse] = useState('');
  const [isPlaying, setIsPlaying] = useState(false);
  const [listeningResult, setListeningResult] = useState<any>(null);
  const [showListeningResult, setShowListeningResult] = useState(false);
  const [responseMode, setResponseMode] = useState<'text' | 'voice'>('text');
  const [isListeningRecording, setIsListeningRecording] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [selectedLevel, setSelectedLevel] = useState<number>(1);
  const listeningRecorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  
  const { accessCode } = useAppStore();
  const soundRef = useRef<AudioPlayer | null>(null);

  // Tutorial: its steps are explained on the menu
  useEffect(() => {
    if (tutorialStep === 'evaluate' || tutorialStep === 'trainer' || tutorialStep === 'classes') setMode('menu');
  }, [tutorialStep]);

  useEffect(() => {
    setupAudio();
    return () => {
      if (soundRef.current) {
        soundRef.current.remove();
        soundRef.current = null;
      }
    };
  }, []);

  // Stop audio / recording when leaving the tab
  useFocusEffect(
    useCallback(() => {
      // Component focused - do nothing special
      return () => {
        // Component unfocused - stop everything
        stopEverything();
      };
    }, [])
  );

  const stopEverything = async () => {
    try {
      // Stop any playing audio
      if (soundRef.current) {
        soundRef.current.pause();
        soundRef.current.remove();
        soundRef.current = null;
      }
      
      if (listeningRecorder.isRecording) {
        await listeningRecorder.stop();
      }
      
      setIsPlaying(false);
      setMode('menu');
    } catch (e) {
      console.error('Error stopping audio:', e);
    }
  };

  const setupAudio = async () => {
    try {
      await setAudioModeAsync({
        playsInSilentMode: true,
        shouldPlayInBackground: false,
        shouldRouteThroughEarpiece: false,
        allowsRecording: true,
      });
    } catch (e) {
      console.error('Audio setup error:', e);
    }
  };

  const requestMicPermission = async () => {
    try {
      const { status } = await AudioModule.requestRecordingPermissionsAsync();
      if (status !== 'granted') {
        Alert.alert('Permiso requerido', 'Necesitamos acceso al micrófono para grabar tu voz');
        return false;
      }
      return true;
    } catch (e) {
      console.error('Permission error:', e);
      return false;
    }
  };

  const loadRandomSegment = async () => {
    if (!accessCode) {
      Alert.alert('Error', 'Código de acceso no encontrado');
      return;
    }

    setLoading(true);
    try {
      const segment = await apiService.getRandomListeningSegment(accessCode, selectedLevel);
      setListeningSegment(segment);
      setReplayCount(0);
      setUserResponse('');
      setListeningResult(null);
      setShowListeningResult(false);
    } catch (error: any) {
      console.error('Error loading segment:', error);
      Alert.alert('Error', error.response?.data?.detail || 'No se pudo cargar el segmento de audio');
    } finally {
      setLoading(false);
    }
  };

  const playListeningSegment = async () => {
    if (!listeningSegment) return;

    setIsPlaying(true);
    setReplayCount(prev => prev + 1);

    try {
      // Cleanup previous sound
      if (soundRef.current) {
        try {
          soundRef.current.remove();
        } catch (e) {
          // Ignore cleanup errors
        }
        soundRef.current = null;
      }

      const API_URL = process.env.EXPO_PUBLIC_BACKEND_URL || '';
      const audioUrl = `${API_URL}${listeningSegment.stream_url}`;
      
      // Switch audio session out of recording mode so playback uses the speaker at full volume
      await setAudioModeAsync({
        allowsRecording: false,
        playsInSilentMode: true,
      });
      
      const player = createAudioPlayer({ uri: audioUrl }, { updateInterval: 250 });
      soundRef.current = player;

      // Calculate duration and track finish state (expo-audio uses seconds)
      const duration = (listeningSegment.end_time - listeningSegment.start_time) * 1000;
      const startPos = listeningSegment.start_time;
      let hasFinished = false;
      let started = false;
      
      // Wait for the player to load, then seek to segment start and play.
      // Also stop playback once the segment end is reached.
      player.addListener('playbackStatusUpdate', (status) => {
        if (!started && status.isLoaded) {
          started = true;
          player.seekTo(startPos)
            .then(() => player.play())
            .catch(() => player.play());
        }
        if (started && !hasFinished) {
          if (status.currentTime >= startPos + duration / 1000 || status.didJustFinish) {
            hasFinished = true;
            player.pause();
            setIsPlaying(false);
          }
        }
      });

      // Auto-stop fallback with generous margin for load time
      setTimeout(() => {
        if (soundRef.current && !hasFinished) {
          hasFinished = true;
          try {
            soundRef.current.pause();
          } catch (e) {
            // Ignore errors
          }
          setIsPlaying(false);
        }
      }, duration + 4000);

    } catch (e) {
      console.error('Error playing segment:', e);
      setIsPlaying(false);
      Alert.alert('Error', 'No se pudo reproducir el audio');
    }
  };

  // Voice recording for listening test
  const startListeningRecording = async () => {
    const hasPermission = await requestMicPermission();
    if (!hasPermission) return;

    try {
      await setAudioModeAsync({
        allowsRecording: true,
        playsInSilentMode: true,
      });

      // HIGH_QUALITY preset records M4A/AAC which is compatible with Whisper
      await listeningRecorder.prepareToRecordAsync();
      listeningRecorder.record();
      setIsListeningRecording(true);
    } catch (e) {
      console.error('Recording error:', e);
      Alert.alert('Error', 'No se pudo iniciar la grabación');
    }
  };

  const stopListeningRecording = async () => {
    setIsListeningRecording(false);
    setIsTranscribing(true);
    
    try {
      await listeningRecorder.stop();
      const uri = listeningRecorder.uri;
      
      if (uri) {
        // Transcribe the audio
        const result = await apiService.transcribeAudio(uri);
        if (result.transcription) {
          setUserResponse(result.transcription);
        }
      }
    } catch (e) {
      console.error('Stop recording error:', e);
      Alert.alert('Error', 'No se pudo procesar el audio');
    } finally {
      setIsTranscribing(false);
    }
  };

  const submitListeningResponse = async () => {
    if (!listeningSegment || !userResponse.trim()) {
      Alert.alert('Error', 'Por favor escribe lo que escuchaste');
      return;
    }

    if (!accessCode) {
      Alert.alert('Error', 'Código de acceso no encontrado');
      return;
    }

    setIsEvaluating(true);
    try {
      const result = await apiService.evaluateListeningTest(accessCode, {
        video_id: listeningSegment.video_id,
        subtitle_id: listeningSegment.subtitle_id,
        original_text: listeningSegment.text,
        user_response: userResponse.trim(),
        replay_count: replayCount,
      });
      
      setListeningResult(result);
      setShowListeningResult(true);
    } catch (error) {
      console.error('Error evaluating:', error);
      Alert.alert('Error', 'No se pudo evaluar la respuesta');
    } finally {
      setIsEvaluating(false);
    }
  };

  const exitListeningTest = () => {
    setListeningSegment(null);
    setReplayCount(0);
    setUserResponse('');
    setListeningResult(null);
    setShowListeningResult(false);
    setMode('menu');
    if (soundRef.current) {
      soundRef.current.pause();
    }
  };

  // ============== Render Functions ==============

  // Main Menu Screen
  const renderMenu = () => (
    <SafeAreaView style={styles.container} edges={['bottom']}>
      <ScrollView {...menuScroll} style={styles.scrollView} contentContainerStyle={styles.menuContent}>
        <View style={styles.header}>
          <View style={styles.headerIcon}>
            <Ionicons name="school" size={40} color="#2196F3" />
          </View>
          <Text style={styles.title}>Centro de Práctica</Text>
          <Text style={styles.subtitle}>
            Mejora tus habilidades de comunicación aeronáutica
          </Text>
        </View>

        {/* NEW: ATC Trainer Card */}
        <TouchableOpacity
          ref={tutorialRef('practice-trainer')}
          style={[styles.modeCard, { borderWidth: 1, borderColor: '#2196F3' }]}
          onPress={() => router.push('/student/atc')}
          activeOpacity={0.8}
        >
          <View style={styles.modeIconContainer}>
            <View style={[styles.modeIcon, { backgroundColor: '#2196F320' }]}>
              <Ionicons name="airplane" size={40} color="#2196F3" />
            </View>
          </View>
          <View style={styles.modeInfo}>
            <Text style={styles.modeTitle}>Entrenador ATC</Text>
            <Text style={styles.modeDescription}>
              Escenarios reales con mapa, radio y transpondedor, voz del controlador e instructor, y evaluación final.
            </Text>
          </View>
          <View style={styles.modeArrow}>
            <Ionicons name="chevron-forward" size={24} color="#888" />
          </View>
        </TouchableOpacity>

        {/* Exercises of the path lessons (replaces the classic ATC simulator) */}
        <TouchableOpacity
          ref={tutorialRef('practice-classes')}
          style={styles.modeCard}
          onPress={() => router.push('/student/path-practice' as any)}
          activeOpacity={0.8}
          testID="practice-path-card"
        >
          <View style={styles.modeIconContainer}>
            <View style={[styles.modeIcon, { backgroundColor: '#F5A52420' }]}>
              <Ionicons name="layers" size={40} color="#F5A524" />
            </View>
          </View>
          <View style={styles.modeInfo}>
            <Text style={styles.modeTitle}>Prácticas de las clases</Text>
            <Text style={styles.modeDescription}>
              Vocabulario, readback y pronunciación de cada nivel de tu ruta, para repasar cuando quieras
            </Text>
          </View>
          <View style={styles.modeArrow}>
            <Ionicons name="chevron-forward" size={24} color="#888" />
          </View>
        </TouchableOpacity>

        {/* Listening Test Card */}
        <TouchableOpacity
          ref={tutorialRef('practice-listening')}
          style={styles.modeCard}
          onPress={() => {
            setMode('listening');
            loadRandomSegment();
          }}
          activeOpacity={0.8}
        >
          <View style={styles.modeIconContainer}>
            <View style={[styles.modeIcon, { backgroundColor: '#FF980020' }]}>
              <Ionicons name="headset" size={40} color="#FF9800" />
            </View>
          </View>
          <View style={styles.modeInfo}>
            <Text style={styles.modeTitle}>Listening Test</Text>
            <Text style={styles.modeDescription}>
              Escucha segmentos de audio reales y transcribe lo que escuchas para evaluar tu comprensión
            </Text>
          </View>
          <View style={styles.modeArrow}>
            <Ionicons name="chevron-forward" size={24} color="#888" />
          </View>
        </TouchableOpacity>

        {/* Tips Section */}
        <View style={styles.tipsSection}>
          <Text style={styles.tipsTitle}>Consejos</Text>
          <View style={styles.tipCard}>
            <Ionicons name="bulb" size={20} color="#FF9800" />
            <Text style={styles.tipText}>
              Escucha atentamente y repite las transmisiones para mejorar
            </Text>
          </View>
          <View style={styles.tipCard}>
            <Ionicons name="repeat" size={20} color="#4CAF50" />
            <Text style={styles.tipText}>
              La práctica constante es clave para dominar la fraseología
            </Text>
          </View>
        </View>
      </ScrollView>
    </SafeAreaView>
  );

  // Listening Test Screen
  const renderListeningTest = () => (
    <SafeAreaView style={styles.listeningContainer} edges={['bottom']}>
      {/* Header */}
      <View style={styles.listeningHeader}>
        <TouchableOpacity onPress={exitListeningTest} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color="#fff" />
        </TouchableOpacity>
        <Text style={styles.listeningTitle}>Listening Test</Text>
        <View style={styles.replayBadge}>
          <Ionicons name="repeat" size={14} color="#FF9800" />
          <Text style={styles.replayCount}>{replayCount}</Text>
        </View>
      </View>

      {loading ? (
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color="#2196F3" />
          <Text style={styles.loadingText}>Cargando audio...</Text>
        </View>
      ) : listeningSegment ? (
        <ScrollView style={styles.listeningContent}>
          {/* Level Selector */}
          <View style={styles.levelSelectorContainer}>
            <Text style={styles.levelLabel}>Nivel de dificultad:</Text>
            <View style={styles.levelSelector}>
              {[1, 2, 3].map((level) => (
                <TouchableOpacity
                  key={level}
                  style={[
                    styles.levelButton,
                    selectedLevel === level && styles.levelButtonActive
                  ]}
                  onPress={() => {
                    setSelectedLevel(level);
                    loadRandomSegment();
                  }}
                >
                  <Text style={[
                    styles.levelButtonText,
                    selectedLevel === level && styles.levelButtonTextActive
                  ]}>
                    {level}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>
            <Text style={styles.levelDescription}>
              {selectedLevel === 1 && '0-5 seg (Fácil)'}
              {selectedLevel === 2 && '5-10 seg (Intermedio)'}
              {selectedLevel === 3 && '10+ seg (Avanzado)'}
            </Text>
          </View>

          {/* Video Info */}
          <View style={styles.segmentInfo}>
            <Ionicons name="videocam" size={20} color="#888" />
            <Text style={styles.segmentTitle}>{listeningSegment.video_title}</Text>
            <View style={styles.durationBadgeSmall}>
              <Text style={styles.durationTextSmall}>{listeningSegment.duration}s</Text>
            </View>
          </View>

          {/* Audio Player */}
          <View style={styles.audioPlayerCard}>
            <Text style={styles.audioInstructions}>
              Escucha el audio y escribe lo que escuchas
            </Text>
            
            <TouchableOpacity
              style={[styles.playButton, isPlaying && styles.playButtonActive]}
              onPress={playListeningSegment}
              disabled={isPlaying}
            >
              <Ionicons 
                name={isPlaying ? "volume-high" : "play"} 
                size={32} 
                color="#fff" 
              />
              <Text style={styles.playButtonText}>
                {isPlaying ? 'Reproduciendo...' : 'Reproducir Audio'}
              </Text>
            </TouchableOpacity>

            <Text style={styles.replayInfo}>
              Reproducciones: {replayCount} {replayCount === 1 ? 'vez' : 'veces'}
            </Text>
          </View>

          {/* Response Mode Selector */}
          <View style={styles.responseModeSelector}>
            <TouchableOpacity
              style={[styles.modeButton, responseMode === 'text' && styles.modeButtonActive]}
              onPress={() => setResponseMode('text')}
            >
              <Ionicons name="text" size={18} color={responseMode === 'text' ? '#fff' : '#888'} />
              <Text style={[styles.modeButtonText, responseMode === 'text' && styles.modeButtonTextActive]}>Texto</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={[styles.modeButton, responseMode === 'voice' && styles.modeButtonActive]}
              onPress={() => setResponseMode('voice')}
            >
              <Ionicons name="mic" size={18} color={responseMode === 'voice' ? '#fff' : '#888'} />
              <Text style={[styles.modeButtonText, responseMode === 'voice' && styles.modeButtonTextActive]}>Voz</Text>
            </TouchableOpacity>
          </View>

          {/* Response Input */}
          <View style={styles.responseSection}>
            <Text style={styles.responseLabel}>Tu transcripción:</Text>
            
            {responseMode === 'voice' ? (
              <View style={styles.voiceInputContainer}>
                {isTranscribing ? (
                  <View style={styles.transcribingContainer}>
                    <ActivityIndicator size="large" color="#9C27B0" />
                    <Text style={styles.transcribingText}>Transcribiendo...</Text>
                  </View>
                ) : (
                  <>
                    <TouchableOpacity
                      style={[styles.voiceRecordButton, isListeningRecording && styles.voiceRecordButtonActive]}
                      onPress={isListeningRecording ? stopListeningRecording : startListeningRecording}
                    >
                      <Text style={styles.pttButtonText}>
                        {isListeningRecording ? 'STOP' : 'PTT'}
                      </Text>
                    </TouchableOpacity>
                    <Text style={styles.voiceInstructions}>
                      {isListeningRecording ? 'Grabando... Toca para detener' : 'Push To Talk - Mantén presionado para grabar'}
                    </Text>
                  </>
                )}
                
                {userResponse.trim() && (
                  <View style={styles.transcriptionPreview}>
                    <Text style={styles.transcriptionPreviewLabel}>Transcripción:</Text>
                    <Text style={styles.transcriptionPreviewText}>{userResponse}</Text>
                  </View>
                )}
              </View>
            ) : (
              <TextInput
                style={styles.responseInput}
                value={userResponse}
                onChangeText={setUserResponse}
                placeholder="Escribe lo que escuchaste..."
                placeholderTextColor="#666"
                multiline
                numberOfLines={4}
                textAlignVertical="top"
              />
            )}
          </View>

          {/* Submit Button */}
          <TouchableOpacity
            style={[
              styles.submitButton,
              (!userResponse.trim() || isEvaluating) && styles.submitButtonDisabled
            ]}
            onPress={submitListeningResponse}
            disabled={!userResponse.trim() || isEvaluating}
          >
            {isEvaluating ? (
              <ActivityIndicator color="#fff" />
            ) : (
              <>
                <Ionicons name="checkmark-circle" size={24} color="#fff" />
                <Text style={styles.submitButtonText}>Enviar Respuesta</Text>
              </>
            )}
          </TouchableOpacity>

          {/* Next Button */}
          <TouchableOpacity
            style={styles.nextButton}
            onPress={loadRandomSegment}
          >
            <Ionicons name="shuffle" size={20} color="#2196F3" />
            <Text style={styles.nextButtonText}>Siguiente Audio</Text>
          </TouchableOpacity>
        </ScrollView>
      ) : (
        <View style={styles.errorContainer}>
          <Ionicons name="alert-circle" size={48} color="#F44336" />
          <Text style={styles.errorText}>No se pudo cargar el audio</Text>
          <TouchableOpacity style={styles.retryButton} onPress={loadRandomSegment}>
            <Text style={styles.retryButtonText}>Reintentar</Text>
          </TouchableOpacity>
        </View>
      )}

      {/* Result Modal */}
      {showListeningResult && listeningResult && (
        <View style={styles.resultOverlay}>
          <View style={styles.resultCard}>
            <View style={styles.resultHeader}>
              <Text style={styles.resultTitle}>Resultado</Text>
              <TouchableOpacity onPress={() => setShowListeningResult(false)}>
                <Ionicons name="close" size={24} color="#fff" />
              </TouchableOpacity>
            </View>

            {/* Score Circle */}
            <View style={styles.scoreContainer}>
              <View style={[
                styles.scoreCircle,
                { borderColor: listeningResult.score >= 80 ? '#4CAF50' : listeningResult.score >= 60 ? '#FF9800' : '#F44336' }
              ]}>
                <Text style={styles.scoreValue}>{Math.round(listeningResult.score)}</Text>
                <Text style={styles.scoreLabel}>/ 100</Text>
              </View>
            </View>

            {/* Replay Count Info */}
            <View style={styles.replayResultInfo}>
              <Ionicons name="repeat" size={16} color="#FF9800" />
              <Text style={styles.replayResultText}>
                Reproducciones: {listeningResult.replay_count}
              </Text>
            </View>

            {/* Feedback */}
            <View style={styles.feedbackSection}>
              <Text style={styles.feedbackLabel}>Retroalimentación:</Text>
              <Text style={styles.feedbackText}>{listeningResult.feedback}</Text>
            </View>

            {/* Original Text */}
            <View style={styles.originalSection}>
              <Text style={styles.originalLabel}>Texto original:</Text>
              <Text style={styles.originalText}>{listeningResult.original_text}</Text>
            </View>

            {/* Continue Button */}
            <TouchableOpacity
              style={styles.continueButton}
              onPress={() => {
                setShowListeningResult(false);
                loadRandomSegment();
              }}
            >
              <Text style={styles.continueButtonText}>Siguiente Audio</Text>
            </TouchableOpacity>
          </View>
        </View>
      )}
    </SafeAreaView>
  );

  // ============== Main Render ==============

  if (mode === 'menu') {
    return renderMenu();
  }

  if (mode === 'listening') {
    return renderListeningTest();
  }

  return renderMenu();
}

// ============== Styles ==============

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#121212',
  },
  scrollView: {
    flex: 1,
  },
  menuContent: {
    padding: 20,
    paddingBottom: 40,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: '#121212',
  },
  loadingText: {
    color: '#888',
    marginTop: 16,
    fontSize: 16,
  },
  header: {
    alignItems: 'center',
    marginBottom: 32,
    paddingTop: 16,
  },
  headerIcon: {
    width: 80,
    height: 80,
    backgroundColor: '#1E1E1E',
    borderRadius: 40,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 16,
  },
  title: {
    fontSize: 28,
    fontWeight: 'bold',
    color: '#fff',
    marginBottom: 8,
  },
  subtitle: {
    fontSize: 15,
    color: '#888',
    textAlign: 'center',
  },
  modeCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#1E1E1E',
    borderRadius: 16,
    padding: 20,
    marginBottom: 16,
  },
  modeIconContainer: {
    marginRight: 16,
  },
  modeIcon: {
    width: 70,
    height: 70,
    borderRadius: 35,
    justifyContent: 'center',
    alignItems: 'center',
  },
  modeInfo: {
    flex: 1,
  },
  modeTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: '#fff',
    marginBottom: 6,
  },
  modeDescription: {
    fontSize: 13,
    color: '#888',
    lineHeight: 18,
  },
  modeArrow: {
    marginLeft: 8,
  },
  tipsSection: {
    marginTop: 24,
  },
  tipsTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: '#fff',
    marginBottom: 12,
  },
  tipCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#1E1E1E',
    padding: 14,
    borderRadius: 12,
    marginBottom: 8,
    gap: 12,
  },
  tipText: {
    flex: 1,
    color: '#ccc',
    fontSize: 14,
    lineHeight: 20,
  },
  // Listening Test Styles
  listeningContainer: {
    flex: 1,
    backgroundColor: '#121212',
  },
  listeningHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 16,
    borderBottomWidth: 1,
    borderBottomColor: '#333',
  },
  backButton: {
    padding: 8,
    marginRight: 12,
  },
  listeningTitle: {
    flex: 1,
    fontSize: 20,
    fontWeight: '600',
    color: '#fff',
  },
  replayBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FF980020',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 16,
    gap: 4,
  },
  replayCount: {
    color: '#FF9800',
    fontSize: 14,
    fontWeight: '600',
  },
  listeningContent: {
    flex: 1,
    padding: 20,
  },
  segmentInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#1E1E1E',
    padding: 12,
    borderRadius: 10,
    marginBottom: 20,
    gap: 8,
  },
  segmentTitle: {
    color: '#fff',
    fontSize: 14,
    flex: 1,
  },
  audioPlayerCard: {
    backgroundColor: '#1E1E1E',
    borderRadius: 16,
    padding: 24,
    alignItems: 'center',
    marginBottom: 24,
  },
  audioInstructions: {
    color: '#888',
    fontSize: 14,
    marginBottom: 20,
    textAlign: 'center',
  },
  playButton: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#2196F3',
    paddingHorizontal: 32,
    paddingVertical: 16,
    borderRadius: 30,
    gap: 12,
  },
  playButtonActive: {
    backgroundColor: '#4CAF50',
  },
  playButtonText: {
    color: '#fff',
    fontSize: 16,
    fontWeight: '600',
  },
  replayInfo: {
    color: '#666',
    fontSize: 13,
    marginTop: 16,
  },
  levelSelectorContainer: {
    backgroundColor: '#1E1E1E',
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
  },
  levelLabel: {
    color: '#fff',
    fontSize: 14,
    fontWeight: '600',
    marginBottom: 12,
  },
  levelSelector: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginBottom: 8,
  },
  levelButton: {
    flex: 1,
    marginHorizontal: 4,
    paddingVertical: 12,
    backgroundColor: '#2A2A2A',
    borderRadius: 8,
    alignItems: 'center',
    borderWidth: 2,
    borderColor: 'transparent',
  },
  levelButtonActive: {
    backgroundColor: '#2196F320',
    borderColor: '#2196F3',
  },
  levelButtonText: {
    color: '#888',
    fontSize: 18,
    fontWeight: 'bold',
  },
  levelButtonTextActive: {
    color: '#2196F3',
  },
  levelDescription: {
    color: '#888',
    fontSize: 12,
    textAlign: 'center',
    marginTop: 8,
  },
  durationBadgeSmall: {
    backgroundColor: '#2196F320',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 8,
    marginLeft: 'auto',
  },
  durationTextSmall: {
    color: '#2196F3',
    fontSize: 12,
    fontWeight: '600',
  },
  responseSection: {
    marginBottom: 20,
  },
  responseLabel: {
    color: '#fff',
    fontSize: 16,
    fontWeight: '600',
    marginBottom: 12,
  },
  responseInput: {
    backgroundColor: '#1E1E1E',
    borderRadius: 12,
    padding: 16,
    color: '#fff',
    fontSize: 16,
    minHeight: 120,
    textAlignVertical: 'top',
  },
  responseModeSelector: {
    flexDirection: 'row',
    backgroundColor: '#1E1E1E',
    borderRadius: 12,
    padding: 4,
    marginBottom: 16,
  },
  modeButton: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 12,
    borderRadius: 8,
    gap: 8,
  },
  modeButtonActive: {
    backgroundColor: '#2196F3',
  },
  modeButtonText: {
    color: '#888',
    fontSize: 15,
    fontWeight: '600',
  },
  modeButtonTextActive: {
    color: '#fff',
  },
  voiceInputContainer: {
    backgroundColor: '#1E1E1E',
    borderRadius: 12,
    padding: 24,
    alignItems: 'center',
    minHeight: 180,
    justifyContent: 'center',
  },
  voiceRecordButton: {
    width: 100,
    height: 100,
    borderRadius: 50,
    backgroundColor: '#F44336',
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 16,
  },
  voiceRecordButtonActive: {
    backgroundColor: '#4CAF50',
  },
  pttButtonText: {
    color: '#fff',
    fontSize: 24,
    fontWeight: 'bold',
    fontFamily: Platform.OS === 'ios' ? 'Courier' : 'monospace',
  },
  voiceInstructions: {
    color: '#888',
    fontSize: 14,
    textAlign: 'center',
  },
  transcribingContainer: {
    alignItems: 'center',
    gap: 16,
  },
  transcribingText: {
    color: '#9C27B0',
    fontSize: 16,
    fontWeight: '500',
  },
  transcriptionPreview: {
    backgroundColor: '#0D0D0D',
    borderRadius: 8,
    padding: 12,
    marginTop: 16,
    width: '100%',
  },
  transcriptionPreviewLabel: {
    color: '#4CAF50',
    fontSize: 12,
    fontWeight: '600',
    marginBottom: 4,
  },
  transcriptionPreviewText: {
    color: '#fff',
    fontSize: 14,
    lineHeight: 20,
  },
  submitButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#4CAF50',
    padding: 16,
    borderRadius: 12,
    gap: 10,
    marginBottom: 12,
  },
  submitButtonDisabled: {
    backgroundColor: '#333',
  },
  submitButtonText: {
    color: '#fff',
    fontSize: 17,
    fontWeight: '600',
  },
  nextButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 16,
    gap: 8,
  },
  nextButtonText: {
    color: '#2196F3',
    fontSize: 15,
    fontWeight: '500',
  },
  errorContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 40,
  },
  errorText: {
    color: '#888',
    fontSize: 16,
    marginTop: 16,
    marginBottom: 24,
  },
  retryButton: {
    backgroundColor: '#2196F3',
    paddingHorizontal: 24,
    paddingVertical: 12,
    borderRadius: 8,
  },
  retryButtonText: {
    color: '#fff',
    fontSize: 16,
    fontWeight: '600',
  },
  // Result Modal
  resultOverlay: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    backgroundColor: 'rgba(0,0,0,0.9)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 20,
  },
  resultCard: {
    backgroundColor: '#1E1E1E',
    borderRadius: 20,
    padding: 24,
    width: '100%',
    maxHeight: '85%',
  },
  resultHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 20,
  },
  resultTitle: {
    color: '#fff',
    fontSize: 22,
    fontWeight: 'bold',
  },
  scoreContainer: {
    alignItems: 'center',
    marginBottom: 20,
  },
  scoreCircle: {
    width: 100,
    height: 100,
    borderRadius: 50,
    borderWidth: 4,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: '#0D0D0D',
  },
  scoreValue: {
    color: '#fff',
    fontSize: 36,
    fontWeight: 'bold',
  },
  scoreLabel: {
    color: '#888',
    fontSize: 14,
  },
  replayResultInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    marginBottom: 20,
  },
  replayResultText: {
    color: '#FF9800',
    fontSize: 14,
  },
  feedbackSection: {
    marginBottom: 16,
  },
  feedbackLabel: {
    color: '#fff',
    fontSize: 15,
    fontWeight: '600',
    marginBottom: 8,
  },
  feedbackText: {
    color: '#ccc',
    fontSize: 14,
    lineHeight: 22,
  },
  originalSection: {
    backgroundColor: '#0D0D0D',
    padding: 16,
    borderRadius: 12,
    marginBottom: 20,
  },
  originalLabel: {
    color: '#4CAF50',
    fontSize: 13,
    fontWeight: '600',
    marginBottom: 8,
  },
  originalText: {
    color: '#fff',
    fontSize: 14,
    lineHeight: 22,
    fontStyle: 'italic',
  },
  continueButton: {
    backgroundColor: '#2196F3',
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
  },
  continueButtonText: {
    color: '#fff',
    fontSize: 16,
    fontWeight: '600',
  },
  // Evaluation Modal
  // Aircraft Setup Modal
});
