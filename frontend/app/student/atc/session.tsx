import React, { useEffect, useRef, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, TextInput, Platform, Alert, KeyboardAvoidingView, Keyboard, BackHandler } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useLocalSearchParams, Stack } from 'expo-router';
import { useAudioRecorder, RecordingPresets, setAudioModeAsync, createAudioPlayer, AudioPlayer } from 'expo-audio';
import { apiService } from '../../../src/utils/api';
import { useTutorialAutoStart, useTutorialStep } from '../../../src/tutorial/store';
import { tutorialRef } from '../../../src/tutorial/targets';
import ChartMap from '../../../src/components/ChartMap';
import { getPack, chartUri } from '../../../src/utils/atcPack';
import { routeTimes, routeAt, distAt } from '../../../src/utils/atcRoute';
import { preparePlan, newAgent, stepAgents, studentQueueCap, arrivalState, arrivalClear, pickArrival, legOf, planOf, rampFree as rampIsFree, runwayForStudent, runwayFreeForAI, landingForStudent, cumDist, Agent, TrafficEvent } from '../../../src/utils/atcTraffic';

const C = { bg: '#0A0E14', card: '#121823', border: '#1E2A3A', atc: '#2196F3', pilot: '#00BCD4', instr: '#FF9800', green: '#4CAF50', red: '#F44336', text: '#E8EEF5', dim: '#8A99AD', traffic: '#B39DDB' };

type Panel = 'map' | 'radio' | 'logs';
const STATUS_COLOR: Record<string, string> = { pending: '#8A99AD', active: '#2196F3', done: '#4CAF50', needs_correction: '#FF9800' };
const STATUS_ICON: Record<string, any> = { pending: 'ellipse-outline', active: 'radio-button-on', done: 'checkmark-circle', needs_correction: 'alert-circle' };
// Seconds between ambient transmissions by experience level
const HINT_AFTER_MS = 12000;
const BASE_SPEED = 2; // 1x on the speed button = 2x real time
const SPEEDS = [1, 2, 3];   // time acceleration; while anything is said on the radio the clock runs at 1x so map and voice stay in sync
const NUDGE_AFTER_MS = 25000; // ATC calls again if the pilot does not answer
const EXPECTS_REPLY = /(taxi|cleared|enter|contact|report|hold short|squawk|traffic|did you copy|say again|turn|follow|number|line up|runway)/i;
const ADVISORY_MAX = 2;

const sameFreq = (a?: string, b?: string) => !!a && !!b && Math.abs(parseFloat(a) - parseFloat(b)) < 0.0005;
const digitsOf = (f: string) => (f || '').replace(/\D/g, '').slice(0, 6);
const fmtDigits = (d: string) => (d.length <= 3 ? d : `${d.slice(0, 3)}.${d.slice(3)}`);
const rand = ([a, b]: [number, number]) => (a + Math.random() * (b - a)) * 1000;

