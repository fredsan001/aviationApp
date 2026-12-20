// Learning path ("Tu ruta de vuelo"): shared colours and level/step state helpers.

export const P = {
  bg: '#0B1220',
  card: '#131D30',
  cardAlt: '#18233A',
  line: '#22304A',
  amber: '#F5A524',
  amberSoft: '#FFC861',
  amberInk: '#1A1200',
  amberBg: '#3A2A06',
  text: '#FFFFFF',
  body: '#E8EDF5',
  muted: '#8A98AE',
  faint: '#7D8BA1',
  green: '#2E8B5E',
  greenDark: '#1F6F4A',
  greenBg: '#16352A',
  greenText: '#7FE0B0',
  greenInk: '#DFF7EA',
  red: '#B4534A',
  redBg: '#3A1A1A',
  redText: '#FFD2CC',
};

export interface PathPhrase {
  id: string;
  en: string;
  es: string;
  facility: string;
  atc: string;
  pilot: string;
  question: string;
  options: string[];
  correct: number;
}

export interface PathSection {
  id: string;
  name: string;
  subtitle?: string;
  description?: string;
  keywords?: string[];
  pass_score: number;
  phrases?: PathPhrase[];
  learned?: string[];
  quiz_best?: number;
  pron?: Record<string, number>;
  intro_video?: { id: string; title: string; duration?: number; completed: boolean } | null;
  videos: any[];
  videos_completed: number;
  written_passed: boolean;
  audio_passed: boolean;
  completed: boolean;
  unlocked: boolean;
}

export type StepKey = 'intro' | 'vocab' | 'videos' | 'practice' | 'pron' | 'sim' | 'eval';
export type StepState = 'done' | 'now' | 'next' | 'lock';

export interface LevelStep {
  key: StepKey;
  title: string;
  sub: string;
  state: StepState;
  label: string;
  required: boolean;
}

export const FACILITY_LABEL: Record<string, string> = {
  ground: 'Ground',
  tower: 'Torre',
  approach: 'Aproximación',
  atis: 'ATIS',
};

/** Steps of one level, in order, with their state for the student. */
export function levelSteps(s: PathSection): LevelStep[] {
  const nP = s.phrases?.length || 0;
  const learned = s.learned?.length || 0;
  const nV = s.videos?.length || 0;
  const vocabDone = learned >= nP;
  const videosDone = nV === 0 || s.videos_completed >= nV;
  const practiceDone = (s.quiz_best || 0) >= s.pass_score;
  const evalDone = s.written_passed && s.audio_passed;

  const steps: LevelStep[] = [];
  const intro = s.intro_video;
  if (intro) {
    // Lesson video: suggested first, but not needed to pass the level
    const mins = intro.duration ? ` · ${Math.max(1, Math.round(intro.duration / 60))} min` : '';
    steps.push({ key: 'intro', title: 'Clase', sub: `Explicación en video${mins}`, state: intro.completed ? 'done' : 'next', label: intro.completed ? 'Hecho' : '', required: false });
  }
  if (nP > 0) {
    steps.push({ key: 'vocab', title: 'Vocabulario', sub: `${nP} frases con audio de radio`, state: vocabDone ? 'done' : 'next', label: vocabDone ? 'Hecho' : `${learned}/${nP}`, required: true });
  }
  if (nV > 0) {
    steps.push({ key: 'videos', title: 'Videos', sub: `Comunicaciones reales · ${s.videos_completed} de ${nV}`, state: videosDone ? 'done' : 'next', label: videosDone ? 'Hecho' : `${s.videos_completed}/${nV}`, required: true });
  }
  {
    steps.push({
      key: 'practice', title: 'Práctica', sub: 'Escucha al controlador y elige tu readback',
      state: practiceDone ? 'done' : 'next',
      label: practiceDone ? `${s.quiz_best}%` : (s.quiz_best ? `Mejor ${s.quiz_best}%` : ''),
      required: true,
    });
  }
  if (nP > 0) {
    // Pronunciation: say the level's phrases aloud; suggested, not needed to pass the level
    const scores = Object.values(s.pron || {});
    const avg = scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : 0;
    steps.push({
      key: 'pron', title: 'Pronunciación', sub: 'Di las frases y corrige tus sonidos',
      state: scores.length >= nP ? 'done' : 'next',
      label: scores.length ? `${avg}%` : 'Nuevo',
      required: false,
    });
  }
  steps.push({ key: 'sim', title: 'Simulación ATC', sub: 'Practica en el simulador con tráfico real', state: 'next', label: 'Opcional', required: false });
  steps.push({
    key: 'eval', title: 'Evaluación', sub: `Escrita + audio · aprobar con ${s.pass_score}%`,
    state: evalDone ? 'done' : videosDone ? 'next' : 'lock',
    label: evalDone ? 'Aprobada' : videosDone ? '' : 'Bloqueado',
    required: true,
  });

  // The first required step that is not done is the current one
  const cur = steps.find((st) => (st.required || st.key === 'intro') && st.state === 'next');
  if (cur) {
    cur.state = 'now';
    if (!cur.label) cur.label = 'Ahora';
  }
  return steps;
}

