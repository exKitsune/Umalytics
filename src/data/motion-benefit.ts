import {type KnownTrace,type ComparisonSample,firstSampleAt,pairedSamples,timelineOf,type ComparisonPath} from './motion-sample-index';
import type { MotionBand,MotionSample } from './race-motion';

function unresolved(sample:ComparisonSample|undefined){
  if(sample)for(let i=0;i<sample.reasons.length;i++)if(sample.reasons[i].startsWith('Skill '))return true;
  return false;
}
const channels=['min','mid','max'] as const;
const zero=():MotionBand=>({min:0,mid:0,max:0});
const envelope=(v:MotionBand):MotionBand=>({min:Math.min(v.min,v.mid,v.max),mid:v.mid,max:Math.max(v.min,v.mid,v.max)});
export interface LaneMovementGain {
  distance:MotionBand|null;time:MotionBand|null;
  otherDistance:MotionBand|null;otherTime:MotionBand|null;
  otherLabel:'Acceleration'|'Speed effects'|'Other effects'|null;
}
export interface MotionBenefit {
  distance:MotionBand|null;time:MotionBand|null;
  activeDistance:MotionBand|null;carryoverDistance:MotionBand|null;carryoverTime:MotionBand|null;
  speedPotentialDistance:MotionBand|null;
  blockedDistance:MotionBand|null;duration:number;assessedDuration:number;coverage:number;
  carryoverComplete:boolean;carryoverEfficiency:number|null;reasons:string[];
  laneMovement?:LaneMovementGain;
}

const exactBand=(value:number):MotionBand=>({min:value,mid:value,max:value});
/** Matched ticks have no scenario spread. Accumulate directly from the
 * numeric columns, including the truncated final interval. Leave missing
 * inputs and unaligned samples to the general integrator. */
function exactBenefit(timeline:MotionSample[],actual:KnownTrace|null,baseline:KnownTrace,speed:KnownTrace|null,
                      windows:{start:number;end:number}[],potential:MotionBand|null):MotionBenefit{
  let distance=0,time=0,direct=0,carry=0,carryTime=0,blocked=0,duration=0,tail=false,any=false;
  const ordered=windows.length<2?windows:windows.slice().sort((a,b)=>a.start-b.start);
  let window=0;
  for(let i=Math.max(1,firstSampleAt(timeline,(ordered[0]?.start??Infinity)-1e-8));i<timeline.length;i++){
    const p=timeline[i-1],q=timeline[i],dt=q.time-p.time;
    if(dt<=0)continue;
    const start=p.time+1e-8;
    while(window<ordered.length&&start>=ordered[window].end)window++;
    const active=window<ordered.length&&start>=ordered[window].start;
    if(active){duration+=dt;tail=true;}
    if(!tail){
      if(window===ordered.length)break;
      i=Math.max(i,firstSampleAt(timeline,ordered[window].start-1e-8)-1);
      continue;
    }
    any=true;
    const full=actual?actual.speedAt(i-1):q.intervalConstrained!.mid,base=baseline.speedAt(i-1),delta=full-base,gained=delta*dt;
    const freeDelta=(actual?actual.freeAt(i-1):q.intervalFree!.mid)-baseline.freeAt(i-1);
    distance+=gained;
    if(base>0)time-=gained/base;
    blocked+=Math.max(0,freeDelta-delta)*dt;
    const speedDelta=speed?Math.max(0,full-(speed===baseline?base:speed.speedAt(i-1))):0;
    let applied=0;
    if(active&&speed&&speedDelta>0){
      const target=speed.targetAt(i-1),bonus=Math.max(0,(actual?actual.targetAt(i-1):p.targetActive!.mid)-target);
      const current=actual?actual.currentAt(i-1):p.currentSpeedDelta;
      applied=Math.max(0,current-speed.currentAt(i-1))+Math.max(0,Math.min(bonus,full-current-target));
    }
    const retained=Math.max(0,Math.min(delta,speedDelta-applied))*dt;
    carry+=retained;direct+=gained-retained;
    if(base>0)carryTime-=retained/base;
    if(!active&&Math.abs((actual?actual.speedAt(i):q.constrained!.mid)-baseline.speedAt(i))<1e-5)tail=false;
  }
  return {distance:any?exactBand(distance):null,time:any?exactBand(time):null,activeDistance:any?exactBand(direct):null,
    carryoverDistance:any?exactBand(carry):null,carryoverTime:any?exactBand(carryTime):null,blockedDistance:any?exactBand(blocked):null,
    speedPotentialDistance:potential,duration,assessedDuration:duration,coverage:duration>0?1:0,carryoverComplete:true,
    carryoverEfficiency:duration>0&&potential&&potential.mid>.0001?Math.max(0,carry)/potential.mid:null,reasons:[]};
}

/** Paired paths keep the same recorded race context. Only the chosen effects
 * change. Acceleration's entire head start is direct gain. The speed-only
 * comparison keeps selected acceleration on and isolates speed carryover. */
