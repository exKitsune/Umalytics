import type { Race } from './types';
import type { MotionBand, RunnerMotion } from './race-motion';
import { firstSampleAt } from './motion-sample-index';
import { trace } from './effect-sampling';
import { referenceDeceleration } from './mechanics-model';

type Use = { useful:number; capped:number };
const cache=new WeakMap<RunnerMotion,Map<number,Partial<Record<keyof MotionBand,Use>>>>();

/** Resolve cap arrival inside an original retained-sample bracket. Repeatedly
 * anchoring at interpolated velocities stretches acceleration across a plateau.
 * Accept a reconstruction only when the known force/target schedule reaches a
 * cap AND agrees with the next retained velocity within its quantization. */
export function accelerationUse(race:Race,runnerId:string,motion:RunnerMotion,window?:{start:number;end:number}){
  const prior=cache.get(motion);if(prior)return prior;
  const result=new Map<number,Partial<Record<keyof MotionBand,Use>>>();
  if(!window)cache.set(motion,result);
  const rows=trace(race,runnerId),samples=motion.samples,total=race.distance;
  if(!total)return result;
  // A matched trace can have thousands of retained frames per runner.
  // Keep the entire bracket overlapping each edge of the activation.
  const first=window?Math.max(1,firstSampleAt(rows,window.start-1e-7)):1;
  let cursor=first>1?firstSampleAt(samples,rows[first-1].time-1e-7):0;
  for(let i=first;i<rows.length;i++){
    const a=rows[i-1],b=rows[i];
    if(window&&a.time>window.end+1e-7)break;
    if(b.time-a.time>2||a.sample.speed==null||b.sample.speed==null||a.sample.blockFrontRunnerIndex!==-1||b.sample.blockFrontRunnerIndex!==-1)continue;
    while(cursor<samples.length&&samples[cursor].time<a.time-1e-7)cursor++;
    const begin=cursor;let end=begin;while(end<samples.length&&samples[end].time<b.time-1e-7)end++;
    if(!samples[end]||Math.abs(samples[begin].time-a.time)>1e-7||Math.abs(samples[end].time-b.time)>1e-7)continue;
    // Dense traces usually have exactly one movement per retained bracket.
    // Read in place so a long race doesn't create a slice for every tick.
    let valid=true,exact=true;
    for(let k=begin;k<=end;k++){
      const p=samples[k],t=p.targetActive,f=p.accelerationRange;
      if(p.selfActual===null||p.hpEmpty!==false||p.startDash!==false||!t||!f||p.constraint.kind!=='none'||p.distance===null||
        Math.abs(p.currentSpeedDelta-samples[begin].currentSpeedDelta)>.00001){valid=false;break;}
      exact&&=t.min===t.mid&&t.max===t.mid&&f.min===f.mid&&f.max===f.mid;
    }
    if(!valid)continue;
    const scenarios=exact?['mid'] as const:['min','mid','max'] as const;
    for(let j=0;j<scenarios.length;j++){
      const channel=scenarios[j];
      let speed=samples[begin].selfActual!,hit=false;
      const steps:Use[]|null=end>begin+1?[]:null;
      let useful=0,capped=0;
      for(let k=begin+1;k<=end;k++){
        const p=samples[k-1],q=samples[k],dt=q.time-p.time,target=p.targetActive![channel],force=p.accelerationRange![channel];
        useful=0;capped=0;
        if(speed<target&&force>0){useful=Math.min(dt,(target-speed)/force);capped=dt-useful;hit||=capped>1e-8;speed=Math.min(target,speed+force*dt);}
        else if(speed>target){const deceleration=referenceDeceleration(p.distance!,total,p.pace==='pace-down');speed=Math.max(target,speed-deceleration*dt);}
        else {capped=dt;hit=true;}
        steps?.push({useful,capped});
      }
      if(!hit||Math.abs(speed-samples[end].selfActual!)>.022)continue;
      for(let k=begin;k<end;k++){
        const time=samples[k].time,use=steps?steps[k-begin]:{useful,capped};
        let value=result.get(time);if(!value)result.set(time,value={});
        value[channel]=use;
        if(exact)value.min=value.max=use;
      }
    }
  }
  return result;
}
