// State of the in-app tutorial: what is being shown and which guides this student already saw.
import { useCallback, useEffect, useRef, useState } from 'react';
import { useFocusEffect } from 'expo-router';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { create } from 'zustand';
import { apiService } from '../utils/api';
import { useAppStore } from '../store/appStore';
import { buildSteps, TutorialCtx, TutorialKind, TutorialStep } from './steps';

const localKey = (code: string) => `tutorialSeen:${code}`;

const readLocal = async (code: string): Promise<string[]> => {
  try { return JSON.parse((await AsyncStorage.getItem(localKey(code))) || '[]'); } catch { return []; }
};

interface TutorialState {
  kind: TutorialKind | null;
  steps: TutorialStep[];
  index: number;
  /** null until it is known for this student: nothing is shown on its own before that. */
  seen: string[] | null;
  /** Video used to explain the player (first one with subtitles). */
  demoVideoId: string | null;
  setDemoVideo: (id: string | null) => void;
  loadSeen: (code: string | null) => Promise<void>;
  start: (kind: TutorialKind, ctx?: TutorialCtx) => void;
  /** Asked for from the help screen: the whole tour, and the level and simulator guides when they are next opened. */
  replay: () => void;
  go: (index: number) => void;
  finish: () => void;
}

export const useTutorial = create<TutorialState>((set, get) => ({
  kind: null,
  steps: [],
  index: 0,
  seen: null,
  demoVideoId: null,

  setDemoVideo: (id) => set({ demoVideoId: id }),

  loadSeen: async (code) => {
    set({ seen: null, kind: null, steps: [], index: 0, demoVideoId: null });
    if (!code) return;
    const local = await readLocal(code);
    try {
      const server = await apiService.getSeenTutorials(code);
      if (useAppStore.getState().accessCode !== code) return;
      set({ seen: Array.from(new Set([...local, ...server])) });
      // Seen while offline: tell the server now
      local.filter((k) => !server.includes(k)).forEach((k) => apiService.markTutorialSeen(code, k).catch(() => {}));
    } catch {
      // No connection: do not bother the student with a guide they may have seen already
    }
  },

  start: (kind, ctx = {}) => {
    if (get().kind) return;
    set({ kind, steps: buildSteps(kind, ctx), index: 0 });
  },

  replay: () => {
    set({ seen: [] });
    get().start('tour');
  },

  go: (index) => set((s) => ({ index: Math.max(0, Math.min(s.steps.length - 1, index)) })),

  finish: () => {
    const { kind, seen } = get();
    set({ kind: null, steps: [], index: 0 });
    const code = useAppStore.getState().accessCode;
    if (!kind || !code) return;
    const next = Array.from(new Set([...(seen || []), kind]));
    set({ seen: next });
    AsyncStorage.setItem(localKey(code), JSON.stringify(next)).catch(() => {});
    apiService.markTutorialSeen(code, kind).catch(() => {});
  },
}));

/** Id of the step on screen, or null. Screens use it to show what the step explains. */
export const useTutorialStep = (): string | null => useTutorial((s) => (s.kind ? s.steps[s.index]?.id ?? null : null));

/** Shows a guide by itself the first time its screen is ready and in front. */
export const useTutorialAutoStart = (kind: TutorialKind, ready: boolean, ctx?: TutorialCtx) => {
  const [focused, setFocused] = useState(false);
  useFocusEffect(useCallback(() => { setFocused(true); return () => setFocused(false); }, []));
  const pending = useTutorial((s) => !!s.seen && !s.seen.includes(kind) && !s.kind);
  const ctxRef = useRef(ctx);
  useEffect(() => { ctxRef.current = ctx; });
  useEffect(() => {
    if (!focused || !ready || !pending) return;
    const t = setTimeout(() => useTutorial.getState().start(kind, ctxRef.current), 500);
    return () => clearTimeout(t);
  }, [focused, ready, pending, kind]);
};