export function measureMotionBenefit(withSkill:ComparisonPath,without:ComparisonPath,windows:{start:number;end:number}[],speedWithout:ComparisonPath|null=without,speedPotentialDistance:MotionBand|null=null):MotionBenefit {
  const timeline=timelineOf(withSkill);
  if('timeline' in without&&without.timeline===timeline&&without.known&&
     (!('timeline' in withSkill)||withSkill.known)&&
     (!speedWithout||'timeline' in speedWithout&&speedWithout.timeline===timeline&&speedWithout.known)){
    // The lane split compares two alternatives on this same timeline.
    return exactBenefit(timeline,'timeline' in withSkill?withSkill.known!:null,without.known,speedWithout?.known??null,windows,speedPotentialDistance);
  }
  const distance=zero(),time=zero(),direct=zero(),carry=zero(),carryTime=zero(),blocked=zero();
  const actual=pairedSamples(timeline,withSkill),baseline=pairedSamples(timeline,without);
  const speedBaseline=speedWithout===without?baseline:speedWithout?pairedSamples(timeline,speedWithout):null;
  // A trace has a single exact velocity, so the three scenario integrals
  // coincide. Inference still evaluates each uncertainty channel.
  const exact='timeline' in without&&(!speedWithout||'timeline' in speedWithout);
  const scenarios=exact?['mid'] as const:channels;
  const first=windows.reduce((start,w)=>Math.min(start,w.start),Infinity);
  const lastEnd=windows.reduce((end,w)=>Math.max(end,w.end),-Infinity);
  let duration=0,assessed=0,tailOpen=false,carryoverComplete=true,any=false;
  const reasons=new Set<string>();
  // Keep the preceding bracket to preserve the existing boundary epsilon.
  for(let i=Math.max(1,firstSampleAt(timeline,first-1e-8));i<timeline.length;i++){
    const start=timeline[i-1].time,dt=timeline[i].time-start;
    if(!tailOpen&&start+1e-8>=lastEnd)break;
    if(dt<=0)continue;
    let active=false;
    for(let j=0;j<windows.length;j++){
      const w=windows[j];
      if(w.start<=start+1e-8&&w.end>start+1e-8){active=true;break;}
    }
    if(active){duration+=dt;tailOpen=true;}
    if(!tailOpen)continue;
    const p=actual(i-1)!,q=actual(i)!,u=baseline(i-1),v=baseline(i);
    const su=speedBaseline===baseline?u:speedBaseline?.(i-1),sv=speedBaseline===baseline?v:speedBaseline?.(i);
    const missing=unresolved(p)||unresolved(q)||unresolved(u)||unresolved(v)||
      (speedBaseline!==baseline&&(unresolved(su)||unresolved(sv)));
    const valid=!missing&&p.constrained&&q.constrained&&u?.constrained&&v?.constrained&&q.intervalConstrained&&v.intervalConstrained&&q.intervalFree&&v.intervalFree&&(!speedBaseline||su?.constrained&&sv?.constrained&&sv.intervalConstrained);
    if(!valid){
      carryoverComplete=false;
      for(const reason of [p,q,u,v,su,sv].flatMap(s=>s?.reasons??[]))reasons.add(reason);
      reasons.add('A missing interval prevents tracing the full speed advantage.');
      // Do not resurrect a tail after both paths re-anchor at a missing sample.
      if(!active)tailOpen=false;
      continue;
    }
    any=true;if(active)assessed+=dt;
    let rejoined=true;
    for(let scenario=0;scenario<scenarios.length;scenario++){
      const c=scenarios[scenario];
      rejoined&&=Math.abs(q.constrained![c]-v!.constrained![c])<1e-5;
      const full=q.intervalConstrained![c],base=v!.intervalConstrained![c],delta=full-base;
      const freeDelta=q.intervalFree![c]-v!.intervalFree![c];
      const gained=delta*dt;
      distance[c]+=gained;
      // Equivalent travel time for this fixed interval, not changed finish time.
      if(base>0)time[c]-=gained/base;
      blocked[c]+=Math.max(0,freeDelta-delta)*dt;
      const speedDelta=sv?.intervalConstrained?Math.max(0,full-sv.intervalConstrained[c]):0;
      let applied=0;
      if(active&&speedDelta>0&&p.targetActive&&su?.targetActive){
        const immediate=p.currentSpeedDelta-su.currentSpeedDelta;
        const self=full-p.currentSpeedDelta;
        const targetBonus=Math.max(0,p.targetActive[c]-su.targetActive[c]);
        applied=Math.max(0,immediate)+Math.max(0,Math.min(targetBonus,self-su.targetActive[c]));
      }
      // Interactions are allocated once: speed carryover is bounded by the
      // joint benefit; the remaining gain includes the acceleration head start.
      const retained=Math.max(0,Math.min(delta,speedDelta-applied))*dt;
      carry[c]+=retained;direct[c]+=gained-retained;
      if(base>0)carryTime[c]-=retained/base;
    }
    if(!active&&rejoined)tailOpen=false;
  }
  if(exact)for(const result of [distance,time,direct,carry,carryTime,blocked])result.min=result.max=result.mid;
  const coverage=duration>0?Math.min(1,assessed/duration):0;
  // No arbitrary percentage for a zero denominator or incomplete advantage.
  const efficiency=coverage>=.999&&carryoverComplete&&speedPotentialDistance&&speedPotentialDistance.mid>.0001?Math.max(0,carry.mid)/speedPotentialDistance.mid:null;
  return {distance:any?envelope(distance):null,time:any?envelope(time):null,activeDistance:any?envelope(direct):null,
    carryoverDistance:any?envelope(carry):null,carryoverTime:any?envelope(carryTime):null,blockedDistance:any?envelope(blocked):null,
    speedPotentialDistance,duration,assessedDuration:assessed,coverage,carryoverComplete,carryoverEfficiency:efficiency,reasons:[...reasons]};
}
