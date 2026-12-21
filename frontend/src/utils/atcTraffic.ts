// Ambient traffic simulation for the ATC Trainer: each aircraft lives a full, coherent life
// (ramp → taxi → hold short queue → takeoff → away, or 10 mi → pattern → landing → exit → taxi in).
import { distM, bearing, RoutePt, distAt, timeAtDist } from './atcRoute';

export type Stage = 'out' | 'hold' | 'dep' | 'arr' | 'in' | 'loop' | 'ovf' | 'done';
export interface Agent {
  id: string; cs: string; type: string; voice: string; kind: 'dep' | 'arr' | 'ovf'; flavor: string; laps: number;
  stage: Stage; s: number; fired: string[]; holdUntil: number;
  giveWay?: boolean; hotFrom: number; hotUntil: number; blinkUntil?: number;
  ref?: string;  // 'follow' flavour: callsign of the aircraft to follow in sequence
  ext?: 'cleared' | 'new'; // Tower extended its downwind to release a departure (was it already cleared to land?)
  awaitCall?: boolean; callAt?: number; // waiting for its (audible) takeoff-clearance call before rolling
  pos: { lat: number; lon: number; hdg: number; alt: number };
}
export interface TrafficEvent {
  agent: Agent; key: string; fac: string; giveWay?: boolean; hold?: boolean;
  idx?: number; at?: number;   // waypoint report: where it was triggered and when (a late report is dropped, see session.tsx)
}

const GAP_M = 70;            // queue spacing behind another aircraft on the taxiway
const STUDENT_GAP_M = 70;   // the student queues this far behind an aircraft taxiing/holding ahead on the lane
// An arrival blocks the runway for a departure once it is this close to touchdown (distance along its own path).
// ~2 NM: abeam midfield on the downwind a light aircraft can still be released; on late downwind / base it cannot.
const RWY_BUFFER_M = 3800;
const STUDENT_RWY_BUFFER_M = 4500; // the student needs longer (read-back, line up), so a bit more margin
const EXT_LOOK_M = 1500;
const ROLL_MIN_M = 2600;  // a cleared departure that has not started rolling by now cannot make it: clearance cancelled  // Tower extends a downwind arrival that would block a waiting departure within this much more
const ARR_SEP_M = 2500;   // arrivals keep this much distance-to-touchdown between them (also across different entries)
const HOLD_DEFAULT_MS = 9000; // time at the hold short when nobody hears the Tower exchange

/**
 * Latest route time the student may reach on the shared taxi-out lane: they queue behind the nearest aircraft
 * ahead (taxiing out or holding short) instead of driving through it. Null when nobody is ahead.
 */
export function studentQueueCap(route: RoutePt[], cum: number[], t: number, agents: Agent[], gapM = STUDENT_GAP_M): number | null {
  const sNow = distAt(route, cum, t);
  let ahead = Infinity;
  for (const a of agents) if ((a.stage === 'out' || a.stage === 'hold') && a.s > sNow) ahead = Math.min(ahead, a.s);
  return ahead < Infinity ? timeAtDist(route, cum, ahead - gapM) : null;
}

export function cumDist(path: RoutePt[]) {
  const c = [0];
  for (let i = 1; i < path.length; i++) c.push(c[i - 1] + distM(path[i - 1], path[i]));
  return c;
}

export function preparePlan(plan: any) {
  const d: any = {};
  for (const k of ['out', 'dep', 'arr', 'in', 'loop', 'ovf']) d[k] = cumDist(plan[k]);
  const base = { ...plan, d };
  // Arrival flavours that fly another entry into the pattern: their own path / indices (events are keyed by flavour)
  const arrV: any = {};
  for (const [name, v] of Object.entries<any>(plan.arr_variants || {})) {
    arrV[name] = { ...base, arr: v.arr, d: { ...d, arr: cumDist(v.arr) }, final: v.final, td: v.final + 2, exit: v.exit, mid: v.mid };
  }
  return { ...base, arrV };
}

/** The plan as flown by this aircraft (its own arrival entry when it has one). */
export function planOf(plan: any, a: { kind: string; flavor: string }) {
  return (a.kind === 'arr' && plan.arrV?.[a.flavor]) || plan;
}

