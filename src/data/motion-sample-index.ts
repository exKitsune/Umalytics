import type {MotionSample,RunnerMotion} from './race-motion';

/** A paired comparison needs only these values. A matched trace has one
 * exact trajectory, so its alternate velocities can stay in numeric columns
 * until a consumer reads an interval. The displayed path is always complete. */
export type ComparisonSample=Pick<MotionSample,'time'|'selfActual'|'targetActive'|'currentSpeedDelta'|
  'acceleration'|'accelerationRange'|'constrained'|'intervalConstrained'|'intervalFree'|'reasons'>;
/** The dense trace holds the preceding tick through the next interval.
 * Expose scalar reads only for paths with fully known inputs. */
export interface KnownTrace {
  speedAt(index:number):number;
  freeAt(index:number):number;
  targetAt(index:number):number;
  currentAt(index:number):number;
}
export interface TraceComparison {
  readonly known?:KnownTrace;
  timeline: MotionSample[];
  at(index:number):ComparisonSample;
  /** For interval scans. Only two adjacent samples are live at a time. */
  cursor?():(index:number)=>ComparisonSample;
  speedAt(index:number):number;
}
/** Inferred comparisons retain all three estimates at the exact same
 * times. Unchanged points share the original chart, including missing data. */
export interface InferredComparison {
  baseline:MotionSample[];
  samples:ComparisonSample[];
}
export type ComparisonPath=RunnerMotion|TraceComparison|InferredComparison;
export const timelineOf=(path:ComparisonPath)=>'timeline' in path?path.timeline:'baseline' in path?path.baseline:path.samples;

/** First sample reaching a window boundary on the time-ordered path. */
export function firstSampleAt(samples:readonly {time:number}[],time:number){
  let lo=0,hi=samples.length;
  while(lo<hi){
    const mid=(lo+hi)>>>1;
    if(samples[mid].time<time)lo=mid+1;else hi=mid;
  }
  return lo;
}

const indices=new WeakMap<RunnerMotion,ReadonlyMap<number,MotionSample>>();
/** Trace comparisons use the same ticks, including the interpolated finish.
 * Inferred paths may have different schedules, so retain exact time matching.
 * Only hold the two endpoints of the current interval. Use at() to keep a value. */
export function pairedSamples(timeline:MotionSample[],other:ComparisonPath):(index:number)=>ComparisonSample|undefined {
  if('timeline' in other){
    if(other.timeline!==timeline)throw new Error('Comparison belongs to another motion path.');
    return other.cursor?.()??other.at;
  }
  if('baseline' in other){
    if(other.baseline!==timeline)throw new Error('Comparison belongs to another motion path.');
    return i=>other.samples[i];
  }
  if(timeline===other.samples)return i=>timeline[i];
  let index=indices.get(other);
  if(!index){index=new Map(other.samples.map(sample=>[sample.time,sample]));indices.set(other,index);}
  return i=>index.get(timeline[i].time);
}
