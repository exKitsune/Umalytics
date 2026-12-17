import type { Race } from './types';
import type { RaceAnalysis, StatusInterval } from './analytics';
import { effectValue } from './effect-value';
import { trace } from './effect-sampling';

const dashCache=new WeakMap<Pick<RaceAnalysis,'runners'>,Map<string,{time:number;state:boolean|null;speed:number|null}[]>>();
/** Start dash is a one-way latch. A current-speed buff cannot clear it.
 * The recorded speed can cross the cap between samples; the exit is that crossing. */
export function startDashStateAt(race:Race,analysis:Pick<RaceAnalysis,'runners'>,runnerId:string,time:number):boolean|null {
  if(race.distance===null)return null;let ids=dashCache.get(analysis);if(!ids)dashCache.set(analysis,ids=new Map());let states=ids.get(runnerId);
  const threshold=.85*(20-(race.distance-2000)/1000);
  if(!states){
    let state:boolean|null=null;states=[];
    const samples=trace(race,runnerId);
    for(let i=0;i<samples.length;i++){
      const p=samples[i];
      const self=p.sample.speed===null?null:selfSpeedAt(race,analysis,runnerId,p.time,p.sample.speed);
      if(i===0&&p.time===0&&self!==null&&self<=3.1)state=true;
      if(self===null)state=null;else if(self>=threshold)state=false;
      states.push({time:p.time,state,speed:self});
      // Once cleared, the latch cannot change again. Keep the crossing
      // sample so queries within that final bracket still interpolate it.
      if(state===false)break;
    }
    ids.set(runnerId,states);
  }
  let index=0,high=states.length;
  while(index<high){const middle=(index+high)>>>1;if(states[middle].time<=time)index=middle+1;else high=middle;}
  const here=states[index-1];if(!here)return null;
  const next=states[index];
  if(here.state===true&&next?.state===false&&here.speed!=null&&next.speed!=null&&next.speed>here.speed){
    const cross=here.time+(threshold-here.speed)/(next.speed-here.speed)*(next.time-here.time);
    if(time>=cross)return false;
  }
  return here.state;
}

/** Actual recorded velocity contains current-speed skill modifiers. HP uses
 * self velocity. Unknown foreign masks/scaling never silently become zero. */
type Modifier={start:number;end:number|null;value:number|null};
const modifiers=new WeakMap<Pick<RaceAnalysis,'runners'>,Map<string,Modifier[]>>();

// Compile just the current-speed effects in source/activation order. An
// unresolved mask or magnitude affects only its own active interval.
function speedModifiers(race:Race,analysis:Pick<RaceAnalysis,'runners'>,runnerId:string){
  let paths=modifiers.get(analysis);
  if(!paths)modifiers.set(analysis,paths=new Map());
  const cached=paths.get(runnerId);if(cached)return cached;
  const runner=race.runners.find(r=>r.id===runnerId);if(!runner)return null;
  const rows:Modifier[]=[];
  for(const source of race.runners)for(const activation of analysis.runners[source.id].skillActivations){
    for(const effect of activation.effects){
      if(effect.type!==21&&effect.type!==22)continue;
      const foreign=(effect.targetType??1)!==1;
      if(!foreign&&source.id!==runnerId)continue;
      let known=true;
      if(foreign){
        const event=race.events.find(e=>e.skillId===activation.skillId&&e.time===activation.start&&(e.runnerId===source.id||e.runnerId===null&&e.params[0]===source.index));
        known=Number.isInteger(event?.params[4]);
        if(known&&!activation.targetRunnerIds.includes(runnerId))continue;
        if(known&&source.teamGroup!=null&&runner.teamGroup!=null&&source.teamGroup===runner.teamGroup)continue;
      }
      const value=known&&activation.effectiveEnd!==null?effectValue(source,activation.referenceSkillId??activation.skillId,effect):null;
      rows.push({start:activation.start,end:activation.effectiveEnd,value});
    }
  }
  paths.set(runnerId,rows);
  return rows;
}

export function selfSpeedAt(race:Race,analysis:Pick<RaceAnalysis,'runners'>,runnerId:string,time:number,actual:number):number|null {
  const rows=speedModifiers(race,analysis,runnerId);if(!rows)return null;
  let modifier=0;
  for(const row of rows){
    if(time<row.start||row.end!==null&&time>=row.end)continue;
    if(row.value===null)return null;
    modifier+=row.value;
  }
  return Math.max(0,actual-modifier);
}
const spot=1,rushed=2,paceDown=4,downhill=8;
function statusBit(kind:string){
  switch(kind){
    case 'spot-struggle':case 'spot-struggle-model':return spot;
    case 'rushed':case 'rushed-model':return rushed;
    case 'pace-down':case 'pace-down-model':return paceDown;
    case 'downhill-mode':case 'downhill-mode-model':return downhill;
    default:return 0;
  }
}
// These compound factors are not the product of the isolated factors.
function hpFactor(bits:number,style:number|null,excluded:string|null){
  if(excluded)bits&=~statusBit(excluded);
  let factor=bits&spot?bits&rushed?style===5?7.7:3.6:style===5?3.5:1.4:bits&rushed?1.6:1;
  if(bits&paceDown)factor*=.6;
  if(bits&downhill)factor*=.4;
  return factor;
}
/** Compile the four HP-changing modes once per timeline. Multiple active
 * windows of the same kind are still counted once. Status cards use only
 * observed endpoints while the motion model also allows estimated ends. */
export function statusHpTimeline(intervals:StatusInterval[],allowEstimates=true){
  const windows:{start:number;end:number;bit:number}[]=[];
  for(const i of intervals){
    const bit=statusBit(i.kind);
    if(bit)windows.push({bit,start:i.start,end:i.end??(allowEstimates?i.estimatedEnd:null)??i.observedUntil??i.start});
  }
  let last=NaN,bits=0;
  return (time:number,style:number|null,excluded:string|null=null)=>{
    if(last!==time){
      bits=0;last=time;
      for(let i=0;i<windows.length;i++){
        const w=windows[i];
        if(time>=w.start&&time<w.end)bits|=w.bit;
      }
    }
    return hpFactor(bits,style,excluded);
  };
}
const hpTimelines=new WeakMap<StatusInterval[],ReturnType<typeof statusHpTimeline>>();
export function statusHpFactor(intervals:StatusInterval[],time:number,style:number|null,excluded:string|null=null):number {
  let timeline=hpTimelines.get(intervals);
  if(!timeline)hpTimelines.set(intervals,timeline=statusHpTimeline(intervals));
  return timeline(time,style,excluded);
}