/** Metres left to the touchdown point along the aircraft's own arrival path. */
function remainingM(plan: any, a: Agent) {
  const P = planOf(plan, a);
  return P.d.arr[P.td] - a.s;
}

/** Does this aircraft keep a departure off the runway? (arrival within `buf` of touchdown or rolling out,
 *  touch-and-go still on the runway / climbing out) */
function blocksRunway(plan: any, a: Agent, buf: number) {
  if (a.stage === 'arr') return remainingM(plan, a) <= buf;
  if (a.stage === 'loop') return a.s < (plan.d.loop[1] ?? 0);
  return false;
}

/** Compass sector (0 = north ... 7 = northwest) an arrival flavour comes from. */
export function arrivalSector(plan: any, flavor: string): number {
  const p0 = (plan.arrV?.[flavor] || plan).arr[0];
  const c = plan.center || p0;
  return Math.floor(((bearing(c, p0) + 22.5) % 360) / 45);
}

/**
 * Next arrival: a different direction from the last one (directions shuffled, the last one tried only at the end),
 * then any flavour from that direction that `ok` accepts (fits in the sequence...). Null when none fits.
 */
export function pickArrival(plan: any, lastSector: number | null, lastFlavor: string, ok: (flavor: string) => boolean) {
  const bySector = new Map<number, string[]>();
  for (const k of Object.keys(plan.events)) if (k.startsWith('arr:')) {
    const f = k.slice(4);
    const sec = arrivalSector(plan, f);
    bySector.set(sec, [...(bySector.get(sec) || []), f]);
  }
  const shuffle = <T,>(xs: T[]) => xs.map((x) => [Math.random(), x] as [number, T]).sort((a, b) => a[0] - b[0]).map((x) => x[1]);
  const secs = shuffle([...bySector.keys()]).sort((a, b) => Number(a === lastSector) - Number(b === lastSector));
  for (const sec of secs) {
    const fls = shuffle(bySector.get(sec) || []).sort((a, b) => Number(a === lastFlavor) - Number(b === lastFlavor));
    for (const f of fls) if (ok(f)) return { flavor: f, sector: sec };
  }
  return null;
}

/** A new arrival of this flavour may appear when it would be behind every aircraft already inbound (plus separation). */
export function arrivalClear(agents: Agent[], plan: any, flavor: string, studentRem: number | null = null): boolean {
  const P = plan.arrV?.[flavor] || plan;
  const remNew = P.d.arr[P.td];
  // The student inbound to the same runway: a new aircraft starts behind them (or lands well before they get there)
  if (studentRem !== null && remNew < studentRem + ARR_SEP_M + 1500 && remNew + 6000 > studentRem) return false;
  return !agents.some((o) => o.stage === 'arr' && (remNew < remainingM(plan, o) + ARR_SEP_M + 1500 || o.s < 3000));
}

/**
 * Student arriving: may Tower clear them to land now? Not while an AI aircraft ahead of them in the sequence is
 * still airborne, or a departure is rolling / has been cleared. `why` is Tower's wording.
 */
export function landingForStudent(agents: Agent[], plan: any, studentRem: number): { available: boolean; why: string } {
  const liftS = plan.d.dep[Math.min(2, plan.d.dep.length - 1)] ?? 0;
  let lead: { a: Agent; rem: number } | null = null;
  for (const a of agents) if (a.stage === 'arr') {
    const rem = remainingM(plan, a);
    if (rem < studentRem && rem > 0 && (!lead || rem > lead.rem)) lead = { a, rem };
  }
  if (lead) return { available: false, why: `number two, follow the ${lead.a.type} on ${legOf(lead.a, plan)}` };
  const dep = agents.find((a) => (a.stage === 'dep' && a.s < liftS) || (a.stage === 'hold' && a.fired.includes('hold:h')));
  if (dep) return { available: false, why: `continue, traffic ${dep.type} departing` };
  return { available: true, why: '' };
}

/** Where an inbound aircraft is, for the sequencing call ("follow the Skyhawk on base"). */
export function legOf(a: Agent, plan: any): string {
  const P = planOf(plan, a);
  const d = P.d.arr;
  if (a.s >= d[P.final]) return 'final';
  if (a.s >= d[Math.max(0, P.final - 1)]) return 'base';
  return 'downwind';
}

function pathOf(stage: Stage): string {
  return stage === 'hold' ? 'out' : (stage as any);
}