/** 0..1 share of the required steps of a level that are done. */
export function levelProgress(s: PathSection): number {
  if (s.completed) return 1;
  const req = levelSteps(s).filter((st) => st.required);
  if (!req.length) return 0;
  return req.filter((st) => st.state === 'done').length / req.length;
}

export function pathSummary(sections: PathSection[]) {
  const total = sections.length;
  const completed = sections.filter((s) => s.completed).length;
  let currentIndex = sections.findIndex((s) => s.unlocked && !s.completed);
  if (currentIndex < 0) currentIndex = total - 1;
  const percent = total ? Math.round((sections.reduce((a, s) => a + levelProgress(s), 0) / total) * 100) : 0;
  const phrasesLearned = sections.reduce((a, s) => a + (s.learned?.length || 0), 0);
  return { total, completed, currentIndex, percent, phrasesLearned };
}

/** Ready-made curriculum the admin can start from (name, short line, objective, keywords). */
export const PATH_TEMPLATE = [
  { name: 'Fundamentos', subtitle: 'Alfabeto, números, frecuencias', description: 'Deletrea matrículas con el alfabeto OACI y di números, rumbos y frecuencias como en la radio.', keywords: ['phonetic alphabet', 'tree', 'fower', 'fife', 'niner', 'decimal', 'heading', 'frequency', 'callsign'] },
  { name: 'En la rampa', subtitle: 'ATIS y primer contacto con Ground', description: 'Escucha el ATIS, anota la información y haz tu primera llamada a Ground desde la rampa.', keywords: ['information alpha', 'ATIS', 'wind', 'altimeter', 'with information', 'ready to taxi', 'VFR departure', 'squawk'] },
  { name: 'Rodaje', subtitle: 'Taxi via, hold short, cross, follow', description: 'Entiende y lee de vuelta las instrucciones de Ground desde la rampa hasta el punto de espera.', keywords: ['taxi via', 'hold short', 'cross runway', 'hold position', 'give way', 'follow the', 'contact tower', 'monitor tower'] },
  { name: 'Punto de espera y despegue', subtitle: 'Ready, line up, cleared for takeoff', description: 'Avisa que estás listo, espera tu turno y entiende la autorización de despegue.', keywords: ['ready for departure', 'number two', 'line up and wait', 'cleared for takeoff', 'traffic on final', 'hold short for landing traffic', 'right downwind departure'] },
  { name: 'Salida', subtitle: 'Contact departure, climb, squawk', description: 'Después del despegue: cambios de frecuencia, ascensos, rumbos y código transpondedor.', keywords: ['contact departure', 'radar contact', 'climb and maintain', 'turn left heading', 'squawk', 'frequency change approved', 'resume own navigation'] },
  { name: 'Llegada', subtitle: 'Llamada inicial, enter downwind', description: 'Haz la llamada inicial a la torre y sigue las instrucciones para entrar al circuito.', keywords: ['inbound', 'with information', 'enter left downwind', 'make straight in', 'report midfield', 'report two mile final', 'traffic in sight'] },
  { name: 'Circuito y aterrizaje', subtitle: 'Number two, extend, cleared to land', description: 'Secuencia en el circuito: sigue al tráfico, extiende o haz un 360 y aterriza.', keywords: ['number two', 'follow the', 'extend downwind', 'make a three sixty', 'cleared to land', 'go around', 'cleared touch and go'] },
  { name: 'Después de aterrizar', subtitle: 'Exit, contact ground, parking', description: 'Sal de la pista, cambia a Ground y rueda hasta el estacionamiento.', keywords: ['exit at', 'turn left at', 'contact ground', 'taxi to parking', 'hold short of', 'via'] },
  { name: 'Situaciones especiales', subtitle: 'Say again, unable, mayday', description: 'Pide repetir, di que no puedes cumplir y declara una emergencia o urgencia.', keywords: ['say again', 'unable', 'verify', 'correction', 'mayday', 'pan pan', 'souls on board', 'fuel remaining'] },
];