export default function Session() {
  const { sessionId, scenarioId, icao } = useLocalSearchParams<{ sessionId: string; scenarioId: string; icao?: string }>();
  const isWeb = Platform.OS === 'web';
  const [session, setSession] = useState<any>(null);
  const [sc, setSc] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [panel, setPanel] = useState<Panel>('map');
  const [objectives, setObjectives] = useState<any[]>([]);
  const [transcript, setTranscript] = useState<any[]>([]);
  const [chatter, setChatter] = useState<any[]>([]);
  const [comActive, setComActive] = useState('');
  const [stbyDigits, setStbyDigits] = useState('');
  const [expectedFreq, setExpectedFreq] = useState('');
  const [expectedFacility, setExpectedFacility] = useState('');
  const [paused, setPaused] = useState(false);
  const [kbVisible, setKbVisible] = useState(false);
  const [xpdr, setXpdr] = useState('1200');
  const [message, setMessage] = useState('');
  const [sending, setSending] = useState(false);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const [textMode, setTextMode] = useState(true);
  const [finishing, setFinishing] = useState(false);
  const [tSec, setTSec] = useState(0);
  const [timeScale, setTimeScale] = useState(1);
  const [trail, setTrail] = useState<{ lat: number; lon: number }[]>([]);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [held, setHeld] = useState(false);
  const [layers, setLayers] = useState<any[]>([]);
  const [closeChart, setCloseChart] = useState<any>(null);
  const [busy, setBusy] = useState<{ until: number; text: string; kind: 'atc' | 'traffic' } | null>(null);
  const [warn, setWarn] = useState('');
  const [atisText, setAtisText] = useState('');
  const [cardMin, setCardMin] = useState(false);
  const [hint, setHint] = useState(false);
  const [showPhrase, setShowPhrase] = useState(false);
  const [trafficAc, setTrafficAc] = useState<Agent[]>([]);
  const freqToken = useRef(0);
  const pendingReply = useRef<null | (() => void)>(null);
  const [, setTick] = useState(0);

  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const playerRef = useRef<AudioPlayer | null>(null);
  const atisPlayer = useRef<AudioPlayer | null>(null);
  const atisCache = useRef<any>(null);
  const objRef = useRef<any[]>([]);
  objRef.current = objectives;
  const doneRef = useRef(false);
  const busyRef = useRef(busy); busyRef.current = busy;
  const sendingRef = useRef(false); sendingRef.current = sending || transcribing;
  const recRef = useRef(false); recRef.current = recording;
  const [commForced, setCommForced] = useState(false);
  const commGrace = useRef(0);   // an aircraft call is being prepared / waiting for a free frequency: stay at 1x
  // Radio traffic in progress (a clip playing, the student talking/waiting for a reply, an aircraft waiting for its call)
  const commActive = () => {
    const b = busyRef.current;
    return !!(Date.now() < commGrace.current || (b && b.until > Date.now()) || sendingRef.current || recRef.current || pendingReply.current || replyWaiting.current || agentsRef.current.some((a) => a.awaitCall));
  };
  const freqRef = useRef(comActive); freqRef.current = comActive;
  const pausedRef = useRef(false);
  // Departure runway sequencing shared by the student and the AI traffic
  const studentRwyRef = useRef(false);      // student cleared for takeoff and not yet airborne: the runway is theirs
  const studentClearedRef = useRef(false);  // a takeoff clearance for the student has been said on the radio
  const pendingClearRef = useRef(false);    // Tower told the student to hold short: it calls back when the runway is free
  const heldRef = useRef(false);
  // Student arriving to the same runway as the pattern traffic
  const studentOccRef = useRef(false);      // on short final / landing roll: an AI cleared for takeoff waits too
  const studentRemRef = useRef<number | null>(null);   // metres to touchdown while inbound (AI arrivals sequence behind)
  const landClearedRef = useRef(false);     // "cleared to land" has been said to the student
  const landedAtRef = useRef(0);
  const arrGeo = useRef<{ total: number; finalLen: number } | null>(null);
  // Nobody is keying the frequency (checked again after every network wait, so two transmissions never overlap)
  const replyWaiting = useRef(false);   // the controller's answer to the student is waiting for a free frequency
  const radioFree = () => {
    const b = busyRef.current;
    return !(pausedRef.current || replyWaiting.current || sendingRef.current || recRef.current || (b && b.until > Date.now()));
  };
  const lastAct = useRef(Date.now());
  const cumRef = useRef<number[]>([0]);

  // ---------- load
  useEffect(() => {
    (async () => {
      try {
        const [s, detail] = await Promise.all([apiService.atcTrainerGetSession(sessionId!), apiService.atcTrainerScenario(scenarioId!)]);
        setSession(s); setSc(detail);
        cumRef.current = routeTimes(detail.geo_route || []);
        setObjectives(s.objectives || []);
        setTranscript(s.transcript || []);
        setExpectedFreq(s.active_frequency); setExpectedFacility(s.active_facility);
        setComActive(s.tuned_frequency);
        setXpdr(s.transponder || '1200');
        setTextMode(!!s.text_mode || isWeb);
        setVoiceEnabled(!!detail.voice_enabled);
        const pack = await getPack(icao || detail.airport_icao);
        const uri = (c: any) => chartUri(detail.airport_icao, c, !!pack);
        setLayers((detail.charts || []).filter((c: any) => c.bounds && c.kind !== 'approach' && c.kind !== 'airport_diagram')
          .map((c: any) => ({ ...c, uri: uri(c) })));
        if (detail.close_chart) setCloseChart({ uri: uri(detail.close_chart), label: detail.close_chart.label, minZoom: detail.close_chart.min_zoom ?? 14, approx: !!detail.close_chart.approx, bounds: detail.close_chart.bounds });
      } catch { /* shown as empty */ }
      setLoading(false);
    })();
    if (!isWeb) setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true }).catch(() => {});
    return () => {
      try { playerRef.current?.remove(); } catch {}
      try { atisPlayer.current?.remove(); } catch {}
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId]);

  useEffect(() => {
    const show = Keyboard.addListener(Platform.OS === 'ios' ? 'keyboardWillShow' : 'keyboardDidShow', () => setKbVisible(true));
    const hide = Keyboard.addListener(Platform.OS === 'ios' ? 'keyboardWillHide' : 'keyboardDidHide', () => setKbVisible(false));
    return () => { show.remove(); hide.remove(); };
  }, []);

  // ---------- first-time guide: the session waits while it is being read
  const guideStep = useTutorialStep();
  const guideOpen = !!guideStep;
  useTutorialAutoStart('sim', !loading && !!sc && !!session, { guided: session?.mode === 'guided', ctaf: !!sc?.ctaf, voice: !isWeb && voiceEnabled });
  const guidePaused = useRef(false);
  useEffect(() => {
    if (guideOpen && !guidePaused.current) {
      if (!pausedRef.current) { guidePaused.current = true; pauseRadio(); setPaused(true); }
      setCardMin(false);
    } else if (!guideOpen && guidePaused.current) {
      guidePaused.current = false;
      setPanel('map');
      resumeRadio(); setPaused(false);
      lastAct.current = Date.now();
    }
  }, [guideOpen]);
  useEffect(() => {
    if (guideStep) setPanel(guideStep === 'sim-radio' ? 'radio' : 'map');
  }, [guideStep]);

  // ---------- clock + aircraft movement (frozen while paused)
  useEffect(() => {
    if (paused || !sc) return;
    const route = sc.geo_route || [];
    const id = setInterval(() => {
      const ts = commActive() ? 1 : timeScale;
      setCommForced(ts !== timeScale);
      if (!doneRef.current) setElapsedSec((t) => t + ts);
      setTSec((prev) => {
        const cum = cumRef.current;
        const objs = objRef.current;
        // A hold is released when its objective is done, a later objective has started, or the flight is complete
        const hold = doneRef.current ? null : (sc.route_holds || []).find((h: any) => {
          const idx = objs.findIndex((o) => o.id === h.until);
          if (idx < 0 || objs[idx].status === 'done') return false;
          return !objs.slice(idx + 1).some((o) => o.status !== 'pending');
        });
        let cap = hold ? cum[Math.min(hold.idx, cum.length - 1)] : cum[cum.length - 1];
        // On the shared taxi-out lane the student queues behind aircraft ahead (they already queue behind the student)
        const nOut = planRef.current?.out?.length;
        if (nOut && (/departure/.test(sc.id || '') || sc.ctaf) && prev < (cum[nOut - 1] ?? 0)) {
          const q = studentQueueCap(route, cum, prev, agentsRef.current);
          if (q !== null) cap = Math.min(cap, q);
        }
        setHeld(prev >= cap);
        if (prev >= cap) return prev;
        const next = Math.min(cap, prev + ts * BASE_SPEED);
        const g = routeAt(route, cum, next);
        setTrail((tr) => { const nt = [...tr, { lat: g.lat, lon: g.lon }]; return nt.length > 60 ? nt.slice(nt.length - 60) : nt; });
        return next;
      });
    }, 1000);
    return () => clearInterval(id);
  }, [sc, timeScale, paused]);

  // ---------- audio helpers
  const lastTrafficEnd = useRef(0);
  const typingRef = useRef(false); typingRef.current = message.trim().length > 0;
  const awaitRef = useRef<{ since: number; level: number; text: string } | null>(null);
  // A controller only chases an answer to a real instruction; "readback correct", "contact Tower when ready" or
  // "monitor ..." need no reply (the pilot acts on them later, often on another frequency)
  const NO_REPLY_NEEDED = /readback correct|when ready|monitor|good day|so long/i;
  const expectReply = (text: string) => {
    awaitRef.current = EXPECTS_REPLY.test(text) && !NO_REPLY_NEEDED.test(text) ? { since: Date.now(), level: 0, text } : null;
  };
  const stat = (event: string) => { apiService.atcTrainerStat(sessionId!, event).catch(() => {}); };
  const markBusy = useCallback((ms: number, text: string, kind: 'atc' | 'traffic') => {
    const until = Date.now() + Math.max(1500, ms);
    setBusy({ until, text, kind });
    setTimeout(() => setBusy((b) => (b && b.until === until ? null : b)), Math.max(1500, ms) + 50);
    lastAct.current = until;
    if (kind === 'traffic') lastTrafficEnd.current = until;
  }, []);

  const clipTimers = useRef<any[]>([]);
  const playClip = useCallback((b64: string | null) => {
    if (!b64 || isWeb) return;
    try {
      playerRef.current?.remove();
      const p = createAudioPlayer({ uri: `data:audio/mp3;base64,${b64}` });
      playerRef.current = p;
      p.play();
    } catch { /* ignore */ }
  }, [isWeb]);

  // Pause freezes the clip that is playing and resumes it from the same point (it is not cut or lost)
  const pausedClip = useRef<{ left: number; text: string; kind: 'atc' | 'traffic' } | null>(null);
  const pauseRadio = () => {
    pausedRef.current = true;
    const b = busyRef.current;
    if (b && b.until > Date.now() && playerRef.current) {
      pausedClip.current = { left: b.until - Date.now(), text: b.text, kind: b.kind };
      try { playerRef.current.pause(); } catch {}
      setBusy(null); busyRef.current = null;
    } else pausedClip.current = null;
    try { atisPlayer.current?.pause(); } catch {}
  };
  const resumeRadio = () => {
    pausedRef.current = false;
    const pc = pausedClip.current; pausedClip.current = null;
    if (pc && playerRef.current) {
      try { playerRef.current.play(); } catch {}
      markBusy(pc.left, pc.text, pc.kind);
    }
  };

  const stopClip = () => {
    pausedClip.current = null;
    clipTimers.current.forEach(clearTimeout); clipTimers.current = [];
    pendingReply.current = null; // a cancelled "standby" reply must never lock the radio
    replyWaiting.current = false;
    try { playerRef.current?.pause(); playerRef.current?.remove(); } catch {}
    playerRef.current = null;
  };

  // Changing frequency cuts whatever was playing on the previous one (ATIS, ATC reply, traffic)
  useEffect(() => {
    stopClip();
    setBusy(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [comActive]);

  // ---------- ATIS / ASOS loop while tuned
  const wxKey = sc?.wx_key || 'ATIS';
  const wxFreq = sc?.frequencies?.[wxKey];
  const onWx = sameFreq(comActive, wxFreq);
  useEffect(() => {
    const stop = () => { try { atisPlayer.current?.remove(); } catch {} atisPlayer.current = null; };
    if (!onWx || paused || !sessionId) { stop(); setAtisText(''); return; }
    let alive = true;
    (async () => {
      try {
        if (!atisCache.current) {
          const r = await apiService.atcTrainerAtis(sessionId!);
          atisCache.current = r;
          if (r.objectives) setObjectives(r.objectives);
        }
        if (!alive || !sameFreq(freqRef.current, wxFreq)) return;
        setAtisText(atisCache.current.text);
        stopClip();
        if (atisCache.current.audio_base64 && !isWeb) {
          const p = createAudioPlayer({ uri: `data:audio/mp3;base64,${atisCache.current.audio_base64}` });
          p.loop = true;
          atisPlayer.current = p;
          p.play();
        }
      } catch { /* ignore */ }
    })();
    return () => { alive = false; stop(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [onWx, paused, sessionId]);

  // ---------- ambient traffic on station frequencies
  const level = session?.traffic_level || 'low';
  const stationFreq = !!sc && !onWx && Object.entries(sc.frequencies || {}).some(([k, v]: any) => k !== wxKey && sameFreq(comActive, v));
  // ---------- ambient traffic: full-life aircraft; each phase is heard only on its own frequency
  const planRef = useRef<any>(null);
  const agentsRef = useRef<Agent[]>([]);
  const studentSRef = useRef<number | null>(null);
  useEffect(() => {
    if (!sessionId || level === 'none') return;
    apiService.atcTrainerTrafficPlan(sessionId).then((p) => { planRef.current = preparePlan(p); }).catch(() => {});
  }, [sessionId, level]);

  const trafficRetry = useRef<any[]>([]);
  useEffect(() => () => { trafficRetry.current.forEach(clearTimeout); }, []);
  const onTrafficEventRef = useRef<(ev: TrafficEvent, attempt?: number) => void>(() => {});

  const onTrafficEvent = useCallback(async (ev: TrafficEvent, attempt = 0) => {
    const freq = sc?.frequencies?.[ev.fac];
    // The aircraft waits for its takeoff clearance call; once the call is heard (or cannot be) it may roll
    const release = () => {
      if (ev.hold) agentsRef.current = agentsRef.current.map((a) => (a.id === ev.agent.id ? { ...a, awaitCall: false } : a));
    };
    // A position report that waited too long for a free frequency is dropped: the aircraft is no longer there
    // (the simulation runs at 3x, so ~12 s later "midfield" would be heard while it is already on final)
    const stale = () => !ev.hold && ev.idx !== undefined && ev.at !== undefined && Date.now() - ev.at > (ev.idx === 0 ? 30000 : 12000);
    if (stale()) return;
    // One-off calls (give way / resume / hold short): only while still true, and never long after the fact
    if (!ev.hold && ev.idx === undefined && ev.at !== undefined && Date.now() - ev.at > 20000) return;
    if (/^twr_(hold|cancel)/.test(ev.key)) {
      const cur = agentsRef.current.find((a) => a.id === ev.agent.id);
      if (!cur || cur.stage !== 'hold' || cur.fired.includes('hold:h')) return;   // it has been cleared (or left) meanwhile
    }
    // Calls the aircraft waits for: its first taxi call (stage 'out') and its takeoff clearance (stage 'hold').
    // When one cannot be said (frequency busy too long / runway no longer free) it is withdrawn and asked again
    // later: the aircraft never moves on a call nobody heard.
    const isTko = !!ev.hold && ev.agent.stage === 'hold';
    const withdraw = () => {
      const tag = isTko ? 'hold:h' : 'out:0';
      agentsRef.current = agentsRef.current.map((a) => (a.id === ev.agent.id
        ? { ...a, awaitCall: false, fired: a.fired.filter((f) => f !== tag) } : a));
    };
    const rwyOk = () => !planRef.current || runwayFreeForAI(agentsRef.current, planRef.current, ev.agent.id, studentRwyRef.current);
    if (isTko) {
      const cur = agentsRef.current.find((a) => a.id === ev.agent.id);
      if (!cur || cur.stage !== 'hold' || !cur.awaitCall) return;   // already withdrawn / superseded
      if (!rwyOk()) { withdraw(); return; }
    }
    commGrace.current = Math.max(commGrace.current, Date.now() + 5000);
    // Not tuned to that controller: the student simply cannot hear it (as in real life)
    if (!freq || !sameFreq(freqRef.current, freq)) { release(); return; }
    const b = busyRef.current;
    if (pausedRef.current) { trafficRetry.current.push(setTimeout(() => onTrafficEventRef.current(ev, attempt), 1500)); return; }
    // Tuned but the frequency is in use: wait for a gap like a real pilot/controller instead of dropping the call
    if (pendingReply.current || replyWaiting.current || sendingRef.current || recRef.current || (b && b.until > Date.now())) {
      if (attempt < 15) trafficRetry.current.push(setTimeout(() => onTrafficEventRef.current(ev, attempt + 1), 2000));
      else if (ev.hold) withdraw(); else release();
      return;
    }
    const token = freqToken.current;
    const c = planRef.current?.center;
    const dist = c ? Math.hypot((ev.agent.pos.lat - c.lat) * 60, (ev.agent.pos.lon - c.lon) * 60 * Math.cos((c.lat * Math.PI) / 180)) : 2;
    try {
      const refAg = ev.agent.ref ? agentsRef.current.find((o) => o.cs === ev.agent.ref && (o.stage === 'arr' || o.stage === 'loop')) : undefined;
      const r = await apiService.atcTrainerRadioClip(sessionId!, { key: ev.key, cs: ev.agent.cs, give_way: !!ev.giveWay, dist_nm: dist,
        flavor: ev.agent.flavor, ref_type: refAg?.type, ref_leg: refAg && planRef.current ? legOf(refAg, planRef.current) : undefined,
        cross: level === 'high' && Math.random() < 0.06 });
      const b2 = busyRef.current;
      if (token !== freqToken.current) { release(); return; }
      if (stale()) return;
      if (pausedRef.current || replyWaiting.current || sendingRef.current || recRef.current || (b2 && b2.until > Date.now())) {
        if (attempt < 15) trafficRetry.current.push(setTimeout(() => onTrafficEventRef.current(ev, attempt + 1), 2000));
        else if (ev.hold) withdraw(); else release();
        return;
      }
      if (isTko) {
        const cur = agentsRef.current.find((a) => a.id === ev.agent.id);
        if (!cur || cur.stage !== 'hold' || !cur.awaitCall) return;
        if (!rwyOk()) { withdraw(); return; }
      }
      playClip(r.audio_base64);
      markBusy(r.duration_ms, r.lines.map((l: any) => l.text).join('  ·  '), 'traffic');
      const now = Date.now();
      agentsRef.current = agentsRef.current.map((a) => (a.id === ev.agent.id
        ? { ...a, hotFrom: now, hotUntil: now + r.duration_ms, awaitCall: false, holdUntil: a.stage === 'hold' || a.stage === 'out' ? now + r.duration_ms + 1500 : a.holdUntil } : a));
      setChatter((cc) => [...cc, ...r.lines.map((l: any) => ({ role: 'traffic', who: l.who, text: l.text, facility: r.facility }))].slice(-30));
    } catch { release(); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sc, sessionId, level]);
  onTrafficEventRef.current = onTrafficEvent;

  useEffect(() => {
    if (!sc || paused || level === 'none') return;
    const maxN = ({ low: 2, medium: 3, high: 6 } as any)[level] || 2;
    const gap: [number, number] = ({ low: [90, 120], medium: [45, 60], high: [15, 25] } as any)[level] || [90, 120];
    let lastFlavor = '';
    let lastArrSector: number | null = null;
    let lastArrFlavor = '';
    const pick = (plan: any, kind: string) => {
      const opts = Object.keys(plan.events).filter((k) => k.startsWith(kind + ':') && k !== lastFlavor
        && !(kind === 'arr' && k === 'arr:follow' && !followLeader(plan)));
      const k = opts[Math.floor(Math.random() * opts.length)] || `${kind}:std`;
      lastFlavor = k;
      return k.split(':')[1];
    };
    // Aircraft an arrival can be sequenced behind: inbound on the standard entry, past the pattern entry, still airborne
    const followLeader = (plan: any) => agentsRef.current.filter((o) => o.stage === 'arr' && planOf(plan, o) === plan && o.s > 4000
      && plan.d.arr[plan.td] - o.s > 800 && plan.d.arr[plan.td] - o.s < 14000)
      .sort((x, y) => y.s - x.s)[0];
    let nextSpawn = Date.now() + 15000;
    let nextKind: 'dep' | 'arr' | 'ovf' = 'arr';
    const id = setInterval(() => {
      const plan = planRef.current;
      if (!plan) return;
      const now = Date.now();
      const used = new Set(agentsRef.current.map((a) => a.cs));
      const free = plan.fleet.filter((f: any) => !used.has(f.cs));
      // First aircraft: one already taxiing ahead of the student
      if (!agentsRef.current.length && free.length && !(planRef.current as any).seeded) {
        (planRef.current as any).seeded = true;
        // Situations already in progress when the session starts
        const seeds = [newAgent(plan, 'dep', free[0], plan.d.out[plan.d.out.length - 1] * 0.45, true, pick(plan, 'dep'))];
        if (level !== 'low' && free[1]) {
          // already inbound when the session starts, from any direction (not always the standard entry)
          const sp = pickArrival(plan, null, '', (f) => f !== 'follow');
          const fl = sp?.flavor || 'full';
          const P = planOf(plan, { kind: 'arr', flavor: fl });
          const total = P.d.arr[P.d.arr.length - 1];
          if (sp) { lastArrSector = sp.sector; lastArrFlavor = fl; }
          seeds.push(newAgent(plan, 'arr', free[1], Math.min(total * 0.3, (P.d.arr[1] ?? total) * 0.7), true, fl));
        }
        if (level === 'high' && free[2]) seeds.push(newAgent(plan, 'ovf', free[2], 0, false, pick(plan, 'ovf')));
        agentsRef.current = seeds;
      } else if (now >= nextSpawn && agentsRef.current.length < maxN && free.length) {
        const ss = studentSRef.current;
        // A student parked at the ramp doesn't stop departures: they leave from further along the ramp
        // ...but only while the student is still on the ATIS: once they are about to ask for taxi, a new aircraft
        // appearing ahead of them would block their taxi route (they would have to wait for it)
        const atisDone = objRef.current.some((o) => /atis/i.test(o.id) && o.status === 'done') || objRef.current.some((o) => o.id === 'taxi_request' && o.status !== 'pending');
        const rampFree = rampIsFree(agentsRef.current, plan) && (ss === null || (ss < 5 && !atisDone) || ss > 90);
        const depStart = ss !== null && ss < 5 ? 100 : 0;
        // Arrival entry/flavour first: it needs to fit behind everything already inbound (different entries have different lengths)
        // Inbound traffic comes from a different direction each time; if that entry does not fit in the sequence,
        // another one is tried (any direction) before giving up
        let arrFl: string = 'full';
        let arrSec: number | null = null;
        const arrFree = (() => {
          if (agentsRef.current.some((a) => a.stage === 'arr' && a.s < 4000)) return false;
          const sp = pickArrival(plan, lastArrSector, lastArrFlavor, (f) => (f !== 'follow' || !!followLeader(plan))
            && arrivalClear(agentsRef.current, plan, f, studentRemRef.current));
          if (!sp) return false;
          arrFl = sp.flavor; arrSec = sp.sector;
          return true;
        })();
        const ovfOk = level !== 'low' && !agentsRef.current.some((a) => a.kind === 'ovf');
        const kind = nextKind === 'ovf' && ovfOk ? 'ovf' : nextKind === 'dep' && rampFree ? 'dep' : arrFree ? 'arr' : rampFree ? 'dep' : null;
        if (kind) {
          const na = newAgent(plan, kind, free[Math.floor(Math.random() * free.length)], kind === 'dep' ? depStart : 0, false, kind === 'arr' ? arrFl : pick(plan, kind));
          if (kind === 'arr' && arrFl === 'follow') na.ref = followLeader(plan)?.cs;
          if (kind === 'arr') { lastArrSector = arrSec; lastArrFlavor = arrFl; }
          agentsRef.current = [...agentsRef.current, na];
          nextKind = kind === 'dep' ? 'arr' : kind === 'arr' ? (Math.random() < 0.3 ? 'ovf' : 'dep') : 'dep';
        }
        nextSpawn = now + rand(gap);
      }
      // A student still parked at the ramp does not block the taxiway (only once moving)
      const sS = studentSRef.current !== null && studentSRef.current < 5 ? null : studentSRef.current;
      const r = stepAgents(agentsRef.current, plan, BASE_SPEED * (commActive() ? 1 : timeScale), now, sS, studentRwyRef.current,
        studentOccRef.current, studentRemRef.current, /departure/.test(sc.id || '') && pendingClearRef.current && heldRef.current);
      agentsRef.current = r.agents;
      r.events.forEach((e) => onTrafficEvent(e));
      setTrafficAc(r.agents);
    }, 1000);
    return () => clearInterval(id);
  }, [sc, paused, level, timeScale, onTrafficEvent]);

  // Student's position on the shared taxi-out lane (traffic behind queues behind the student)
  {
    const nOut = planRef.current?.out?.length;
    const onLane = !!sc && !!nOut && (/departure/.test(sc.id || '') || sc.ctaf) && tSec <= (cumRef.current[nOut - 1] ?? 0);
    studentSRef.current = onLane ? distAt(sc.geo_route, cumRef.current, tSec) : null;
    heldRef.current = held;
    // Student departure: once cleared for takeoff the runway is theirs until airborne (AI traffic waits)
    const depScn = !!sc && !sc.ctaf && /departure/.test(sc.id || '');
    const own = depScn ? routeAt(sc.geo_route || [], cumRef.current, tSec) : null;
    const airborne = !!own && own.alt > (sc?.airport?.field_elev_ft || 0) + 100;
    const tkoDone = objectives.some((o) => o.id === 'takeoff' && o.status === 'done');
    studentRwyRef.current = depScn && !airborne && (studentClearedRef.current || tkoDone);
    studentOccRef.current = studentRwyRef.current;
    studentRemRef.current = null;
    // Student arrival: inbound to the same runway as the pattern traffic
    const arrScn = !!sc && !sc.ctaf && /arrival/.test(sc.id || '');
    if (arrScn && (sc.geo_route || []).length > 1) {
      if (!arrGeo.current) {
        const cd = cumDist(sc.geo_route);
        arrGeo.current = { total: cd[cd.length - 1], finalLen: cd[cd.length - 1] - cd[cd.length - 2] };
      }
      const cum = cumRef.current;
      const landed = tSec >= (cum[cum.length - 1] ?? 0);
      if (landed && !landedAtRef.current) landedAtRef.current = Date.now();
      const rem = arrGeo.current.total - distAt(sc.geo_route, cum, tSec);
      const rollOut = landed && Date.now() - landedAtRef.current < 30000;   // landing roll / vacating the runway
      studentRemRef.current = landed ? null : rem;
      studentRwyRef.current = landed ? rollOut : rem < arrGeo.current.finalLen + 5000;   // no AI takeoff clearance from ~base on
      studentOccRef.current = landed ? rollOut : rem < 1200;
    }
  }


  // ---------- inactivity suggestion (guided mode, pilot's turn)
  const activeObj = objectives.find((o) => o.status === 'active' || o.status === 'needs_correction');
  const hintUsed = useRef<Set<string>>(new Set());
  const stepKey = `${activeObj?.id}:${activeObj?.status}`;
  const panelRef = useRef(panel); panelRef.current = panel;
  useEffect(() => { lastAct.current = Date.now(); setHint(false); setShowPhrase(false); }, [stepKey]);
  useEffect(() => {
    if (session?.mode !== 'guided') return;
    const id = setInterval(() => {
      const b = busyRef.current;
      const myTurn = !paused && !doneRef.current && !sendingRef.current && !recRef.current && !(b && b.until > Date.now())
        && !!activeObj?.say;
      if (hintUsed.current.has(stepKey)) return; // shown once per step
      if (!myTurn || panelRef.current !== 'map') { lastAct.current = Date.now(); return; }
      if (Date.now() - lastAct.current > HINT_AFTER_MS) { hintUsed.current.add(stepKey); setHint(true); stat('hint_shown'); }
    }, 1000);
    return () => clearInterval(id);
  }, [session?.mode, paused, activeObj?.say, stepKey]);

  // ---------- traffic advisories from Tower / Approach (max 2 per session)
  const advCount = useRef(0);
  const lastAdv = useRef(0);
  const trafficRef = useRef<any[]>([]); trafficRef.current = trafficAc;
  const tSecRef = useRef(0); tSecRef.current = tSec;
  useEffect(() => {
    if (!sc || sc.ctaf || level === 'none' || paused || !sessionId) return;
    const id = setInterval(async () => {
      const b = busyRef.current;
      if (advCount.current >= ADVISORY_MAX || Date.now() - lastAdv.current < 40000 || awaitRef.current) return;
      if (!/tower|approach|departure/i.test(expectedFacility) || !sameFreq(freqRef.current, expectedFreq)) return;
      if (sendingRef.current || recRef.current || (b && b.until > Date.now())) return;
      const own = routeAt(sc.geo_route || [], cumRef.current, tSecRef.current);
      const field = sc.airport?.field_elev_ft || 0;
      // Traffic advisories are for an airborne pilot: never while taxiing or holding short
      if (own.alt < field + 300) return;
      const nm = (q: any) => Math.hypot((q.lat - own.lat) * 60, (q.lon - own.lon) * 60 * Math.cos((own.lat * Math.PI) / 180));
      const cand = trafficRef.current.map((a) => ({ a, q: a.pos }))
        .find(({ q }) => q.alt > field + 300 && nm(q) > 0.5 && nm(q) < 6);
      if (!cand) return;
      lastAdv.current = Date.now(); advCount.current += 1;
      const tok = freqToken.current;
      try {
        const r = await apiService.atcTrainerAdvisory(sessionId!, { own: { lat: own.lat, lon: own.lon, hdg: own.hdg, alt: own.alt },
          target: { cs: cand.a.cs, type: cand.a.type, lat: cand.q.lat, lon: cand.q.lon, hdg: cand.q.hdg, alt: cand.q.alt } });
        if (tok !== freqToken.current || !sameFreq(freqRef.current, expectedFreq)) return;
        if (!radioFree()) { lastAdv.current = 0; advCount.current = Math.max(0, advCount.current - 1); return; }   // someone keyed meanwhile: try again later
        playClip(r.audio_base64);
        markBusy(r.duration_ms, r.atc, 'atc');
        expectReply(r.atc);
        agentsRef.current = agentsRef.current.map((a) => (a.cs === r.cs ? { ...a, blinkUntil: Date.now() + 6000 } : a));
        setTranscript((t) => [...t, { role: 'atc', text: r.atc, facility: r.facility }]);
      } catch { /* ignore */ }
    }, 5000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sc, level, paused, sessionId, expectedFacility, expectedFreq]);

  // ---------- Tower calls the student back with the takeoff clearance once the runway is really free
  useEffect(() => {
    if (!sc || sc.ctaf || paused || !sessionId || !/departure/.test(sc.id || '')) return;
    let freeSince = 0;
    let asking = false;
    const id = setInterval(async () => {
      if (!pendingClearRef.current || asking || doneRef.current) { freeSince = 0; return; }
      const plan = planRef.current;
      const rw = plan ? runwayForStudent(agentsRef.current, plan, studentSRef.current) : { available: true, why: '' };
      // At the hold line (nobody ahead) and the runway free for a few seconds
      if (!rw.available || !heldRef.current || !/tower/i.test(expectedFacility)) { freeSince = 0; return; }
      if (!freeSince) freeSince = Date.now();
      if (Date.now() - freeSince < 4000) return;
      if (!radioFree() || pendingReply.current || typingRef.current || !sameFreq(freqRef.current, expectedFreq)) return;
      asking = true;
      const tok = freqToken.current;
      try {
        const r = await apiService.atcTrainerClearance(sessionId!, 'takeoff');
        if (!r?.atc) { pendingClearRef.current = false; return; }
        const rw2 = planRef.current ? runwayForStudent(agentsRef.current, planRef.current, studentSRef.current) : { available: true };
        if (tok !== freqToken.current || !rw2.available || !radioFree()) return;   // try again on a later tick
        await apiService.atcTrainerClearanceSaid(sessionId!, r.atc, 'takeoff').catch(() => {});
        pendingClearRef.current = false;
        studentClearedRef.current = true; studentRwyRef.current = true;
        playClip(r.audio_base64);
        markBusy(r.duration_ms, r.atc, 'atc');
        expectReply(r.atc);
        setTranscript((t) => [...t, { role: 'atc', text: r.atc, facility: r.facility }]);
      } catch { /* try again later */ } finally { asking = false; }
    }, 1000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sc, paused, sessionId, expectedFacility, expectedFreq]);

  // ---------- Arrival: Tower clears the student to land once nobody is ahead of them (after "number two, follow ..."),
  // or by the turn to final at the latest if the student never reported (never only once they are on the runway)
  useEffect(() => {
    if (!sc || sc.ctaf || paused || !sessionId || !/arrival/.test(sc.id || '')) return;
    let freeSince = 0;
    let asking = false;
    const id = setInterval(async () => {
      const rem = studentRemRef.current;
      const geo = arrGeo.current;
      if (landClearedRef.current || asking || doneRef.current || rem === null || !geo) { freeSince = 0; return; }
      const called = objRef.current.some((o) => o.id === 'initial_call' && o.status === 'done');
      const due = pendingClearRef.current || rem < geo.finalLen + 1500;
      if (!called || !due || !/tower/i.test(expectedFacility) || rem < 300) { freeSince = 0; return; }
      const plan = planRef.current;
      const lf = plan ? landingForStudent(agentsRef.current, plan, rem) : { available: true, why: '' };
      if (!lf.available) { freeSince = 0; return; }
      if (!freeSince) freeSince = Date.now();
      if (Date.now() - freeSince < 2000) return;
      if (!radioFree() || pendingReply.current || typingRef.current || !sameFreq(freqRef.current, expectedFreq)) return;
      asking = true;
      const tok = freqToken.current;
      try {
        const r = await apiService.atcTrainerClearance(sessionId!, 'land');
        if (!r?.atc) { landClearedRef.current = true; return; }
        if (tok !== freqToken.current || !radioFree() || landClearedRef.current) return;
        await apiService.atcTrainerClearanceSaid(sessionId!, r.atc, 'land').catch(() => {});
        pendingClearRef.current = false;
        landClearedRef.current = true;
        playClip(r.audio_base64);
        markBusy(r.duration_ms, r.atc, 'atc');
        expectReply(r.atc);
        setTranscript((t) => [...t, { role: 'atc', text: r.atc, facility: r.facility }]);
      } catch { /* try again later */ } finally { asking = false; }
    }, 1000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sc, paused, sessionId, expectedFacility, expectedFreq]);

  // ---------- ATC calls again when the pilot does not answer
  useEffect(() => {
    if (!sc || sc.ctaf || paused || !sessionId) return;
    const id = setInterval(async () => {
      const w = awaitRef.current;
      const b = busyRef.current;
      if (!w || pendingReply.current || doneRef.current || sendingRef.current || recRef.current || typingRef.current || (b && b.until > Date.now())) return;
      const trafficSpoke = lastTrafficEnd.current > w.since && Date.now() > lastTrafficEnd.current;
      if (!(trafficSpoke || Date.now() - w.since > NUDGE_AFTER_MS)) return;
      const level = w.level + 1;
      const mine = level >= 2 ? null : { since: Date.now() + 60000, level, text: w.text };
      awaitRef.current = mine;
      const tok = freqToken.current;
      try {
        const r = await apiService.atcTrainerNudge(sessionId!, level, w.text);
        if (tok !== freqToken.current || !sameFreq(freqRef.current, expectedFreq)) return;
        // the pilot or another aircraft is transmitting: call again later, unless the pilot has answered meanwhile
        if (!radioFree()) { if (awaitRef.current === mine && !sendingRef.current && !recRef.current) awaitRef.current = w; return; }
        if (awaitRef.current !== mine) return;   // the pilot answered while this was being prepared
        playClip(r.audio_base64);
        markBusy(r.duration_ms, r.atc, 'atc');
        if (awaitRef.current) awaitRef.current.since = Date.now() + (r.duration_ms || 2000);
        setTranscript((t) => [...t, { role: 'atc', text: r.atc, facility: r.facility }]);
      } catch { /* ignore */ }
    }, 2000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sc, paused, sessionId, expectedFreq]);

  // Android back button asks before leaving the session
  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => { confirmExitRef.current(); return true; });
    return () => sub.remove();
  }, []);
  const confirmExitRef = useRef<() => void>(() => {});

  // ---------- transmissions
  const promptFinishReady = () => {
    if (Platform.OS === 'web') {
      if (window.confirm('Vuelo completado. ¿Ver tu evaluación?')) doFinish();
      return;
    }
    Alert.alert('Vuelo completado', 'Has completado los objetivos. ¿Ver tu evaluación?', [
      { text: 'Seguir', style: 'cancel' },
      { text: 'Ver debrief', onPress: doFinish },
    ]);
  };

  const frequencyBusy = () => {
    const b = busyRef.current;
    if (b && b.until > Date.now()) {
      setWarn('Frecuencia ocupada — espera a que termine la transmisión');
      stat('busy_tx');
      setTimeout(() => setWarn(''), 2800);
      return true;
    }
    return false;
  };

  // What the simulated aircraft are doing right now, so the controller never clears the student into a conflict
  const trafficSummary = () => {
    const plan: any = planRef.current;
    const liftS = plan?.d?.dep?.[Math.min(2, (plan?.d?.dep?.length || 1) - 1)] ?? 0;
    return agentsRef.current.map((a) => {
      let state = '';
      if (a.stage === 'arr') state = plan?.d?.arr ? arrivalState(a, plan) : 'inbound in the traffic pattern';
      else if (a.stage === 'loop') state = 'in the traffic pattern';
      else if (a.stage === 'dep') state = a.s < liftS ? 'rolling for takeoff on the runway' : 'departing, already airborne';
      else if (a.stage === 'hold') state = studentSRef.current !== null
        ? 'holding short of the runway AHEAD of the pilot: number one for departure, the pilot is number two - RUNWAY NOT AVAILABLE for the pilot until it has departed'
        : 'holding short of the runway';
      else if (a.stage === 'out') state = studentSRef.current !== null && a.s > studentSRef.current
        ? 'on the taxiway AHEAD of the pilot, taxiing to the same runway: the pilot must follow it (say "follow the <type> ahead" in the taxi clearance, or "hold position" until it moves)'
        : 'taxiing out to the runway';
      else if (a.stage === 'in') state = 'taxiing in from the runway';
      else if (a.stage === 'ovf') state = 'overflying the area';
      return { cs: a.cs, type: a.type, state };
    }).filter((x) => x.state).slice(0, 8);
  };

  const transmit = async (text: string, isText: boolean) => {
    if (!text.trim()) return;
    if (pendingReply.current) {
      // After "standby" the pilot waits for the controller to call back
      if (frequencyBusy()) return;
      setMessage(''); Keyboard.dismiss();
      if (session?.mode === 'guided') {
        setTranscript((t) => [...t, { role: 'pilot', text: text.trim() }, { role: 'instructor',
          text: 'El ATC te dijo "standby": no se responde ni se repite la llamada. Espera en silencio a que el controlador vuelva a llamarte.' }]);
      }
      markBusy(Math.min(6000, 1200 + text.split(' ').length * 350), text.trim(), 'atc');
      return;
    }
    if (frequencyBusy()) return;
    setSending(true); setHint(false); setShowPhrase(false);
    lastAct.current = Date.now();
    awaitRef.current = null;
    try {
      const g = routeAt(sc.geo_route || [], cumRef.current, tSec);
      const depScn = !sc.ctaf && /departure/.test(sc.id || '');
      const arrScn = !sc.ctaf && /arrival/.test(sc.id || '');
      const runway = !planRef.current || level === 'none' ? undefined
        : depScn && !studentRwyRef.current ? runwayForStudent(agentsRef.current, planRef.current, studentSRef.current)
        : arrScn && !landClearedRef.current && studentRemRef.current !== null ? landingForStudent(agentsRef.current, planRef.current, studentRemRef.current)
        : undefined;
      const r = await apiService.atcTrainerTransmit(sessionId!, { message: text.trim(), frequency: comActive, is_text: isText, position: g.label, traffic: trafficSummary(), runway });
      if (typeof r.pending_clearance === 'boolean') pendingClearRef.current = r.pending_clearance;
      if (r.atc && /cleared for take ?off/i.test(r.atc)) { studentClearedRef.current = true; pendingClearRef.current = false; }
      if (r.atc && /cleared to land|cleared for the option|cleared touch and go/i.test(r.atc)) { landClearedRef.current = true; pendingClearRef.current = false; }
      const s = await apiService.atcTrainerGetSession(sessionId!);
      const held = r.standby && r.atc ? r.atc : null;
      setTranscript((s.transcript || []).filter((m: any) => !(held && m.role === 'atc' && m.text === held)));
      setObjectives(r.objectives || s.objectives || []);
      setExpectedFreq(s.active_frequency); setExpectedFacility(s.active_facility);
      if (!r.no_response && r.atc) {
        const tok = freqToken.current;
        const speakReply = () => {
          if (tok !== freqToken.current) { pendingReply.current = null; replyWaiting.current = false; return; }
          const bb = busyRef.current;
          // Never key over the student or anyone else: try again shortly (nobody else keys in the meantime)
          if (pausedRef.current || sendingRef.current || recRef.current || (bb && bb.until > Date.now())) {
            replyWaiting.current = true;
            clipTimers.current.push(setTimeout(speakReply, 1500)); return;
          }
          replyWaiting.current = false;
          pendingReply.current = null;
          if (r.standby) setTranscript((t) => [...t, { role: 'atc', text: r.atc, facility: r.facility }]);
          playClip(r.audio_base64);
          markBusy(r.duration_ms || 3000, r.atc, 'atc');
          if (!r.wrong_station) expectReply(r.atc);
        };
        if (r.standby && !pausedRef.current) {
          // Busy controller: "standby" now, the actual reply a few seconds later
          playClip(r.standby.audio_base64);
          markBusy(r.standby.duration_ms || 1800, r.standby.text, 'atc');
          pendingReply.current = speakReply;
          clipTimers.current.push(setTimeout(speakReply, (r.standby.duration_ms || 1800) + r.standby.delay_ms));
        } else speakReply();
      }
      if (s.complete) { doneRef.current = true; promptFinishReady(); }
      setMessage('');
      Keyboard.dismiss();
    } catch {
      Alert.alert('Error', 'No se pudo enviar la transmisión.');
    } finally {
      setSending(false);
      lastAct.current = Math.max(lastAct.current, Date.now());
    }
  };

  const onPTT = async () => {
    if (textMode || isWeb || !voiceEnabled) return;
    if (!recording) {
      if (frequencyBusy()) return;
      try {
        await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
        await recorder.prepareToRecordAsync();
        recorder.record();
        awaitRef.current = null;   // the pilot is answering: no 'did you copy?'
        setRecording(true);
      } catch { Alert.alert('Micrófono', 'No se pudo iniciar la grabación.'); }
    } else {
      try {
        setRecording(false);
        await recorder.stop();
        await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true }).catch(() => {});
        const uri = recorder.uri;
        if (!uri) return;
        setTranscribing(true);
        const res = await apiService.atcTrainerStt(uri);
        setTranscribing(false);
        if (res?.text) await transmit(res.text, false);
      } catch {
        setTranscribing(false);
        Alert.alert('Voz', 'No se pudo transcribir. Intenta de nuevo o usa texto.');
      }
    }
  };

  const swapFreq = () => {
    if (stbyDigits.length !== 6) {
      setWarn('Escribe los 6 dígitos de la frecuencia en STANDBY');
      setTimeout(() => setWarn(''), 2500);
      return;
    }
    // Cut everything on the old frequency in the same instant (ATIS loop, replies, standby follow-ups, traffic)
    freqToken.current += 1;
    awaitRef.current = null;   // whatever the previous controller was waiting for is not chased by the new one
    try { atisPlayer.current?.pause(); atisPlayer.current?.remove(); } catch {}
    atisPlayer.current = null;
    stopClip();
    setBusy(null); busyRef.current = null;
    const prev = comActive;
    setComActive(fmtDigits(stbyDigits));
    setStbyDigits(digitsOf(prev));
    apiService.atcTrainerTune(sessionId!, fmtDigits(stbyDigits)).catch(() => {});
  };

  const doFinish = async () => {
    setFinishing(true);
    try {
      const r = await apiService.atcTrainerFinish(sessionId!);
      if (r.debrief_status === 'unavailable') {
        setFinishing(false);
        if (Platform.OS === 'web') {
          window.alert(r.message || 'Evaluación no disponible por ahora. Puedes reintentar.');
          router.replace('/student/atc');
          return;
        }
        Alert.alert('Evaluación', r.message || 'No disponible por ahora. Puedes reintentar.', [
          { text: 'OK', onPress: () => router.replace('/student/atc') },
        ]);
      } else {
        router.replace({ pathname: '/student/atc/debrief', params: { attemptId: r.attempt_id } });
      }
    } catch {
      if (Platform.OS === 'web') window.alert('No se pudo generar la evaluación.');
      else Alert.alert('Error', 'No se pudo generar la evaluación.');
      setFinishing(false);
    }
  };

  const confirmExit = () => {
    if (Platform.OS === 'web') {
      // Alert buttons do nothing on web: OK = evaluate, Cancel = ask about leaving without saving
      if (window.confirm('¿Terminar el vuelo y ver tu evaluación?')) doFinish();
      else if (window.confirm('¿Salir sin guardar? El vuelo no contará como completado.')) router.replace('/student/atc');
      return;
    }
    Alert.alert('Salir', 'Si sales ahora el vuelo no contará como completado.', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Terminar y evaluar', onPress: doFinish },
      { text: 'Salir sin guardar', style: 'destructive', onPress: () => router.replace('/student/atc') },
    ]);
  };

  confirmExitRef.current = confirmExit;
  if (loading || !sc) return <SafeAreaView style={styles.container}><ActivityIndicator color={C.atc} style={{ marginTop: 60 }} /></SafeAreaView>;

  const route = sc.geo_route || [];
  const g = routeAt(route, cumRef.current, tSec);
  const spd = held ? 0 : g.spd;
  const nowMs = Date.now();
  const trafficLL = trafficAc.map((a) => {
    const blink = nowMs < (a.blinkUntil || 0) && Math.floor(nowMs / 500) % 2 === 0;
    return { lat: a.pos.lat, lon: a.pos.lon, hdg: a.pos.hdg, label: a.cs, hot: blink || (nowMs >= a.hotFrom && nowMs < a.hotUntil) };
  });
  const mmss = `${String(Math.floor(elapsedSec / 60)).padStart(2, '0')}:${String(elapsedSec % 60).padStart(2, '0')}`;
  const atisStep = activeObj?.id === 'atis';
  const targetFreq = atisStep ? wxFreq : expectedFreq;
  const targetName = atisStep ? wxKey : expectedFacility;
  const freqOk = sameFreq(comActive, targetFreq);
  const canVoice = !isWeb && voiceEnabled;
  const isBusy = !!busy && busy.until > Date.now();
  const guided = session?.mode === 'guided';
  const stepIdx = Math.max(0, objectives.findIndex((o) => o.id === activeObj?.id));
  const switchPanel = (p: Panel) => { Keyboard.dismiss(); setPanel(p); };
  const toVoice = () => { Keyboard.dismiss(); setTextMode(false); };
  const toText = () => setTextMode(true);
  const logs = [...transcript, ...chatter.map((c) => ({ ...c }))];

  return (
    <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
      {/* No swipe-back during the session: dragging the map must never leave it */}
      <Stack.Screen options={{ gestureEnabled: false, fullScreenGestureEnabled: false }} />
      {/* Top bar */}
      <View style={styles.topBar}>
        <TouchableOpacity testID="atc-close-btn" onPress={confirmExit} style={styles.iconBtn} accessibilityLabel="Salir"><Ionicons name="close" size={22} color={C.text} /></TouchableOpacity>
        <Text style={styles.topTitle} numberOfLines={1}>{session?.callsign} · {sc.airport_icao}</Text>
        <TouchableOpacity testID="atc-pause-btn" onPress={() => { if (!paused) pauseRadio(); else resumeRadio(); setPaused((v) => !v); }} style={[styles.pauseBtn, paused && styles.pauseBtnOn]}
          accessibilityLabel={paused ? 'Reanudar' : 'Pausa'}>
          <Ionicons name={paused ? 'play' : 'pause'} size={16} color="#fff" />
          <Text style={styles.pauseText}>{paused ? 'Reanudar' : 'Pausa'}</Text>
        </TouchableOpacity>
        <TouchableOpacity testID="atc-finish-btn" onPress={doFinish} style={styles.finishBtn} disabled={finishing}>
          {finishing ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.finishText}>Terminar</Text>}
        </TouchableOpacity>
      </View>

      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : 'height'}>
      {/* HUD */}
      <View style={styles.hud}>
        <TouchableOpacity style={styles.hudItem} onPress={() => setTimeScale((t) => SPEEDS[(SPEEDS.indexOf(t) + 1) % SPEEDS.length])}>
          <Text style={styles.hudLabel}>T ·{commForced ? 1 : timeScale}x</Text><Text testID="atc-hud-time" style={[styles.hudValue, paused && { color: C.instr }]}>{paused ? 'PAUSA' : mmss}</Text>
        </TouchableOpacity>
        <Hud label="GS" value={`${spd}`} />
        <Hud label="ALT" value={`${g.alt}`} />
        <Hud label="HDG" value={`${String(g.hdg).padStart(3, '0')}°`} />
        <View style={styles.hudItem}>
          <Text style={[styles.hudLabel, isBusy && { color: C.red }]}>{isBusy ? 'OCUPADA' : 'FREQ'}</Text>
          <Text testID="atc-hud-freq" style={[styles.hudValue, isBusy && { color: C.red }]}>{comActive}</Text>
        </View>
      </View>

      {/* Step-by-step instruction card (guided) */}
      {guided && activeObj && (cardMin ? (
        <TouchableOpacity testID="atc-step-open" style={styles.stepPill} onPress={() => setCardMin(false)}>
          <Ionicons name="list" size={14} color={C.atc} />
          <Text style={styles.stepPillText}>Paso {stepIdx + 1}/{objectives.length} · ver instrucción</Text>
        </TouchableOpacity>
      ) : (
        <View ref={tutorialRef('sim-step')} collapsable={false} testID="atc-step-card" style={styles.stepCard}>
          <View style={styles.stepNum}><Text style={styles.stepNumText}>{stepIdx + 1}</Text></View>
          <View style={{ flex: 1 }}>
            <Text style={styles.stepTitle} numberOfLines={1}>{activeObj.title}{activeObj.status === 'needs_correction' ? ' · corrige' : ''}</Text>
            <Text testID="atc-step-text" style={styles.stepText} numberOfLines={3}>{activeObj.instruction || activeObj.detail}</Text>
          </View>
          <TouchableOpacity testID="atc-step-min" style={styles.stepMin} onPress={() => setCardMin(true)} accessibilityLabel="Minimizar instrucción">
            <Ionicons name="chevron-up" size={18} color={C.dim} />
          </TouchableOpacity>
        </View>
      ))}

      <View style={{ flex: 1 }}>
        {/* Map stays mounted (hidden) on other tabs so zoom/pan are preserved */}
        <View ref={tutorialRef('sim-map')} collapsable={false} style={[styles.mapWrap, panel !== 'map' && { display: 'none' }]}>
          <ChartMap
            layers={layers}
            aircraft={{ lat: g.lat, lon: g.lon, hdg: g.hdg }}
            traffic={trafficLL}
            runways={sc.runways || []}
            trail={trail}
            initialCenter={{ lat: g.lat, lon: g.lon }}
            initialZoom={sc.initial_zoom ?? 12}
            closeChart={closeChart}
          />
          <TouchableOpacity testID="atc-speed-btn" style={[styles.speedBtn, timeScale > 1 && !commForced && styles.speedBtnOn]} onPress={() => setTimeScale((t) => SPEEDS[(SPEEDS.indexOf(t) + 1) % SPEEDS.length])}
            accessibilityLabel={`Velocidad ${timeScale}x`}>
            <Ionicons name="speedometer" size={16} color="#fff" />
            <Text style={styles.speedText}>{commForced ? 1 : timeScale}x{commForced ? ' 📻' : ''}</Text>
          </TouchableOpacity>
          <View style={styles.flightStrip}>
            <Text style={styles.stripAirport}>{sc.airport?.icao}</Text>
            <View>
              <Text style={styles.stripOp}>{g.label || sc.operation}</Text>
              <Text style={styles.stripMeta}>{sc.atis_letter ? `ATIS ${sc.atis_letter} · ` : ''}RWY {sc.airport?.runway}</Text>
            </View>
          </View>
        </View>
        {hint && panel === 'map' && (
          <View testID="atc-idle-hint" style={styles.hintBox}>
            <View style={styles.hintRow}>
              <Ionicons name="chatbubble-ellipses" size={18} color={C.instr} />
              <Text style={styles.hintTitle}>Te sugerimos comunicar</Text>
              <TouchableOpacity testID="atc-hint-close" onPress={() => { setHint(false); lastAct.current = Date.now(); }} style={styles.hintClose} accessibilityLabel="Cerrar sugerencia">
                <Ionicons name="close" size={18} color={C.dim} />
              </TouchableOpacity>
            </View>
            {showPhrase ? (
              <Text testID="atc-idle-phrase" style={styles.hintPhrase}>“{activeObj?.say}”</Text>
            ) : (
              <TouchableOpacity testID="atc-show-phrase" style={styles.hintBtn} onPress={() => { setShowPhrase(true); stat('phrase_shown'); }}>
                <Text style={styles.hintBtnText}>Mostrar qué debo decir</Text>
              </TouchableOpacity>
            )}
          </View>
        )}

        {panel === 'radio' && (
          <ScrollView contentContainerStyle={{ padding: 14 }} keyboardShouldPersistTaps="handled" keyboardDismissMode="on-drag">
            <View ref={tutorialRef('sim-radio')} collapsable={false} style={styles.radioPanel}>
              <Text style={styles.panelLabel}>COM1</Text>
              <View style={styles.freqRow}>
                <View style={[styles.freqBox, isBusy && { borderWidth: 1, borderColor: C.red }]}>
                  <Text style={[styles.freqTag, isBusy && { color: C.red }]}>{isBusy ? 'ACTIVA · OCUPADA' : 'ACTIVA'}</Text>
                  <Text testID="atc-com-active" style={[styles.freqVal, { color: freqOk ? C.green : C.atc }]}>{comActive}</Text>
                </View>
                <TouchableOpacity testID="atc-swap-btn" style={styles.swapBtn} onPress={swapFreq} accessibilityLabel="Intercambiar frecuencias"><Ionicons name="swap-horizontal" size={22} color={C.text} /></TouchableOpacity>
                <View style={styles.freqBox}>
                  <Text style={styles.freqTag}>STANDBY</Text>
                  <Text testID="atc-com-standby" style={[styles.freqVal, { color: C.dim }]}>{fmtDigits(stbyDigits.padEnd(6, '_'))}</Text>
                </View>
              </View>
              <View style={styles.expectRow}>
                <Ionicons name={freqOk ? 'checkmark-circle' : 'alert-circle'} size={14} color={freqOk ? C.green : C.instr} />
                <Text style={[styles.expectText, { color: freqOk ? C.green : C.instr }]}>
                  {freqOk ? `Sintonizado: ${targetName}` : `${targetName} está en ${targetFreq}`}
                </Text>
              </View>
              <FreqKeypad digits={stbyDigits} onChange={setStbyDigits} />
              {guided && (
                <TouchableOpacity testID="atc-autotune-btn" style={styles.autotuneBtn} onPress={() => setStbyDigits(digitsOf(targetFreq))}>
                  <Ionicons name="flash" size={16} color="#fff" />
                  <Text style={styles.autotuneText}>Poner en standby ({targetFreq})</Text>
                </TouchableOpacity>
              )}
            </View>

            <View style={styles.radioPanel}>
              <Text style={styles.panelLabel}>TRANSPONDEDOR</Text>
              <Text style={styles.xpdrVal}>{xpdr}</Text>
              <Keypad value={xpdr} onChange={(v) => setXpdr(v.slice(0, 4))} />
              <View style={styles.xpdrBtns}>
                <TouchableOpacity style={styles.xpdrBtn} onPress={() => { setXpdr('1200'); apiService.atcTrainerTransponder(sessionId!, '1200'); }}>
                  <Text style={styles.xpdrBtnText}>VFR 1200</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.xpdrBtn} onPress={() => { apiService.atcTrainerTransponder(sessionId!, xpdr, true); Alert.alert('IDENT', 'IDENT enviado.'); }}>
                  <Text style={styles.xpdrBtnText}>IDENT</Text>
                </TouchableOpacity>
              </View>
            </View>
          </ScrollView>
        )}

        {panel === 'logs' && (
          <ScrollView contentContainerStyle={{ padding: 14 }} keyboardShouldPersistTaps="handled" keyboardDismissMode="on-drag">
            <Text style={styles.panelLabel}>OBJETIVOS</Text>
            {objectives.map((o) => (
              <View key={o.id} style={styles.objItem}>
                <Ionicons name={STATUS_ICON[o.status] || 'ellipse-outline'} size={18} color={STATUS_COLOR[o.status] || C.dim} />
                <Text style={[styles.objItemText, { color: o.status === 'done' ? C.green : C.text }]}>{o.title}</Text>
              </View>
            ))}
            <Text style={[styles.panelLabel, { marginTop: 16 }]}>COMUNICACIONES</Text>
            {logs.length === 0 && <Text style={styles.emptyLog}>Aún no hay transmisiones. Sigue la instrucción del paso actual.</Text>}
            {logs.map((m, i) => (
              <View key={i} style={[styles.logItem, m.role === 'traffic' && { opacity: 0.75 }]}>
                <Text style={[styles.logRole, { color: m.role === 'pilot' ? C.pilot : m.role === 'atc' ? C.atc : m.role === 'traffic' ? C.traffic : C.instr }]}>
                  {m.role === 'pilot' ? 'PILOTO' : m.role === 'atc' ? (m.facility || 'ATC') : m.role === 'traffic' ? `TRÁFICO · ${m.who === 'atc' ? m.facility : 'otra aeronave'}` : 'INSTRUCTOR'}
                </Text>
                <Text style={styles.logText}>{m.text}</Text>
              </View>
            ))}
          </ScrollView>
        )}
      </View>

      {/* Radio caption: ATIS loop / busy frequency / warnings */}
      {(warn || isBusy || (onWx && atisText)) ? (
        <View testID="atc-radio-caption" style={[styles.caption, warn ? styles.captionWarn : isBusy ? styles.captionBusy : null]}>
          <Ionicons name={warn ? 'hand-left' : isBusy ? 'radio' : 'repeat'} size={16} color={warn ? C.red : isBusy ? C.red : C.atc} />
          <Text style={styles.captionText} numberOfLines={3}>
            {warn ? warn : isBusy ? `Frecuencia ocupada · ${busy!.text}` : `${wxKey} en bucle · ${atisText}`}
          </Text>
        </View>
      ) : null}

      {/* PTT / text input */}
      <View ref={tutorialRef('sim-input')} collapsable={false} style={styles.inputBar}>
        {(textMode || !canVoice) ? (
          <>
            {canVoice && (
              <TouchableOpacity testID="atc-to-voice" style={styles.textToggle} onPress={toVoice} accessibilityLabel="Usar micrófono">
                <Ionicons name="mic" size={20} color={C.pilot} />
              </TouchableOpacity>
            )}
            <TextInput
              testID="atc-msg-input"
              style={styles.msgInput}
              value={message}
              onChangeText={setMessage}
              placeholder="Escribe tu transmisión…"
              placeholderTextColor={C.dim}
              returnKeyType="send"
              blurOnSubmit
              onSubmitEditing={() => transmit(message, true)}
            />
            {kbVisible && (
              <TouchableOpacity testID="atc-hide-kb" style={styles.textToggle} onPress={Keyboard.dismiss} accessibilityLabel="Ocultar teclado">
                <Ionicons name="chevron-down" size={22} color={C.text} />
              </TouchableOpacity>
            )}
            <TouchableOpacity testID="atc-send-btn" style={[styles.sendBtn, isBusy && { backgroundColor: '#5A3030' }]} onPress={() => transmit(message, true)} disabled={sending || !message.trim()}>
              {sending ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="send" size={20} color="#fff" />}
            </TouchableOpacity>
          </>
        ) : (
          <>
            <TouchableOpacity testID="atc-ptt-btn" style={[styles.pttBtn, recording && styles.pttRec, isBusy && !recording && styles.pttBusy]} onPress={onPTT} disabled={sending || transcribing}>
              {transcribing || sending ? <ActivityIndicator color="#fff" /> : (
                <>
                  <Ionicons name="mic" size={22} color="#fff" />
                  <Text style={styles.pttText}>{recording ? 'Toca para ENVIAR' : isBusy ? 'Frecuencia ocupada' : 'Toca para HABLAR'}</Text>
                </>
              )}
            </TouchableOpacity>
            <TouchableOpacity testID="atc-to-text" style={styles.textToggle} onPress={toText}>
              <Ionicons name="text" size={20} color={C.dim} />
            </TouchableOpacity>
          </>
        )}
      </View>
      </KeyboardAvoidingView>

      {!kbVisible && (
      <View style={styles.nav}>
        <NavBtn icon="map" label="Mapa" active={panel === 'map'} onPress={() => switchPanel('map')} />
        <NavBtn icon="radio" label="Radio" active={panel === 'radio'} onPress={() => switchPanel('radio')} />
        <NavBtn icon="list" label="Logs" active={panel === 'logs'} onPress={() => switchPanel('logs')} />
      </View>
      )}
    </SafeAreaView>
  );
}