export function posAt(path: RoutePt[], cd: number[], s: number) {
  const total = cd[cd.length - 1];
  const ss = Math.max(0, Math.min(total, s));
  let i = 0;
  while (i < cd.length - 2 && ss > cd[i + 1]) i++;
  const a = path[i], b = path[i + 1] || a;
  const span = cd[i + 1] - cd[i];
  const f = span > 0 ? (ss - cd[i]) / span : 0;
  return {
    lat: a.lat + (b.lat - a.lat) * f, lon: a.lon + (b.lon - a.lon) * f,
    alt: Math.round((a.alt_ft ?? 0) + ((b.alt_ft ?? 0) - (a.alt_ft ?? 0)) * f),
    hdg: Math.round(distM(a, b) > 3 ? bearing(a, b) : (a.hdg ?? 0)),
    spd: Math.max(8, (a.spd_kt ?? 0) + ((b.spd_kt ?? 0) - (a.spd_kt ?? 0)) * f),
  };
}

/**
 * What an arriving aircraft is doing, in words for the controller model. The runway counts as NOT available
 * from STUDENT_RWY_BUFFER_M before touchdown on (the same rule that holds the AI departures), so the student is
 * never cleared to take off with an aircraft about to land.
 */
export function arrivalState(a: Agent, plan: any): string {
  const P = planOf(plan, a);
  const d = P.d.arr;
  const finalS = d[P.final];
  const baseS = d[Math.max(0, P.final - 1)];
  const nm = Math.max(0, ((d[P.td] ?? finalS) - a.s) / 1852).toFixed(1);
  if (a.s >= finalS) return `on short final, ${nm} NM from the runway - RUNWAY NOT AVAILABLE (landing)`;
  if (a.s >= baseS) return `on base/final, ${nm} NM from the runway - RUNWAY NOT AVAILABLE (about to land)`;
  if ((d[P.td] ?? finalS) - a.s <= STUDENT_RWY_BUFFER_M) return `on downwind, ${nm} NM from the runway - RUNWAY NOT AVAILABLE (landing within a minute)`;
  return `inbound, ${nm} NM from the runway - runway still free for now`;
}

/**
 * Can the student (a departure waiting at / taxiing to the hold line) be cleared onto the runway right now?
 * Same rules the AI departures follow: nobody ahead in the departure queue, no departure still on the runway,
 * no arrival within STUDENT_RWY_BUFFER_M of touchdown or landing. `why` is the controller's reason in English.
 */
export function runwayForStudent(agents: Agent[], plan: any, studentS: number | null): { available: boolean; why: string } {
  const liftS = plan.d.dep[Math.min(2, plan.d.dep.length - 1)] ?? 0;
  const ahead = agents.find((a) => a.stage === 'hold' || (a.stage === 'out' && studentS !== null && a.s > studentS));
  if (ahead) return { available: false, why: `number two, traffic ${ahead.type} holding short ahead of you departing first` };
  const rolling = agents.find((a) => a.stage === 'dep' && a.s < liftS);
  if (rolling) return { available: false, why: `traffic ${rolling.type} departing` };
  let best: { a: Agent; rem: number } | null = null;
  for (const a of agents) if (a.stage === 'arr' && blocksRunway(plan, a, STUDENT_RWY_BUFFER_M)) {
    const rem = remainingM(plan, a);
    if (!best || rem < best.rem) best = { a, rem };
  }
  const tg = agents.find((a) => blocksRunway(plan, a, 0) && a.stage === 'loop');
  if (!best && tg) return { available: false, why: `traffic ${tg.type} on the runway, touch and go` };
  if (best) {
    const leg = legOf(best.a, plan);
    const nm = Math.max(0, best.rem / 1852);
    const where = best.rem <= 0 ? 'landing' : leg === 'final' ? `on ${nm < 1.5 ? 'short' : `${Math.round(nm)} mile`} final` : `on ${leg}`;
    return { available: false, why: `traffic ${best.a.type} ${where}` };
  }
  return { available: true, why: '' };
}

