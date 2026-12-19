// Ambient traffic simulation for the ATC Trainer: each aircraft lives a full, coherent life
// (ramp → taxi → hold short queue → takeoff → away, or 10 mi → pattern → landing → exit → taxi in).
import { distM, bearing, RoutePt } from './atcRoute';

export type Stage = 'out' | 'hold' | 'dep' | 'arr' | 'in' | 'loop' | 'ovf' | 'done';
export interface Agent {
  id: string; cs: string; type: string; voice: string; kind: 'dep' | 'arr' | 'ovf'; flavor: string; laps: number;
  stage: Stage; s: number; fired: string[]; holdUntil: number;
  giveWay?: boolean; hotFrom: number; hotUntil: number; blinkUntil?: number;
  pos: { lat: number; lon: number; hdg: number; alt: number };
}
export interface TrafficEvent { agent: Agent; key: string; fac: string; giveWay?: boolean }

const GAP_M = 70;            // queue spacing behind another aircraft on the taxiway
const HOLD_DEFAULT_MS = 9000; // time at the hold short when nobody hears the Tower exchange

export function cumDist(path: RoutePt[]) {
  const c = [0];
  for (let i = 1; i < path.length; i++) c.push(c[i - 1] + distM(path[i - 1], path[i]));
  return c;
}

export function preparePlan(plan: any) {
  const d: any = {};
  for (const k of ['out', 'dep', 'arr', 'in', 'loop', 'ovf']) d[k] = cumDist(plan[k]);
  return { ...plan, d };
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

/** True when a new departure may appear at the ramp (no inbound aircraft on the shared segment, nobody at the ramp). */
export function rampFree(agents: Agent[], plan: any) {
  const waitS = plan.d.in[plan.wait];
  return !agents.some((a) => (a.stage === 'out' && a.s < 90) || (a.stage === 'in' && a.s > waitS - 1));
}

export function newAgent(plan: any, kind: 'dep' | 'arr' | 'ovf', ac: any, s = 0, silentStart = false, flavor = 'std'): Agent {
  const stage: Stage = kind === 'dep' ? 'out' : kind;
  const p = posAt(plan[stage], plan.d[stage], s);
  return {
    id: `${ac.cs}-${Date.now()}`, cs: ac.cs, type: ac.type, voice: ac.voice, kind, flavor, laps: 0, stage, s,
    fired: silentStart ? [`${stage}:0`] : [], holdUntil: 0, hotFrom: 0, hotUntil: 0,
    pos: { lat: p.lat, lon: p.lon, hdg: p.hdg, alt: p.alt },
  };
}

/** Advance every aircraft by dt simulated seconds. studentS = student's distance along the taxi-out lane (or null). */
export function stepAgents(agents: Agent[], plan: any, dt: number, now: number, studentS: number | null) {
  const events: TrafficEvent[] = [];
  const outEnd = plan.d.out[plan.d.out.length - 1];
  const finalS = plan.d.arr[plan.final];
  const conflictS = plan.d.out[plan.conflict];
  const waitS = plan.d.in[plan.wait];
  const runwayBusy = agents.some((a) => a.stage === 'arr' && a.s >= finalS);
  const laneBusy = agents.some((a) => a.stage === 'out' && a.s < conflictS + GAP_M) || (studentS !== null && studentS < conflictS + GAP_M);
  // An arriving aircraft past its wait point is using the shared ramp segment: departures stay at the ramp
  const inboundOnShared = agents.some((a) => a.stage === 'in' && a.s > waitS - 1);
  const evList = (a: Agent) => plan.events[`${a.kind}:${a.flavor}`] || [];
  const fire = (a: Agent, stage: Stage, idx: number | undefined) => {
    const tag = `${stage}:${idx ?? 'h'}`;
    if (a.fired.includes(tag)) return;
    const ev = evList(a).find((e: any) => e.stage === stage && (stage === 'hold' || e.idx === idx));
    a.fired = [...a.fired, tag];
    if (ev) events.push({ agent: a, key: ev.key, fac: ev.fac, giveWay: a.giveWay });
  };

  const next = agents.map((orig) => {
    const a: Agent = { ...orig };
    const path = pathOf(a.stage);
    const cd = plan.d[path];
    const here = posAt(plan[path], cd, a.s);
    const step = here.spd * 0.5144 * dt;
    if (a.stage === 'out') {
      let limit = outEnd;
      for (const o of agents) if (o.id !== a.id && (o.stage === 'out' || o.stage === 'hold') && o.s > a.s) limit = Math.min(limit, o.s - GAP_M);
      if (studentS !== null && studentS > a.s) limit = Math.min(limit, studentS - GAP_M);
      if (a.s < conflictS && inboundOnShared) limit = Math.min(limit, a.s);
      a.s = Math.max(a.s, Math.min(limit, a.s + step));
      if (a.s >= outEnd - 1) { a.stage = 'hold'; a.holdUntil = now + HOLD_DEFAULT_MS; fire(a, 'hold', undefined); }
    } else if (a.stage === 'hold') {
      if (now >= a.holdUntil && !runwayBusy) { a.stage = 'dep'; a.s = 0; }
    } else if (a.stage === 'in') {
      let limit = a.s <= waitS && laneBusy ? waitS : cd[cd.length - 1];
      // Queue behind the aircraft ahead on the taxi-in route
      for (const o of agents) if (o.id !== a.id && o.stage === 'in' && o.s > a.s) limit = Math.min(limit, o.s - GAP_M);
      limit = Math.max(a.s, limit);
      a.s = Math.min(limit, a.s + step);
      if (a.s >= cd[cd.length - 1]) a.stage = 'done';
    } else {
      a.s = Math.min(cd[cd.length - 1], a.s + step);
      if (a.stage === 'arr' && a.laps < 1 && (a.flavor === 'touchgo' || a.flavor === 'goaround') && a.s >= plan.d.arr[plan.td]) {
        a.stage = 'loop'; a.s = 0; a.laps += 1;                 // touch-and-go / go-around: back to the downwind
      } else if (a.stage === 'loop' && a.s >= cd[cd.length - 1]) {
        a.stage = 'arr'; a.s = plan.d.arr[plan.down];
      } else if (a.s >= cd[cd.length - 1]) {
        if (a.stage === 'dep' || a.stage === 'ovf') a.stage = 'done';
        else { a.stage = 'in'; a.s = 0; a.giveWay = laneBusy; }
      }
    }
    // Phase transmissions when an aircraft reaches a waypoint
    if (a.stage !== 'hold' && a.stage !== 'done') {
      const c2 = plan.d[a.stage];
      for (const e of evList(a)) if (e.stage === a.stage && c2[e.idx] <= a.s + 0.5) fire(a, a.stage, e.idx);
    }
    const pp = pathOf(a.stage === 'done' ? 'dep' : a.stage);
    const p = posAt(plan[pp], plan.d[pp], a.s);
    if (a.stage !== 'done') a.pos = { lat: p.lat, lon: p.lon, hdg: p.hdg, alt: p.alt };
    return a;
  }).filter((a) => a.stage !== 'done');
  return { agents: next, events };
}