const Hud = ({ label, value }: { label: string; value: string }) => (
  <View style={styles.hudItem}><Text style={styles.hudLabel}>{label}</Text><Text style={styles.hudValue}>{value}</Text></View>
);
const NavBtn = ({ icon, label, active, onPress }: any) => (
  <TouchableOpacity testID={`atc-nav-${String(label).toLowerCase()}`} style={styles.navBtn} onPress={onPress}>
    <Ionicons name={icon} size={22} color={active ? C.atc : C.dim} />
    <Text style={[styles.navLabel, { color: active ? C.atc : C.dim }]}>{label}</Text>
  </TouchableOpacity>
);
const KEYS = ['1', '2', '3', '4', '5', '6', '7', '8', '9', 'C', '0', '⌫'];
// COM keypad: 6 digits, the dot is automatic after the 3rd; a 7th digit starts a new frequency
const FreqKeypad = ({ digits, onChange }: { digits: string; onChange: (v: string) => void }) => {
  const press = (k: string) => {
    if (k === '⌫') onChange(digits.slice(0, -1));
    else if (k === 'C') onChange('');
    else onChange(digits.length >= 6 ? k : digits + k);
  };
  return (
    <View style={styles.keypad}>
      {KEYS.map((k) => (
        <TouchableOpacity key={k} testID={`atc-key-${k === '⌫' ? 'del' : k}`} style={styles.key} onPress={() => press(k)}>
          <Text style={styles.keyText}>{k}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
};
const Keypad = ({ value, onChange }: { value: string; onChange: (v: string) => void }) => (
  <View style={styles.keypad}>
    {['1', '2', '3', '4', '5', '6', '7', '', '0', '⌫'].map((k, i) => (
      <TouchableOpacity key={i} style={[styles.key, k === '' && { opacity: 0 }]} disabled={k === ''}
        onPress={() => onChange(k === '⌫' ? value.slice(0, -1) : (value.length >= 4 ? k : value + k))}>
        <Text style={styles.keyText}>{k}</Text>
      </TouchableOpacity>
    ))}
  </View>
);

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: C.bg },
  topBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 10, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: C.border },
  iconBtn: { padding: 6 },
  topTitle: { color: C.text, fontSize: 14, fontWeight: '600', flex: 1, marginHorizontal: 8 },
  finishBtn: { backgroundColor: C.red, paddingHorizontal: 14, paddingVertical: 8, borderRadius: 8 },
  pauseBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#1A2230', paddingHorizontal: 10, minHeight: 36, borderRadius: 8, marginRight: 8, borderWidth: 1, borderColor: C.border },
  pauseBtnOn: { backgroundColor: C.instr, borderColor: C.instr },
  pauseText: { color: '#fff', fontWeight: '700', fontSize: 12 },
  finishText: { color: '#fff', fontWeight: '700', fontSize: 13 },
  hud: { flexDirection: 'row', backgroundColor: C.card, borderBottomWidth: 1, borderBottomColor: C.border },
  hudItem: { flex: 1, alignItems: 'center', paddingVertical: 8 },
  hudLabel: { color: C.dim, fontSize: 10, fontWeight: '700' },
  hudValue: { color: C.text, fontSize: 15, fontWeight: '700', marginTop: 2 },
  stepCard: { flexDirection: 'row', alignItems: 'center', gap: 10, marginHorizontal: 10, marginTop: 8, padding: 10, backgroundColor: 'rgba(33,150,243,0.1)', borderRadius: 10, borderWidth: 1, borderColor: 'rgba(33,150,243,0.4)' },
  stepNum: { width: 26, height: 26, borderRadius: 13, backgroundColor: C.atc, alignItems: 'center', justifyContent: 'center' },
  stepNumText: { color: '#fff', fontWeight: '800', fontSize: 13 },
  stepTitle: { color: C.text, fontSize: 13, fontWeight: '700' },
  stepText: { color: C.text, fontSize: 12, marginTop: 2, lineHeight: 16 },
  stepMin: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  stepPill: { flexDirection: 'row', alignSelf: 'flex-start', alignItems: 'center', gap: 6, marginHorizontal: 10, marginTop: 8, paddingHorizontal: 12, minHeight: 36, borderRadius: 18, backgroundColor: 'rgba(33,150,243,0.12)' },
  stepPillText: { color: C.atc, fontSize: 12, fontWeight: '700' },
  mapWrap: { flex: 1, backgroundColor: '#070B10', margin: 10, borderRadius: 12, borderWidth: 1, borderColor: C.border, overflow: 'hidden' },
  flightStrip: { position: 'absolute', bottom: 8, left: 8, flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: 'rgba(10,14,20,0.85)', paddingHorizontal: 10, paddingVertical: 8, borderRadius: 8, borderLeftWidth: 3, borderLeftColor: C.atc, maxWidth: '75%' },
  stripAirport: { color: C.pilot, fontSize: 18, fontWeight: '800' },
  stripOp: { color: C.text, fontSize: 13, fontWeight: '700' },
  stripMeta: { color: C.dim, fontSize: 11, marginTop: 1 },
  speedBtn: { position: 'absolute', right: 10, bottom: 64, minWidth: 56, height: 44, borderRadius: 22, flexDirection: 'row', gap: 4, alignItems: 'center', justifyContent: 'center', backgroundColor: 'rgba(10,14,20,0.85)', borderWidth: 1, borderColor: C.border, paddingHorizontal: 10 },
  speedBtnOn: { backgroundColor: C.instr, borderColor: C.instr },
  speedText: { color: '#fff', fontWeight: '800', fontSize: 13 },
  hintBox: { position: 'absolute', zIndex: 20, elevation: 20, top: 64, left: 12, right: 60, backgroundColor: 'rgba(10,14,20,0.95)', borderRadius: 12, padding: 12, borderWidth: 1, borderColor: C.instr },
  hintRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  hintTitle: { color: C.instr, fontWeight: '800', fontSize: 14, flex: 1 },
  hintClose: { width: 36, height: 36, alignItems: 'center', justifyContent: 'center' },
  hintBtn: { marginTop: 8, backgroundColor: C.instr, borderRadius: 8, paddingVertical: 10, alignItems: 'center' },
  hintBtnText: { color: '#000', fontWeight: '700', fontSize: 13 },
  hintPhrase: { color: C.text, fontSize: 14, marginTop: 8, lineHeight: 20, fontStyle: 'italic' },
  radioPanel: { backgroundColor: C.card, borderRadius: 12, padding: 14, marginBottom: 14, borderWidth: 1, borderColor: C.border },
  panelLabel: { color: C.atc, fontSize: 12, fontWeight: '700', letterSpacing: 0.5, marginBottom: 10 },
  freqRow: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  freqBox: { flex: 1, backgroundColor: '#070B10', borderRadius: 10, padding: 12, alignItems: 'center' },
  freqTag: { color: C.dim, fontSize: 10, fontWeight: '700' },
  freqVal: { fontSize: 22, fontWeight: '800', marginTop: 4, letterSpacing: 1 },
  swapBtn: { padding: 12, backgroundColor: '#1A2230', borderRadius: 10 },
  expectRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 10 },
  expectText: { fontSize: 12, fontWeight: '600' },
  keypad: { flexDirection: 'row', flexWrap: 'wrap', marginTop: 12, gap: 6 },
  key: { width: '31%', backgroundColor: '#1A2230', paddingVertical: 14, borderRadius: 8, alignItems: 'center' },
  keyText: { color: C.text, fontSize: 18, fontWeight: '700' },
  autotuneBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: C.atc, paddingVertical: 12, borderRadius: 10, marginTop: 12 },
  autotuneText: { color: '#fff', fontWeight: '700', fontSize: 13 },
  xpdrVal: { color: C.green, fontSize: 32, fontWeight: '800', textAlign: 'center', letterSpacing: 4 },
  xpdrBtns: { flexDirection: 'row', gap: 10, marginTop: 12 },
  xpdrBtn: { flex: 1, backgroundColor: '#1A2230', paddingVertical: 12, borderRadius: 10, alignItems: 'center' },
  xpdrBtnText: { color: C.text, fontWeight: '700', fontSize: 13 },
  objItem: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 7 },
  objItemText: { fontSize: 14, fontWeight: '500' },
  emptyLog: { color: C.dim, fontSize: 13, fontStyle: 'italic', marginTop: 6 },
  logItem: { backgroundColor: C.card, borderRadius: 10, padding: 10, marginTop: 8, borderWidth: 1, borderColor: C.border },
  logRole: { fontSize: 11, fontWeight: '700', marginBottom: 3 },
  logText: { color: C.text, fontSize: 14, lineHeight: 19 },
  caption: { flexDirection: 'row', alignItems: 'center', gap: 8, marginHorizontal: 10, marginBottom: 6, padding: 8, borderRadius: 8, backgroundColor: 'rgba(33,150,243,0.1)' },
  captionBusy: { backgroundColor: 'rgba(244,67,54,0.12)' },
  captionWarn: { backgroundColor: 'rgba(244,67,54,0.25)' },
  captionText: { color: C.text, fontSize: 12, flex: 1, lineHeight: 16 },
  inputBar: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 10, borderTopWidth: 1, borderTopColor: C.border },
  msgInput: { flex: 1, backgroundColor: C.card, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 10, color: C.text, fontSize: 15, maxHeight: 100, borderWidth: 1, borderColor: C.border },
  sendBtn: { width: 48, height: 48, borderRadius: 24, backgroundColor: C.pilot, alignItems: 'center', justifyContent: 'center' },
  pttBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 10, backgroundColor: C.pilot, paddingVertical: 16, borderRadius: 12, minHeight: 56 },
  pttRec: { backgroundColor: C.red },
  pttBusy: { backgroundColor: '#5A3030' },
  pttText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  textToggle: { width: 48, height: 48, borderRadius: 24, backgroundColor: C.card, alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: C.border },
  nav: { flexDirection: 'row', borderTopWidth: 1, borderTopColor: C.border, backgroundColor: C.card },
  navBtn: { flex: 1, alignItems: 'center', paddingVertical: 10, gap: 3 },
  navLabel: { fontSize: 11, fontWeight: '600' },
});