/** Right before an AI aircraft's takeoff clearance is said: is the runway still free for it? */
export function runwayFreeForAI(agents: Agent[], plan: any, id: string, studentRwy: boolean): boolean {
  if (studentRwy) return false;
  const liftS = plan.d.dep[Math.min(2, plan.d.dep.length - 1)] ?? 0;
  return !agents.some((a) => a.id !== id && (blocksRunway(plan, a, RWY_BUFFER_M) || (a.stage === 'dep' && a.s < liftS)));
}

const EXTENDABLE = ['full', 'saya', 'follow', 'entry45', 'dwjoin', 'crossmid'];

/**
 * The same aircraft switched onto the extended-downwind path (base turn ~1.3 NM later), or null when it cannot be:
 * not on the downwind (before its base turn), too far out to matter, or another inbound aircraft right behind it
 * would end up overtaking it.
 */
function extendDownwind(plan: any, o: Agent, agents: Agent[], look: number, studentRem: number | null): Agent | null {
  const E = plan.arrV?.extend;
  if (o.stage !== 'arr' || o.ext || !E || !EXTENDABLE.includes(o.flavor)) return null;
  const P = planOf(plan, o);
  const vm: number | undefined = P === plan ? plan.mid : P.mid;
  if (vm === undefined || P.final !== vm + 2) return null;
  const d = P.d.arr;
  const rem = d[P.td] - o.s;
  // on the downwind: from its start (shared path) or from the join point (other entries), until shortly before the base turn
  const from = P === plan ? d[plan.down] : d[vm] - 300;
  if (o.s < from || o.s > d[vm + 1] - 200 || rem > look) return null;
  const s2 = E.d.arr[E.mid] + (o.s - d[vm]);
  const rem2 = E.d.arr[E.td] - s2;
  const behind = (r: number) => r > rem && r < rem2 + ARR_SEP_M;
  if (agents.some((x) => x.id !== o.id && x.stage === 'arr' && behind(remainingM(plan, x)))) return null;
  if (studentRem !== null && behind(studentRem)) return null;
  const cleared = (plan.events[`arr:${o.flavor}`] || []).some((e: any) => e.stage === 'arr' && e.key === 'arr_mid' && o.fired.includes(`arr:${e.idx}`));
  const passed = (plan.events['arr:extend'] || []).filter((e: any) => e.stage === 'arr' && e.idx <= E.mid).map((e: any) => `arr:${e.idx}`);
  return { ...o, flavor: 'extend', s: s2, ext: cleared ? 'cleared' : 'new', fired: [...o.fired.filter((f) => !f.startsWith('arr:')), 'arr:0', ...passed] };
}

/** True when a new departure may appear at the ramp (no inbound aircraft on the shared segment, nobody at the ramp). */
export function rampFree(agents: Agent[], plan: any) {
  const waitS = plan.d.in[plan.wait];
  return !agents.some((a) => (a.stage === 'out' && a.s < 90) || (a.stage === 'in' && a.s > waitS - 1));
}

export function newAgent(plan: any, kind: 'dep' | 'arr' | 'ovf', ac: any, s = 0, silentStart = false, flavor = 'std'): Agent {
  const stage: Stage = kind === 'dep' ? 'out' : kind;
  const P = planOf(plan, { kind, flavor });
  const p = posAt(P[stage], P.d[stage], s);
  return {
    id: `${ac.cs}-${Date.now()}`, cs: ac.cs, type: ac.type, voice: ac.voice, kind, flavor, laps: 0, stage, s,
    fired: silentStart ? [`${stage}:0`] : [], holdUntil: 0, hotFrom: 0, hotUntil: 0,
    pos: { lat: p.lat, lon: p.lon, hdg: p.hdg, alt: p.alt },
  };
}

/** Advance every aircraft by dt simulated seconds. studentS = student's distance along the taxi-out lane (or null). */
/**
 * studentRwy: the runway is promised to the student (no new AI takeoff clearance); studentOcc: the student is physically
 * on it / on short final (an AI that already heard its clearance waits too); studentRem: student inbound to the same
 * runway, metres to touchdown (AI arrivals sequence behind them).
 */
