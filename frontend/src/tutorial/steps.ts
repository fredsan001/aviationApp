// Texts and targets of the in-app tutorial. **bold** is supported in `body`.
// tour  = first time in the app · level = first time a level is opened · sim = first ATC trainer session

export type TutorialKind = 'tour' | 'level' | 'sim';

export interface TutorialCtx {
  pass?: number;     // level: score needed to pass
  guided?: boolean;  // sim: guided mode (instruction card visible)
  ctaf?: boolean;    // sim: airport without tower
  voice?: boolean;   // sim: microphone available
}

export interface TutorialStep {
  id: string;
  title: string;
  body: string;
  /** Screen the step is explained on (tour only; the guides stay on the screen that opened them). */
  route?: string;
  /** Highlighted elements, first one is the main one. 'tab:N' = bottom tab N. */
  targets?: string[];
  /** Highlight one box around all the targets instead of one each. */
  union?: boolean;
  /** Where the card goes when there is no free room around the highlighted element. */
  fallback?: 'top' | 'bottom';
  next?: string;
  /** Full card without spotlight. */
  card?: 'welcome' | 'routine';
  part?: number;
}

const HOME = '/student';
const PLAYER = '/student/player';

const tour = (): TutorialStep[] => [
  {
    id: 'welcome', card: 'welcome', route: HOME, title: 'Te damos la bienvenida a AeroEnglish',
    body: 'Primero, cómo aprender con los videos. Después, cada parte de la app. Toma unos 2 minutos.', next: 'Ver el tutorial',
  },
  // ---- Part 1: the method with the videos
  {
    id: 'videos', part: 1, route: HOME, targets: ['home-video'], title: 'Todo empieza con los videos',
    body: 'Es la parte más importante. Elige uno, **míralo y escúchalo completo**, y fíjate en cuánto entiendes.',
  },
  {
    id: 'slow', part: 1, route: PLAYER, targets: ['player-controls', 'player-video'], title: 'Baja la velocidad',
    body: '¿No lo entiendes? Ponlo a **0.5x** con **Subtítulos** y déjalo en **Repetir**. Escúchalo hasta reconocer cada palabra.',
  },
  {
    id: 'voice', part: 1, route: PLAYER, targets: ['player-segment', 'player-video'], title: 'Dilo en voz alta',
    body: 'Toca una frase y se repite sola. **Repítela con tu voz** hasta que te salga igual que en la radio.',
  },
  {
    id: 'fast', part: 1, route: PLAYER, targets: ['player-controls'], title: 'Hasta velocidad normal',
    body: 'Cuando te salga, sube a **0.75x** y luego a **1x**. Al final quita los subtítulos. **La meta: entenderlo a 1x sin leer.**',
  },
  {
    id: 'ready', part: 1, route: HOME, targets: ['home-ready'], title: '¿Ya lo entiendes sin leer?',
    body: 'Marca **Listo para evaluación**. Así ese video entra en tu examen de escucha.',
  },
  {
    id: 'evaluate', part: 1, route: '/student/practice', targets: ['practice-listening', 'tab:2'], title: 'Compruébalo en Práctica',
    body: '**Listening Test** te pone partes de los videos que marcaste. Escuchas, escribes o dices lo que oíste y ves tu nota.',
  },
  {
    id: 'review', part: 1, route: HOME, targets: ['home-review'], title: 'Repaso',
    body: 'Aquí se juntan todos los videos que ya viste. Vuelve a ellos para escucharlos, repetirlos y **no olvidarlos**.',
  },
  {
    id: 'daily', part: 1, route: '/student/review', targets: ['review-panel'], title: 'Tu ejercicio diario',
    body: 'Pulsa **Iniciar Repaso** y pasan solos, uno tras otro. Ideal con audífonos en el trabajo o de camino. **Si manejas, solo escucha:** déjalo puesto antes de arrancar.\n\nRepasar un poco cada día es lo que hace que lo aprendido se quede.',
    next: 'Continuar',
  },
  // ---- Part 2: the rest of the app
  {
    id: 'path', part: 2, route: HOME, targets: ['path-level', 'home-mode'], title: 'Tu ruta de vuelo',
    body: 'Pulsa **Path** para ver los niveles en orden. Al aprobar uno se abre el siguiente.',
  },
  {
    id: 'live', part: 2, route: '/student/atc-live', targets: ['live-feed', 'tab:1'], title: 'Escucha radio real',
    body: 'Oye torres de verdad en vivo. Toca **Escuchar** y elige un aeropuerto. Los que dicen **Entrenador** también los puedes volar en el simulador.',
  },
  {
    id: 'trainer', part: 2, route: '/student/practice', targets: ['practice-trainer', 'tab:2'], title: 'Entrenador ATC',
    body: 'Vuela con mapa, radio y tráfico. Hablas con el controlador, te contesta con voz, y al final recibes tu evaluación.',
  },
  {
    id: 'classes', part: 2, route: '/student/practice', targets: ['practice-classes'], title: 'Prácticas de las clases',
    body: 'Reúne el **vocabulario**, el **readback** y la **pronunciación** de cada nivel, para repasarlos cuando quieras.',
  },
  {
    id: 'profile', part: 2, route: '/student/profile', targets: ['profile-help', 'tab:3'], title: 'Tu cuenta y la ayuda',
    body: 'Aquí están tus favoritos y tu clave de acceso. Para volver a ver este tutorial, entra en **Ayuda**.', next: 'Terminar',
  },
  { id: 'routine', card: 'routine', route: HOME, title: 'Tu rutina de cada día', body: '', next: 'Ver mi primer video' },
];

