import axios from 'axios';
import { Platform } from 'react-native';

export const API_URL = process.env.EXPO_PUBLIC_BACKEND_URL || '';

const api = axios.create({
  baseURL: `${API_URL}/api`,
  timeout: 60000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Admin session: the panel's calls carry a signed token from /admin/login.
let adminToken: string | null = null;
let onAdminAuthLost: (() => void) | null = null;
export const setAdminToken = (token: string | null) => { adminToken = token; };
export const setOnAdminAuthLost = (fn: (() => void) | null) => { onAdminAuthLost = fn; };

api.interceptors.request.use((config) => {
  if (adminToken) {
    (config.headers as any)['X-Admin-Token'] = adminToken;
  }
  return config;
});
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const detail = error?.response?.data?.detail;
    if (error?.response?.status === 401 && typeof detail === 'string' && detail.startsWith('ADMIN_AUTH') && onAdminAuthLost) {
      onAdminAuthLost();
    }
    return Promise.reject(error);
  },
);

export const apiService = {
  // Admin Auth
  adminLogin: async (password: string): Promise<{ success: boolean; token?: string; role?: 'admin' | 'review' }> => {
    const response = await api.post('/admin/login', { password });
    return response.data;
  },

  // Categories
  getCategories: async () => {
    const response = await api.get('/categories');
    return response.data;
  },
  createCategory: async (data: { name: string; description?: string; order?: number }) => {
    const response = await api.post('/categories', data);
    return response.data;
  },
  updateCategory: async (id: string, data: { name?: string; description?: string }) => {
    const response = await api.put(`/categories/${id}`, data);
    return response.data;
  },
  updateCategoryOrder: async (categories: { id: string; order: number }[]) => {
    const response = await api.put('/categories/order', { categories });
    return response.data;
  },
  deleteCategory: async (id: string) => {
    const response = await api.delete(`/categories/${id}`);
    return response.data;
  },

  // Videos
  getVideos: async (category?: string) => {
    const params = category ? { category } : {};
    const response = await api.get('/videos', { params });
    return response.data;
  },
  getVideo: async (id: string) => {
    const response = await api.get(`/videos/${id}`);
    return response.data;
  },
  uploadVideo: async (formData: FormData, onProgress?: (progress: number) => void) => {
    const response = await api.post('/videos', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      onUploadProgress: (progressEvent) => {
        if (onProgress && progressEvent.total) {
          const progress = Math.round((progressEvent.loaded * 100) / progressEvent.total);
          onProgress(progress);
        }
      },
    });
    return response.data;
  },
  updateVideo: async (id: string, data: { title?: string; description?: string; category?: string; categories?: string[]; subtitles?: any[] }) => {
    const response = await api.put(`/videos/${id}`, data);
    return response.data;
  },
  deleteVideo: async (id: string) => {
    const response = await api.delete(`/videos/${id}`);
    return response.data;
  },
  retranscribeVideo: async (id: string) => {
    const response = await api.post(`/videos/${id}/retranscribe`);
    return response.data;
  },
  getVideoStreamUrl: (id: string) => {
    return `${API_URL}/api/videos/${id}/stream`;
  },
  getVideoThumbnailUrl: (id: string) => {
    return `${API_URL}/api/videos/${id}/thumbnail`;
  },
  translateSubtitles: async (videoId: string, targetLanguage: string = 'es') => {
    const response = await api.post(`/videos/${videoId}/translate-subtitles`, { target_language: targetLanguage });
    return response.data;
  },

  // Subtitles
  addSubtitle: async (videoId: string, subtitle: { start_time: number; end_time: number; text: string }) => {
    const response = await api.post(`/videos/${videoId}/subtitles`, subtitle);
    return response.data;
  },
  updateSubtitle: async (videoId: string, subtitleId: string, subtitle: { start_time: number; end_time: number; text: string }) => {
    const response = await api.put(`/videos/${videoId}/subtitles/${subtitleId}`, subtitle);
    return response.data;
  },
  deleteSubtitle: async (videoId: string, subtitleId: string) => {
    const response = await api.delete(`/videos/${videoId}/subtitles/${subtitleId}`);
    return response.data;
  },

  // Access Codes
  getAccessCodes: async () => {
    const response = await api.get('/access-codes');
    return response.data;
  },
  createAccessCode: async (client_name: string, code?: string, expires_at?: string) => {
    const response = await api.post('/access-codes', { client_name, code, expires_at });
    return response.data;
  },
  verifyAccessCode: async (code: string, deviceId?: string) => {
    const response = await api.post('/access-codes/verify', { code, device_id: deviceId });
    return response.data;
  },
  changeOwnAccessCode: async (currentCode: string, newCode: string, confirmNewCode: string, deviceId?: string) => {
    const response = await api.post('/access-codes/change-own', {
      current_code: currentCode,
      new_code: newCode,
      confirm_new_code: confirmNewCode,
      device_id: deviceId,
    });
    return response.data;
  },
  toggleVideoPublish: async (id: string) => {
    const response = await api.put(`/videos/${id}/toggle-publish`);
    return response.data;
  },
  updateCodeExpiry: async (id: string, days: number | null) => {
    const response = await api.put(`/access-codes/${id}/expiry`, { days });
    return response.data;
  },
  toggleAccessCode: async (id: string) => {
    const response = await api.put(`/access-codes/${id}/toggle`);
    return response.data;
  },
  deleteAccessCode: async (id: string) => {
    const response = await api.delete(`/access-codes/${id}`);
    return response.data;
  },

  // User Progress
  getProgress: async (accessCode: string) => {
    const response = await api.get(`/progress/${accessCode}`);
    return response.data;
  },
  updateProgress: async (
    accessCode: string,
    videoId: string,
    data: { watched_count?: number; last_position?: number; is_favorite?: boolean; completed?: boolean; ready_for_evaluation?: boolean }
  ) => {
    const response = await api.post(`/progress/${accessCode}/${videoId}`, data);
    return response.data;
  },
  getFavorites: async (accessCode: string) => {
    const response = await api.get(`/favorites/${accessCode}`);
    return response.data;
  },
  getWatchedVideos: async (accessCode: string) => {
    const response = await api.get(`/watched/${accessCode}`);
    return response.data;
  },

  // ATC Simulation
  getATCScenarios: async () => {
    const response = await api.get('/atc/scenarios');
    return response.data;
  },
  getATCAircraftTypes: async () => {
    const response = await api.get('/atc/aircraft-types');
    return response.data;
  },
  getATCInitialContact: async (scenarioId: string, callsign?: string, aircraftType?: string) => {
    let url = `/atc/initial-contact/${scenarioId}`;
    const params: string[] = [];
    if (callsign) params.push(`callsign=${encodeURIComponent(callsign)}`);
    if (aircraftType) params.push(`aircraft_type=${encodeURIComponent(aircraftType)}`);
    if (params.length > 0) url += `?${params.join('&')}`;
    const response = await api.get(url);
    return response.data;
  },
  simulateATC: async (scenarioId: string, pilotMessage: string, sessionId: string, callsign?: string, aircraftType?: string, radioRealism: boolean = true, pilotFrequency?: string) => {
    const response = await api.post('/atc/simulate', {
      scenario_id: scenarioId,
      pilot_message: pilotMessage,
      session_id: sessionId,
      callsign,
      aircraft_type: aircraftType,
      radio_realism: radioRealism,
      pilot_frequency: pilotFrequency,
    });
    return response.data;
  },
  resetATCSession: async (sessionId: string, scenarioId: string) => {
    const response = await api.post(`/atc/reset-session?session_id=${sessionId}&scenario_id=${scenarioId}`);
    return response.data;
  },
  evaluatePilotTransmission: async (pilotMessage: string, scenarioId: string, expectedContext?: string) => {
    const response = await api.post('/atc/evaluate', {
      pilot_message: pilotMessage,
      scenario_id: scenarioId,
      expected_context: expectedContext,
    });
    return response.data;
  },

  // Listening Test
  getRandomListeningSegment: async (accessCode: string, level: number = 1) => {
    const response = await api.get(`/listening-test/random-segment/${accessCode}?level=${level}`);
    return response.data;
  },
  evaluateListeningTest: async (accessCode: string, data: {
    video_id: string;
    subtitle_id: string;
    original_text: string;
    user_response: string;
    replay_count: number;
  }) => {
    const response = await api.post(`/listening-test/evaluate/${accessCode}`, data);
    return response.data;
  },
  getListeningTestHistory: async (accessCode: string) => {
    const response = await api.get(`/listening-test/history/${accessCode}`);
    return response.data;
  },
  
  // Audio Transcription
  transcribeAudio: async (audioUri: string) => {
    const formData = new FormData();
    
    // Determine the file extension from the URI
    const uriParts = audioUri.split('.');
    const extension = uriParts.length > 1 ? uriParts[uriParts.length - 1].toLowerCase() : 'm4a';
    
    // Map extension to MIME type
    const mimeTypes: Record<string, string> = {
      'm4a': 'audio/m4a',
      'mp3': 'audio/mpeg',
      'mp4': 'audio/mp4',
      'wav': 'audio/wav',
      'webm': 'audio/webm',
      'ogg': 'audio/ogg',
      'flac': 'audio/flac',
      'caf': 'audio/x-caf',
    };
    
    const mimeType = mimeTypes[extension] || 'audio/m4a';
    const fileName = `recording.${extension}`;
    
    formData.append('audio', {
      uri: audioUri,
      type: mimeType,
      name: fileName,
    } as any);
    
    const response = await api.post('/transcribe-audio', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  },

  // App Settings
  getAppSettings: async () => {
    const response = await api.get('/settings');
    return response.data;
  },
  updateAppSettings: async (settings: { help_content?: string; intro_video_id?: string | null }) => {
    const response = await api.put('/settings', settings);
    return response.data;
  },
  getIntroVideo: async () => {
    const response = await api.get('/settings/intro-video');
    return response.data;
  },

  // Learning Path
  getLearningPath: async () => {
    const response = await api.get('/learning-path');
    return response.data;
  },
  updateLearningPath: async (items: { video_id: string; order: number; is_path_exclusive: boolean }[]) => {
    const response = await api.put('/learning-path', { items });
    return response.data;
  },
  getLearningPathVideos: async (accessCode: string) => {
    const response = await api.get(`/learning-path/videos/${accessCode}`);
    return response.data;
  },

  // Path Sections (levels with evaluations)
  getPathSections: async () => {
    const response = await api.get('/path-sections');
    return response.data;
  },
  createPathSection: async (data: { name: string; category_id: string; order: number; keywords: string[]; pass_score: number; subtitle?: string; description?: string; video_ids?: string[]; intro_video_id?: string }) => {
    const response = await api.post('/path-sections', data);
    return response.data;
  },
  updatePathSection: async (id: string, data: any) => {
    const response = await api.put(`/path-sections/${id}`, data);
    return response.data;
  },
  deletePathSection: async (id: string) => {
    const response = await api.delete(`/path-sections/${id}`);
    return response.data;
  },
  generateSectionQuestions: async (id: string) => {
    const response = await api.post(`/path-sections/${id}/generate-questions`, {}, { timeout: 90000 });
    return response.data;
  },
  getStudentPathSections: async (accessCode: string) => {
    const response = await api.get(`/path-sections/student/${accessCode}`);
    return response.data;
  },
  generateSectionPhrases: async (id: string) => {
    const response = await api.post(`/path-sections/${id}/generate-phrases`, {}, { timeout: 120000 });
    return response.data;
  },
  savePathPractice: async (sectionId: string, accessCode: string, data: { learned?: string[]; score?: number }) => {
    const response = await api.post(`/path-sections/${sectionId}/practice/${accessCode}`, { learned: data.learned || [], score: data.score ?? null });
    return response.data;
  },
  getReadbackQuiz: async (sectionId: string, n: number = 8) => {
    const response = await api.get(`/path-sections/${sectionId}/readback`, { params: { n }, timeout: 30000 });
    return response.data;
  },
  getPronunciation: async (sectionId: string, accessCode: string) => {
    const response = await api.get(`/path-sections/${sectionId}/pronunciation/${accessCode}`);
    return response.data;
  },
  assessPronunciation: async (sectionId: string, accessCode: string, phraseId: string, audioUri: string) => {
    const formData = new FormData();
    formData.append('phrase_id', phraseId);
    if (Platform.OS === 'web') {
      // web recorder gives a blob: URL (webm/opus)
      const blob = await (await fetch(audioUri)).blob();
      const ext = (blob.type.split('/')[1] || 'webm').split(';')[0];
      formData.append('audio', blob, `recording.${ext}`);
    } else {
      const ext = (audioUri.split('?')[0].split('.').pop() || 'm4a').toLowerCase();
      const types: Record<string, string> = { m4a: 'audio/m4a', mp4: 'audio/mp4', caf: 'audio/x-caf', wav: 'audio/wav', '3gp': 'audio/3gpp', aac: 'audio/aac', webm: 'audio/webm' };
      formData.append('audio', { uri: audioUri, type: types[ext] || 'audio/m4a', name: `recording.${ext}` } as any);
    }
    const response = await api.post(`/path-sections/${sectionId}/pronunciation/${accessCode}`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 45000,
    });
    return response.data;
  },
  // In-app tutorial: guides already seen by this student
  getSeenTutorials: async (accessCode: string): Promise<string[]> => {
    const response = await api.get(`/student/${encodeURIComponent(accessCode)}/tutorials`, { timeout: 10000 });
    return response.data.seen || [];
  },
  markTutorialSeen: async (accessCode: string, name: string) => {
    await api.post(`/student/${encodeURIComponent(accessCode)}/tutorials/${name}`);
  },
  // With radio: sounds like the ATC simulator (real controller pace); without radio: slow and clear
  getPhraseAudioUrl: (text: string, facility: string = 'ground', radio: boolean = true, voice: string = '') =>
    `${API_URL}/api/path/phrase-audio?text=${encodeURIComponent(text)}&facility=${encodeURIComponent(facility)}&radio=${radio ? 1 : 0}&voice=${voice}`,
  // Controller instruction + pilot readback, two radio transmissions (as in the simulator)
  getExchangeAudioUrl: (atc: string, pilot: string, facility: string = 'ground', voice: string = '') =>
    `${API_URL}/api/path/exchange-audio?atc=${encodeURIComponent(atc)}&pilot=${encodeURIComponent(pilot)}&facility=${encodeURIComponent(facility)}&voice=${voice}`,
  getWrittenEval: async (sectionId: string) => {
    const response = await api.get(`/path-sections/${sectionId}/written-eval`);
    return response.data;
  },
  submitWrittenEval: async (sectionId: string, accessCode: string, answers: { question_id: string; answer: string }[]) => {
    const response = await api.post(`/path-sections/${sectionId}/written-eval/${accessCode}`, { answers }, { timeout: 90000 });
    return response.data;
  },
  getAudioEval: async (sectionId: string, accessCode: string) => {
    const response = await api.get(`/path-sections/${sectionId}/audio-eval/${accessCode}`, { timeout: 90000 });
    return response.data;
  },
  submitAudioEval: async (sectionId: string, accessCode: string, itemId: string, listeningAnswer: string, speakingTranscript: string) => {
    const response = await api.post(`/path-sections/${sectionId}/audio-eval/${accessCode}`, {
      item_id: itemId,
      listening_answer: listeningAnswer,
      speaking_transcript: speakingTranscript,
    }, { timeout: 90000 });
    return response.data;
  },
  
  // Account Deletion (App Store requirement)
  deleteStudentAccount: async (accessCode: string) => {
    const response = await api.delete(`/student/${accessCode}/account`);
    return response.data;
  },

  // Device Management
  releaseDevice: async (codeId: string) => {
    const response = await api.put(`/access-codes/${codeId}/release-device`);
    return response.data;
  },
  
  // Admin - Student Progress
  getStudents: async () => {
    const response = await api.get('/admin/students');
    return response.data;
  },
  getStudentProgress: async (accessCode: string) => {
    const response = await api.get(`/admin/students/${accessCode}/progress`);
    return response.data;
  },
  
  // Access Code Details & Profile
  getAccessCodeDetails: async (codeId: string) => {
    const response = await api.get(`/access-codes/${codeId}/details`);
    return response.data;
  },
  updateStudentProfile: async (codeId: string, profile: { email?: string; phone?: string; notes?: string; full_name?: string }) => {
    const response = await api.put(`/access-codes/${codeId}/profile`, profile);
    return response.data;
  },
  
  // Login History
  getLoginHistory: async (limit?: number) => {
    const response = await api.get(`/admin/login-history${limit ? `?limit=${limit}` : ''}`);
    return response.data;
  },
  getFailedAttempts: async (limit?: number) => {
    const response = await api.get(`/admin/failed-attempts${limit ? `?limit=${limit}` : ''}`);
    return response.data;
  },

  // ATC Trainer (new simulator engine)
  atcTrainerConfig: async () => {
    const response = await api.get('/atc/trainer/config');
    return response.data;
  },
  atcTrainerScenarios: async (airport?: string) => {
    const response = await api.get('/atc/trainer/scenarios', { params: airport ? { airport } : {} });
    return response.data;
  },
  atcTrainerTrafficLevel: async (code: string) => {
    const response = await api.get(`/atc/trainer/traffic-level/${code}`);
    return response.data;
  },
  atcTrainerAirports: async () => {
    const response = await api.get('/atc/trainer/airports');
    return response.data;
  },
  atcTrainerAirportPack: async (icao: string) => {
    const response = await api.get(`/atc/trainer/airports/${icao}/pack`);
    return response.data;
  },
  atcTrainerTraffic: async (sid: string, frequency: string, chain = false, silent = false) => {
    const response = await api.get(`/atc/trainer/sessions/${sid}/traffic`, { params: { frequency, chain, silent }, timeout: 60000 });
    return response.data;
  },
  atcTrainerTrafficPlan: async (sid: string) => {
    const response = await api.get(`/atc/trainer/sessions/${sid}/traffic-plan`);
    return response.data;
  },
  atcTrainerRadioClip: async (sid: string, data: { key: string; cs: string; give_way?: boolean; dist_nm?: number; cross?: boolean; flavor?: string; ref_type?: string; ref_leg?: string }) => {
    const response = await api.post(`/atc/trainer/sessions/${sid}/radio-clip`, data, { timeout: 60000 });
    return response.data;
  },
  atcTrainerAdvisory: async (sid: string, data: { own: any; target: any }) => {
    const response = await api.post(`/atc/trainer/sessions/${sid}/advisory`, data, { timeout: 60000 });
    return response.data;
  },
  atcTrainerNudge: async (sid: string, level: number, repeat_text?: string) => {
    const response = await api.post(`/atc/trainer/sessions/${sid}/nudge`, { level, repeat_text }, { timeout: 60000 });
    return response.data;
  },
  atcTrainerClearance: async (sid: string, kind: 'takeoff' | 'land' = 'takeoff') => {
    const response = await api.post(`/atc/trainer/sessions/${sid}/clearance`, { kind }, { timeout: 60000 });
    return response.data;
  },
  atcTrainerClearanceSaid: async (sid: string, text: string, kind: 'takeoff' | 'land' = 'takeoff') => {
    const response = await api.post(`/atc/trainer/sessions/${sid}/clearance/said`, { text, kind });
    return response.data;
  },
  atcTrainerStat: async (sid: string, event: string) => {
    const response = await api.post(`/atc/trainer/sessions/${sid}/stat`, { event });
    return response.data;
  },
  atcTrainerChartUrl: (name: string) => `${API_URL}/api/atc/trainer/chart/${encodeURIComponent(name)}`,
  atcTrainerScenario: async (id: string) => {
    const response = await api.get(`/atc/trainer/scenarios/${id}`);
    return response.data;
  },
  atcTrainerCreateSession: async (data: {
    access_code: string; scenario_id: string; callsign?: string; aircraft_type?: string;
    mode?: string; text_mode?: boolean; radio_realism?: boolean; traffic_level?: string;
  }) => {
    const response = await api.post('/atc/trainer/sessions', data);
    return response.data;
  },
  atcTrainerGetSession: async (sid: string) => {
    const response = await api.get(`/atc/trainer/sessions/${sid}`);
    return response.data;
  },
  atcTrainerTune: async (sid: string, frequency: string) => {
    const response = await api.post(`/atc/trainer/sessions/${sid}/tune`, { frequency });
    return response.data;
  },
  atcTrainerTransponder: async (sid: string, code?: string, ident?: boolean) => {
    const response = await api.post(`/atc/trainer/sessions/${sid}/transponder`, { code, ident });
    return response.data;
  },
  atcTrainerAtis: async (sid: string) => {
    const response = await api.get(`/atc/trainer/sessions/${sid}/atis`, { timeout: 90000 });
    return response.data;
  },
  atcTrainerTransmit: async (sid: string, data: { message: string; frequency?: string; is_text?: boolean; position?: string; traffic?: { cs: string; type: string; state: string }[]; runway?: { available: boolean; why: string } }) => {
    const response = await api.post(`/atc/trainer/sessions/${sid}/transmit`, data, { timeout: 90000 });
    return response.data;
  },
  atcTrainerStt: async (audioUri: string) => {
    const formData = new FormData();
    const uriParts = audioUri.split('.');
    const ext = uriParts.length > 1 ? uriParts[uriParts.length - 1].toLowerCase() : 'm4a';
    const mimes: Record<string, string> = { m4a: 'audio/m4a', mp3: 'audio/mpeg', mp4: 'audio/mp4', wav: 'audio/wav', webm: 'audio/webm', caf: 'audio/x-caf' };
    formData.append('audio', { uri: audioUri, type: mimes[ext] || 'audio/m4a', name: `rec.${ext}` } as any);
    const response = await api.post('/atc/trainer/stt', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }, timeout: 90000,
    });
    return response.data;
  },
  atcTrainerFinish: async (sid: string) => {
    const response = await api.post(`/atc/trainer/sessions/${sid}/finish`, {}, { timeout: 120000 });
    return response.data;
  },
  atcTrainerHistory: async (accessCode: string) => {
    const response = await api.get(`/atc/trainer/history/${accessCode}`);
    return response.data;
  },
  atcTrainerDebrief: async (attemptId: string) => {
    const response = await api.get(`/atc/trainer/debrief/${attemptId}`);
    return response.data;
  },
};

export default api;