export function stepAgents(agents: Agent[], plan: any, dt: number, now: number, studentS: number | null, studentRwy = false,
  studentOcc: boolean = studentRwy, studentRem: number | null = null, studentWaiting = false) {
  const events: TrafficEvent[] = [];
  const outEnd = plan.d.out[plan.d.out.length - 1];
  const conflictS = plan.d.out[plan.conflict];
  const waitS = plan.d.in[plan.wait];
  // The runway is occupied by an aircraft on short final / landing roll, or by a departure that has not lifted off yet
  const liftS = plan.d.dep[Math.min(2, plan.d.dep.length - 1)] ?? 0;
  // (an arrival counts from ~2 km before the final fix: a departure needs time to roll and clear before it lands)
  // Also busy when another aircraft was already cleared at the hold line and is about to roll (checked per aircraft below)
  // The student cleared for takeoff (until airborne) occupies the runway too
  const runwayBusyFor = (id: string) => studentRwy || agents.some((a) => a.id !== id && (
    blocksRunway(plan, a, RWY_BUFFER_M) || (a.stage === 'dep' && a.s < liftS) ||
    (a.stage === 'hold' && a.fired.includes('hold:h'))));
  const laneBusy = agents.some((a) => a.stage === 'out' && a.s < conflictS + GAP_M) || (studentS !== null && studentS < conflictS + GAP_M);
  // An arriving aircraft past its wait point is using the shared ramp segment: departures stay at the ramp
  // (one still stopped AT the wait point is giving way to them, so it does not count: otherwise both wait forever)
  const inboundOnShared = agents.some((a) => a.stage === 'in' && a.s > waitS + 0.5);
  const evList = (a: Agent) => plan.events[`${a.kind}:${a.flavor}`] || [];
  // One-off radio calls that keep what an aircraft does and what is said on the radio in step
  const say = (a: Agent, tag: string, key: string, fac: string, giveWay = false) => {
    if (a.fired.includes(tag)) return;
    a.fired = [...a.fired, tag];
    events.push({ agent: a, key, fac, giveWay, at: now });
  };
  const fire = (a: Agent, stage: Stage, idx: number | undefined) => {
    const tag = `${stage}:${idx ?? 'h'}`;
    if (a.fired.includes(tag)) return;
    const ev = evList(a).find((e: any) => e.stage === stage && (stage === 'hold' || e.idx === idx));
    a.fired = [...a.fired, tag];
    if (ev) {
      if (ev.key === 'arr_gnd' && a.giveWay) a.fired = [...a.fired, 'yield:in'];   // that call already says "give way"
      // downwind extended for a departure after the landing clearance: "turn base now" (the clearance still stands)
      const key = ev.key === 'arr_ext2' && a.ext === 'cleared' ? 'arr_base_now' : ev.key;
      events.push({ agent: a, key, fac: ev.fac, giveWay: a.giveWay, idx: stage === 'hold' ? undefined : idx, at: now });
    }
  };

  // Tower extends a downwind arrival ("extend downwind, I'll call your base") so a departure waiting at the hold line
  // (an AI aircraft or the student) can go before it, instead of holding it until everybody has landed.
  const waitingDep = agents.find((a) => a.stage === 'hold' && !a.fired.includes('hold:h') && evList(a).some((e: any) => e.stage === 'hold' && e.fac === 'Tower'));
  const studentWaits = studentWaiting && !agents.some((a) => a.stage === 'hold');
  const E = plan.arrV?.extend;
  if ((waitingDep || studentWaits) && E && E.mid !== undefined && !studentRwy && !agents.some((a) => a.stage === 'dep' && a.s < liftS)) {
    const buf = waitingDep ? RWY_BUFFER_M : STUDENT_RWY_BUFFER_M;
    if (agents.some((a) => blocksRunway(plan, a, buf))) {
      const extended = agents.map((o) => {
        const x = extendDownwind(plan, o, agents, buf + EXT_LOOK_M, studentRem);
        if (x) say(x, 'ext:dep', 'arr_ext_dep', 'Tower');
        return x || o;
      });
      agents = extended;
    }
  }

  const rejoined: number[] = [];   // remaining distance of aircraft that re-joined the pattern during this very step
  const next = agents.map((orig) => {
    const a: Agent = { ...orig };
    const PL = planOf(plan, orig);
    const path = pathOf(a.stage);
    const cd = PL.d[path];
    const here = posAt(PL[path], cd, a.s);
    // takeoff roll: a light aircraft accelerates briskly (the path's speed ramp from 0 kt alone would take over a minute)
    const step = (a.stage === 'dep' && a.s < liftS ? Math.max(here.spd, 35) : here.spd) * 0.5144 * dt;
    if (a.stage === 'out') {
      let limit = outEnd;
      for (const o of agents) if (o.id !== a.id && (o.stage === 'out' || o.stage === 'hold') && o.s > a.s) limit = Math.min(limit, o.s - GAP_M);
      if (studentS !== null && studentS > a.s) limit = Math.min(limit, studentS - GAP_M);
      if (a.s < conflictS && inboundOnShared) limit = Math.min(limit, a.s);
      // A new departure stays at the ramp until its taxi call has actually been heard (it rolls only afterwards)
      const callPending = !a.fired.includes('out:0') || a.awaitCall || now < a.holdUntil;
      // safety (> the 30 s the call may wait for a free frequency): withdraw the call and ask again, never roll unheard
      if (a.awaitCall && now > (a.callAt ?? now) + 35000) { a.awaitCall = false; a.fired = a.fired.filter((f) => f !== 'out:0'); }
      if (!callPending) a.s = Math.max(a.s, Math.min(limit, a.s + step));
      // Held at the ramp for an inbound aircraft: Ground must say so (after its taxi call), and release it afterwards
      const yielding = a.s < conflictS && inboundOnShared;
      if (a.fired.includes('out:0')) {
        if (yielding) say(a, 'yield:out', 'gnd_hold_out', 'Ground', true);
        else if (a.fired.includes('yield:out')) say(a, 'resume:out', 'gnd_resume_out', 'Ground');
      }
      if (a.s >= outEnd - 1) { a.stage = 'hold'; a.holdUntil = now + HOLD_DEFAULT_MS; }
    } else if (a.stage === 'hold') {
      // The takeoff clearance is only given when the runway is really free; otherwise "hold short, traffic ..."
      const holdEv = evList(a).find((e: any) => e.stage === 'hold');
      const rwyClear = !runwayBusyFor(a.id);
      if (!a.fired.includes('hold:h')) {
        if (rwyClear) {
          if (a.fired.includes('hold:wait') && holdEv?.key === 'dep_twr') {
            a.fired = [...a.fired, 'hold:h'];
            events.push({ agent: a, key: 'dep_twr_hw', fac: holdEv.fac, hold: true });
            a.awaitCall = true; a.callAt = now;
          } else {
            const before = events.length;
            fire(a, 'hold', undefined);
            if (events.length > before) { events[events.length - 1].hold = true; a.awaitCall = true; a.callAt = now; }
          }
        } else if (holdEv && holdEv.fac !== 'CTAF') {
          // The reason Tower gives must be the real one: somebody departing (the student or an AI) or traffic on final
          const departing = studentRwy || agents.some((o) => o.id !== a.id && o.stage === 'dep' && o.s < liftS);
          say(a, 'hold:wait', departing ? 'twr_hold_dep' : 'twr_hold', holdEv.fac);
        }
      }
      // Safety: the clearance never got on the air (frequency busy too long) -> withdraw it and ask again later,
      // never roll on a clearance nobody heard
      if (a.awaitCall && now > (a.callAt ?? now) + 40000) { a.awaitCall = false; a.fired = a.fired.filter((f) => f !== 'hold:h'); }
      // Once the clearance was heard the aircraft rolls (it was checked against the traffic right before it was said);
      // it only waits if somebody is physically on the runway
      const occupied = studentOcc || agents.some((o) => o.id !== a.id && ((o.stage === 'dep' && o.s < liftS)
        || (o.stage === 'arr' && o.s >= planOf(plan, o).d.arr[planOf(plan, o).final])));
      // Cleared but still at the line (it had to wait) and an arrival is now too close: Tower cancels the clearance
      // (it is cleared again once the runway is free)
      const late = agents.some((o) => o.id !== a.id && o.stage === 'arr' && remainingM(plan, o) <= ROLL_MIN_M);
      if (a.fired.includes('hold:h') && !a.awaitCall && late) {
        if (holdEv?.fac === 'Tower' && !a.fired.includes('hold:cx')) {
          a.fired = [...a.fired.filter((f) => f !== 'hold:h'), 'hold:wait', 'hold:cx'];
          events.push({ agent: a, key: 'twr_cancel_tko', fac: 'Tower', at: now });
        }   // otherwise (CTAF / already cancelled once) it simply waits for the arrival to land
      } else if (a.fired.includes('hold:h') && now >= a.holdUntil && !occupied && !a.awaitCall) { a.stage = 'dep'; a.s = 0; }
    } else if (a.stage === 'in') {
      let limit = a.s <= waitS && laneBusy ? waitS : cd[cd.length - 1];
      // Queue behind the aircraft ahead on the taxi-in route
      for (const o of agents) if (o.id !== a.id && o.stage === 'in' && o.s > a.s) limit = Math.min(limit, o.s - GAP_M);
      limit = Math.max(a.s, limit);
      a.s = Math.min(limit, a.s + step);
      // Stopped to give way: Ground must have said so (the first call already does when giveWay was set on entry)
      const stopped = a.s >= waitS - 1 && a.s <= waitS && laneBusy;
      if (stopped) { a.giveWay = true; say(a, 'yield:in', 'gnd_hold', 'Ground', true); }
      else if (a.fired.includes('yield:in') && !laneBusy) say(a, 'resume:in', 'gnd_resume_in', 'Ground');
      if (a.s >= cd[cd.length - 1]) a.stage = 'done';
    } else {
      let top = cd[cd.length - 1];
      if (a.stage === 'arr') {
        // Sequencing: stay at least ARR_SEP_M (distance to touchdown) behind any aircraft that is closer to landing,
        // whichever entry it flies (the aircraft slows to the leader's pace instead of overtaking)
        const myTd = PL.d.arr[PL.td];
        for (const o of agents) if (o.id !== a.id && o.stage === 'arr') {
          const remO = remainingM(plan, o);
          if (remO < myTd - a.s || (remO === myTd - a.s && o.id < a.id)) top = Math.min(top, myTd - (remO + ARR_SEP_M));
        }
        if (studentRem !== null && studentRem <= myTd - a.s) top = Math.min(top, myTd - (studentRem + ARR_SEP_M));
      }
      a.s = Math.max(a.s, Math.min(cd[cd.length - 1], a.s + step, top));
      if (a.stage === 'arr' && a.laps < 1 && (a.flavor === 'touchgo' || a.flavor === 'goaround') && a.s >= PL.d.arr[PL.td]) {
        a.stage = 'loop'; a.s = 0; a.laps += 1;                 // touch-and-go / go-around: back to the downwind
      } else if (a.stage === 'loop' && a.s >= cd[cd.length - 1]) {
        // Re-join the pattern only when there is room in the sequence; otherwise keep holding at the end of the circuit
        const reRem = PL.d.arr[PL.td] - PL.d.arr[PL.down];
        const crowded = agents.some((o) => o.id !== a.id && o.stage === 'arr' && Math.abs(remainingM(plan, o) - reRem) < ARR_SEP_M + 800)
          || rejoined.some((r) => Math.abs(r - reRem) < ARR_SEP_M + 800)
          || (studentRem !== null && Math.abs(studentRem - reRem) < ARR_SEP_M + 800);
        if (!crowded) { a.stage = 'arr'; a.s = PL.d.arr[PL.down]; rejoined.push(reRem); }
      } else if (a.s >= cd[cd.length - 1]) {
        if (a.stage === 'dep' || a.stage === 'ovf') a.stage = 'done';
        else { a.stage = 'in'; a.s = 0; a.giveWay = laneBusy; }
      }
    }
    // Phase transmissions when an aircraft reaches a waypoint
    if (a.stage !== 'hold' && a.stage !== 'done') {
      const c2 = PL.d[a.stage];
      for (const e of evList(a)) if (e.stage === a.stage && c2[e.idx] <= a.s + 0.5) {
        const before = events.length;
        fire(a, a.stage, e.idx);
        // first taxi call: the aircraft waits for it (released when the call is heard, or cannot be)
        if (a.stage === 'out' && e.idx === 0 && events.length > before) { events[events.length - 1].hold = true; a.awaitCall = true; a.callAt = now; }
      }
    }
    const pp = pathOf(a.stage === 'done' ? 'dep' : a.stage);
    const p = posAt(PL[pp], PL.d[pp], a.s);
    if (a.stage !== 'done') a.pos = { lat: p.lat, lon: p.lon, hdg: p.hdg, alt: p.alt };
    return a;
  }).filter((a) => a.stage !== 'done');
  return { agents: next, events };
}
