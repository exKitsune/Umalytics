import {firstSampleAt,pairedSamples} from './motion-sample-index';
import type { Race } from './types';
import type {MotionSample} from './race-motion';
import type { RaceAnalysis } from './analytics';
import type { ReferenceData } from './reference';
import { motionEngineFor } from './motion-analysis';
import { statusHpTimeline } from './mechanics-effects';
import { effectiveStrategyCode } from './skill-details';
import { sampleCursor } from './effect-sampling';
import { preparedFor } from '../analysis/prepared';

export interface StatusModeImpact {
  source?: 'simulation';
  kind: string; intervals: number; duration: number;
  reachableExtraDistance: number | null; reachableExtraTime: number | null; reachableExtraHp: number | null;
  assessedReachableExtraDistance: number | null; assessedReachableExtraTime: number | null; assessedReachableExtraHp: number | null;
  assessedDuration: number; coverage: number; carryoverDuration: number; complete: boolean;
  reachableRange: { distance: [number, number]; time: [number, number]; hp: [number, number] | null } | null;
  detail: string;
  hills?:StatusModeHillImpact[];
}
export interface StatusModeHillImpact {
  distanceStart:number;distanceEnd:number;duration:number;carryoverDuration:number;
  distance:number|null;time:number|null;hp:number|null;complete:boolean;
}
const modeDetail='Shared ideal-engine comparison removes all episodes of this inferred mode together, preserving the full-path calibrated section quantile and every resolved skill/status/field schedule. Actual acceleration/deceleration and neighborhood caps limit reachable gain; this is not target-ceiling area. Assessed carryover continues only while paired paths remain different and known; unknown gaps are not bridged. Coverage measures active candidate windows; complete also requires a known recovery tail. Positive distance/time means gained reference travel/equivalent local time, negative means lost; HP is extra spent, negative means saved. Endpoint ranges are conditional common scenarios, not guaranteed bounds. Recorded progress, HP and field schedules remain fixed: this is a reference comparison, not causal finish-time gain, and different mode/skill totals are not independent additive credits.';
const kinds = new Set(['pace-up', 'pace-down', 'speed-up', 'overtake', 'downhill-mode','extra-pace-up','dueling','spot-struggle','rushed','rushed-boost']);
const cache = new WeakMap<RaceAnalysis,Map<number,Map<string,StatusModeImpact[]>>>();
function hpCost(velocity:number,direct:number,base:number,ground:number,late:number){
  const self=Math.max(0,velocity-direct);
  return 20*Math.max(0,self-base+12)**2/144*ground*late;
}

// Keep the exact numeric walk independent of the dashboard's per-hill,
// three-scenario calculations.
interface ModeHp {
  at:ReturnType<typeof sampleCursor>['at'];
  multiplier:ReturnType<typeof statusHpTimeline>;
  style:number|null;kind:string;
  base:number;factor:number;lateStart:number;late:number;
  current:Float64Array;
}
function measureMode(samples:MotionSample[],speeds:Float64Array,windows:[number,number][],hp?:ModeHp){
  let cost=0,known=!!hp;
  let assessed=0,carryover=0,distance=0,time=0,any=false,tail=false,complete=true,window=0;
  for(let i=Math.max(1,firstSampleAt(samples,windows[0][0]));i<samples.length;i++){
    const a=samples[i-1],b=samples[i],dt=b.time-a.time,mid=(a.time+b.time)/2;
    while(window<windows.length&&mid>=windows[window][1])window++;
    if(!tail&&window===windows.length)break;
    const active=window<windows.length&&mid>=windows[window][0];
    if(!active&&!tail){
      i=Math.max(i,firstSampleAt(samples,windows[window][0])-1);
      continue;
    }
    if(dt<=0||dt>2||!a.constrained||!b.constrained){complete=false;tail=false;continue;}
    const speed=(a.constrained.mid+b.constrained.mid)/2,other=(speeds[i-1]+speeds[i])/2;
    const gain=(speed-other)*dt;
    distance+=gain;time+=gain/Math.max(.001,speed);
    if(hp&&known){
      const sample=hp.at(mid);
      if(a.selfActual===null||b.selfActual===null||sample?.hp==null||sample.distance==null)known=false;
      else if(sample.hp>0){
        const late=sample.distance>=hp.lateStart?hp.late:1;
        const full=hpCost(speed,(a.currentSpeedDelta+b.currentSpeedDelta)/2,hp.base,hp.factor,late);
        const reduced=hpCost(other,(hp.current[i-1]+hp.current[i])/2,hp.base,hp.factor,late);
        cost+=(full*hp.multiplier(mid,hp.style)-reduced*hp.multiplier(mid,hp.style,hp.kind))*dt;
      }
    }
    if(active)assessed+=dt;else carryover+=dt;
    any=true;tail=Math.abs(b.constrained.mid-speeds[i])>.001;
  }
  return {distance,time,assessed,carryover,any,complete,hp:known?cost:null};
}