export const ROUTINE = [
  { title: 'Repasa', body: 'Escucha los videos que ya aprendiste.' },
  { title: 'Aprende uno nuevo', body: 'Despacio con subtítulos, luego a 1x sin leer.' },
  { title: 'Practica', body: 'Haz el nivel de tu ruta y habla en el simulador.' },
];

const level = (c: TutorialCtx): TutorialStep[] => [
  {
    id: 'steps', targets: ['level-step-intro', 'level-step-vocab', 'level-step-videos', 'level-step-practice', 'level-step-pron', 'level-step-sim'],
    union: true, title: 'Los pasos del nivel',
    body: 'Hazlos en orden: aprende las frases, practica el **readback** y graba tu **pronunciación**. La simulación es opcional.',
  },
  {
    id: 'eval', targets: ['level-step-eval'], title: 'La evaluación',
    body: `Tiene una parte escrita y otra de audio. Con **${c.pass ?? 60}%** o más en las dos apruebas, y se abre el siguiente nivel.`, next: 'Entendido',
  },
];

const sim = (c: TutorialCtx): TutorialStep[] => {
  const steps: TutorialStep[] = [];
  if (c.guided) {
    steps.push({
      id: 'sim-task', targets: ['sim-step'], title: 'Qué tienes que hacer',
      body: 'Esta tarjeta te dice el paso que toca. Si no sabes qué decir, espera unos segundos y te ofrecemos la frase.',
    });
  }
  steps.push({
    id: 'sim-radio', targets: ['sim-radio'], fallback: 'bottom', title: 'Cambia de frecuencia',
    body: `Escribe la frecuencia en **STANDBY** y pulsa ⇄ para activarla.${c.guided ? ' El botón azul la escribe por ti.' : ''}`,
  });
  steps.push({
    id: 'sim-talk', targets: ['sim-input'], title: c.ctaf ? 'Anuncia lo que haces' : 'Habla con el controlador',
    body: `${c.voice ? 'Toca una vez para **hablar** y otra para **enviar**. También puedes escribir.' : 'Escribe tu transmisión y pulsa el botón de enviar.'} Espera si la frecuencia está ocupada.${c.ctaf ? ' Aquí no hay torre: te escuchan los otros aviones.' : ''}`,
  });
  steps.push({
    id: 'sim-map', targets: ['sim-map'], fallback: 'top', title: 'Mira el mapa',
    body: 'El avión azul eres tú y los morados son el tráfico. Con **1x** aceleras el tiempo, y con el botón azul redondo vuelves a tu avión.', next: '¡A volar!',
  });
  return steps;
};

export const buildSteps = (kind: TutorialKind, ctx: TutorialCtx): TutorialStep[] =>
  (kind === 'tour' ? tour() : kind === 'level' ? level(ctx) : sim(ctx));