/** Lazy all-runner result data: one shared-engine excluded path per mode kind,
 * never one trajectory per episode and never an eager analyzeRace recursion. */
export function modeImpactsFor(race: Race, reference: ReferenceData | null, analysis: RaceAnalysis, runnerId: string, courseId?: number | null, summaryOnly=false): StatusModeImpact[] {
  if((analysis.source==='simulation'||analysis.source==='recorded'))return preparedFor(analysis)?.runners[runnerId]?.modes??[];
  const ready=preparedFor(analysis)?.runners[runnerId];if(ready&&(courseId==null||courseId===race.courseId))return ready.modes;
  const id = courseId ?? race.courseId ?? -1;
  let values=cache.get(analysis)?.get(id);
  if(!summaryOnly){
    let courses=cache.get(analysis);
    if(!courses)cache.set(analysis,courses=new Map());
    if(!values)courses.set(id,values=new Map());
    const cached=values.get(runnerId);if(cached)return cached;
  }
  const engine=motionEngineFor(race,reference,analysis,id);
  const runner = race.runners.find(r => r.id === runnerId), detail = analysis.runners[runnerId], course = reference?.courses[id];
  if (!runner || !detail) return [];
  const full = engine.build({ runnerId, applyInferredModes: true }).runners[runnerId], style = effectiveStrategyCode(runner, detail.skillRows), result: StatusModeImpact[] = [];
  let cursor:ReturnType<typeof sampleCursor>|undefined,hpAt:ReturnType<typeof statusHpTimeline>|undefined;
  const channels = ['min', 'mid', 'max'] as const;
  const ground = Number(race.conditions?.ground), totalDistance = race.distance ?? 0, base = 20 - (totalDistance - 2000) / 1000;
  const factor = ground === 4 ? 1.02 : ground === 3 ? course?.surface === 1 ? 1.02 : 1.01 : 1;
  const lateStart=totalDistance*2/3,guts=full.initialStats.guts;
  const late=channels.map(c=>guts?1+200/Math.sqrt(600*guts[c]):1);
  const canMeasureHp=!summaryOnly&&!!course&&race.distance===course.distance&&[1,2,3,4].includes(ground)&&!!guts;
  for (const kind of kinds) {
    // The combined rushed metric already includes its boost. Detailed
    // replays still show the boost comparison separately.
    if(summaryOnly&&kind==='rushed-boost')continue;
    const modelKind=kind+'-model';
    const windows = detail.intervals.filter(i => (i.kind === modelKind||i.evidence==='simulated'&&i.kind===kind) && i.end != null && i.end > i.start);
    if (!windows.length) continue;
    const ordered = windows.map(i => [i.start, i.end!] as [number, number]).sort((a, b) => a[0] - b[0]), union: [number, number][] = [];
    for (const window of ordered) { const last = union.at(-1); if (last && window[0] <= last[1]) last[1] = Math.max(last[1], window[1]); else union.push([...window]); }
    const duration = union.reduce((n, w) => n + w[1] - w[0], 0), options = { runnerId, applyInferredModes: true, excludeStatusKey: `kind:${kind}` };
    const exact=engine.modeSpeeds?.(runnerId,kind,full.samples);
    if(exact&&(summaryOnly||kind!=='downhill-mode')){
      const hp=canMeasureHp?{
        at:(cursor??=sampleCursor(race,runnerId)).at,multiplier:hpAt??=statusHpTimeline(detail.intervals),
        style,kind,base,factor,lateStart,late:late[1],current:exact.current
      }:undefined;
      const s=measureMode(full.samples,exact.speeds,union,hp);
      const complete=s.complete&&Math.abs(s.assessed-duration)<.0001;
      result.push({kind,intervals:windows.length,duration,assessedDuration:s.assessed,coverage:Math.min(1,s.assessed/duration),
        carryoverDuration:s.carryover,complete,reachableExtraDistance:complete&&s.any?s.distance:null,reachableExtraTime:complete&&s.any?s.time:null,
        assessedReachableExtraDistance:s.any?s.distance:null,assessedReachableExtraTime:s.any?s.time:null,
        reachableExtraHp:complete&&s.any?s.hp:null,assessedReachableExtraHp:s.any?s.hp:null,
        reachableRange:complete&&s.any?{distance:[s.distance,s.distance],time:[s.time,s.time],hp:s.hp==null?null:[s.hp,s.hp]}:null,
        detail:summaryOnly?'Local velocity comparison from the matched replay.':modeDetail});
      continue;
    }
    cursor??=sampleCursor(race,runnerId);
    hpAt??=statusHpTimeline(detail.intervals);
    const without = exact ? null : engine.compare?.(options) ?? engine.build(options).runners[runnerId];
    const totals = [0, 1, 2].map(() => ({ distance: 0, time: 0, hp: 0 }));
    let assessed = 0, carryover = 0, any = false, complete = true, hpKnown = Boolean(course && race.distance === course.distance && [1, 2, 3, 4].includes(Number(race.conditions?.ground)) && full.initialStats.guts), tail = false;
    const other = without?pairedSamples(full.samples,without):null;
    const hills=kind==='downhill-mode'?detail.hillImpacts.filter(h=>h.kind==='downhill').map(h=>({
      distanceStart:h.distanceStart,distanceEnd:h.distanceEnd,start:h.start,end:h.end,
      duration:h.start==null||h.end==null?0:union.reduce((sum,w)=>sum+Math.max(0,Math.min(w[1],h.end!)-Math.max(w[0],h.start!)),0),
      assessed:0,carryoverDuration:0,distance:0,time:0,hp:0,any:false,complete:true,hpKnown:true,
    })):[];
    let tailHill=-1,window=0;
    for (let i = Math.max(1,firstSampleAt(full.samples,union[0][0])); i < full.samples.length; i++) {
      const a = full.samples[i - 1], b = full.samples[i], dt = b.time - a.time, mid = (a.time + b.time) / 2;
      while(window<union.length&&mid>=union[window][1])window++;
      if(!tail&&window===union.length)break;
      const active=window<union.length&&mid>=union[window][0];
      if (!active && !tail) {
        i=Math.max(i,firstSampleAt(full.samples,union[window][0])-1);
        continue;
      }
      const u = other?.(i - 1), v = other?.(i);
      const sample = hpKnown||hills.length?cursor.at(mid):null;
      const hillIndex=active&&hills.length?hills.findIndex(h=>sample?.distance!=null&&sample.distance>=h.distanceStart&&sample.distance<h.distanceEnd):tailHill;
      if(active)tailHill=hillIndex;
      const hill=hills[hillIndex];
      const valid = dt > 0 && dt <= 2 && a.constrained && b.constrained && (exact||u?.constrained && v?.constrained);
      if (!valid) { complete = false; tail = false;if(hill)hill.complete=false;tailHill=-1; continue; }
      if (active) assessed += dt; else carryover += dt;
      if(hill){hill.any=true;if(active)hill.assessed+=dt;else hill.carryoverDuration+=dt;}
      any = true;
      if(a.selfActual===null||b.selfActual===null||u?.selfActual===null||v?.selfActual===null||
          sample?.hp==null||sample.distance==null)hpKnown=false;
      if(!hpKnown&&hill)hill.hpKnown=false;
      const hpActive=hpKnown&&sample!.hp!>0;
      const fullHp=hpActive?hpAt(mid,style):0,withoutHp=hpActive?hpAt(mid,style,kind):0;
      const direct=(a.currentSpeedDelta+b.currentSpeedDelta)/2;
      const directWithout=exact?(exact.current[i-1]+exact.current[i])/2:(u!.currentSpeedDelta+v!.currentSpeedDelta)/2;
      const isLate=hpActive&&sample!.distance!>=lateStart;
      // A matched trace has only one velocity. Its HP uses the midpoint
      // current-speed modifier separately from the final speed.
      let magnitude=0;
      for(let scenario=exact?1:0;scenario<(exact?2:3);scenario++){
        const c=channels[scenario],tot=totals[scenario];
        const left=exact?a.constrained!.mid:a.constrained![c],right=exact?b.constrained!.mid:b.constrained![c];
        const prior=exact?exact.speeds[i-1]:u!.constrained![c],next=exact?exact.speeds[i]:v!.constrained![c];
        magnitude=Math.max(magnitude,Math.abs(right-next));
        const speed=(left+right)/2,otherSpeed=(prior+next)/2;
        const distance=(speed-otherSpeed)*dt,time=distance/Math.max(.001,speed);
        tot.distance+=distance;tot.time+=time;
        let hp=0;
        if(hpActive){
          const multiplier=isLate?late[scenario]:1;
          hp=(hpCost(speed,direct,base,factor,multiplier)*fullHp-
            hpCost(otherSpeed,directWithout,base,factor,multiplier)*withoutHp)*dt;
          tot.hp+=hp;
        }
        if(hill&&scenario===1){hill.distance+=distance;hill.time+=time;hill.hp+=hp;}
      }
      tail = magnitude > .001;
    }
    if(exact)totals[0]=totals[2]=totals[1];
    const range = (key: 'distance' | 'time' | 'hp'): [number, number] => [Math.min(...totals.map(v => v[key])), Math.max(...totals.map(v => v[key]))];
    complete &&= Math.abs(assessed - duration) < .0001;
    result.push({ kind, intervals: windows.length, duration, assessedDuration: assessed, coverage: Math.min(1, assessed / duration), carryoverDuration: carryover, complete,
      ...(hills.length?{hills:hills.map(h=>({distanceStart:h.distanceStart,distanceEnd:h.distanceEnd,duration:h.duration,carryoverDuration:h.carryoverDuration,
        distance:h.any?h.distance:null,time:h.any?h.time:null,hp:h.any&&h.hpKnown?h.hp:null,complete:h.complete&&Math.abs(h.assessed-h.duration)<.0001}))}:{}),
      reachableExtraDistance: complete && any ? totals[1].distance : null, reachableExtraTime: complete && any ? totals[1].time : null, reachableExtraHp: complete && any && hpKnown ? totals[1].hp : null,
      assessedReachableExtraDistance: any ? totals[1].distance : null, assessedReachableExtraTime: any ? totals[1].time : null, assessedReachableExtraHp: any && hpKnown ? totals[1].hp : null,
      reachableRange: complete && any ? { distance: range('distance'), time: range('time'), hp: hpKnown ? range('hp') : null } : null,
      detail: modeDetail });
  }
  if(!summaryOnly)values!.set(runnerId, result);
  return result;
}
