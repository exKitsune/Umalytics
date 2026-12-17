import type {SampleRows} from '../data/effect-sampling';
import {traceIndex} from './trace-index';
/** Local velocity comparisons. Field positions, HP, decisions and effect times
 * stay fixed. Nothing here predicts another race's finish or consumes RNG. */
import {firstSampleAt,type ComparisonSample,type TraceComparison} from '../data/motion-sample-index';
import type {Race,Runner} from '../data/types';
import type {RaceAnalysis,SkillActivation,StatusInterval} from '../data/analytics';
import type {ReferenceData} from '../data/reference';
import {activationMotionKey,createRaceMotionEngine,type ReplayMotionEngine,type RaceMotionOptions,type RunnerMotion,type MotionSample,type MotionBand} from '../data/race-motion';
import {motionIndex as m,type DecisionTrace} from './trace';
import {motionLosses} from '../data/traffic-loss';
import {referenceDeceleration} from '../data/mechanics-model';
import {powerSummary,type PowerRelease} from './power';
import {effectValue} from '../data/effect-value';
import {previousLaneMoves,laneTargetBonus} from './lane-bonus';

const exact=(v:number):MotionBand=>({min:v,mid:v,max:v});
function setBand(b:MotionBand,v:number){b.min=b.mid=b.max=v;return b;}
const noIssues:string[]=[];
function newPoint(){
  return {time:0,selfActual:null as number|null,targetActive:exact(0),acceleration:0,accelerationRange:exact(0),
    currentSpeedDelta:0,constrained:exact(0),intervalConstrained:exact(0),intervalFree:exact(0),reasons:noIssues};
}
const note='Local velocity comparison with the matched race’s positions, HP, statuses, targets and activation schedule held fixed. Distance is integrated movement difference; time is equivalent travel time, not a predicted finish-time change.';
// Only the primary path needs a chart, target stacks and loss diagnostics.
// Keep alternate paths at full float64 precision, indexed by the same ticks.
// Consumers normally visit just the skill window and its recovery tail.
// The service worker awaits serialization before decoding the next race.
// Only that serial consumer borrows per-runner storage. In-memory dashboards
// and all other callers always own their arrays.
class VelocityStorage {
  values=new Float64Array(0);
  reserve(size:number,keep=false){
    if(this.values.length>=size)return this.values;
    const next=new Float64Array(Math.max(size,2*this.values.length,320));
    if(keep)next.set(this.values);
    return this.values=next;
  }
}
const noBlock={kind:'none',cap:null,runnerId:null,detail:'Matched movement tick.'} as const;
const noClamp={self:0,final:0};
const paceNames=['normal','speed-up','overtake','pace-up','pace-down','extra-pace-up'];
type Physics=ReturnType<ReturnType<NonNullable<ReplayMotionEngine['comparisonPhysics']>>>;
function newContext(){
  return {physics:undefined as Physics|undefined,healthy:undefined as Physics|undefined,
    self:0,freeSelf:0,neutral:0,residual:0,deceleration:0,dt:0,cap:0,minimum:0,empty:false,dash:false,time:0,base:exact(0),downhill:exact(0)};
}
// The summary worker never plots uncertainty bands. Read both endpoints
// from the same exact midpoint without copying it three times per movement.
class ExactBand implements MotionBand{
  mid=0;
  get min(){return this.mid;}
  get max(){return this.mid;}
}
function newSample(compact:boolean):MotionSample{
  const band=()=>compact?new ExactBand():exact(0);
  return {time:0,distance:0,actual:0,selfActual:0,currentSpeedDelta:0,
    targetBase:null,targetActive:band(),healthyTargetActive:null,healthyAccelerationRange:null,hpEmpty:false,
    trafficTargetActive:null,healthyTrafficTargetActive:null,free:band(),constrained:band(),
    acceleration:0,accelerationRange:band(),blockCap:null,constraint:noBlock,nearbySlowdown:false,blockingClamps:noClamp,
    downhillTargetDelta:band(),pace:'normal',startDash:false,cumulativeDistance:band(),cumulativeTime:band(),
    targetStack:null,intervalTargetStack:null,intervalConstrained:null,intervalFree:null,evidence:'simulated',reasons:noIssues,assumptions:noIssues};
}
class RunnerBuffers {
  contexts:ReturnType<typeof newContext>[]=[];
  points:MotionSample[]=[];
  timeline:MotionSample[]=[];
  original=new VelocityStorage();
  adjustments=new VelocityStorage();
  lane=new VelocityStorage();
  mode=new VelocityStorage();
  baseline=new VelocityStorage();
  modeCurrent=new VelocityStorage();
  baselineCurrent=new VelocityStorage();
  baselineReady=false;
  maxStep=0;
  alternates:VelocityStorage[]=[];
  count=0;
  next(){
    const i=this.count++;
    return this.alternates[i]??=new VelocityStorage();
  }
}
export class MotionWorkspace {
  constructor(readonly layout:'summary'|'dashboard'='summary'){}
  rows:SampleRows=[];
  private buffers:RunnerBuffers[]=[];
  runner(index:number){
    const result=this.buffers[index]??=new RunnerBuffers();
    result.count=0;
    result.baselineReady=false;
    result.maxStep=0;
    return result;
  }
}
class PairedVelocities implements TraceComparison {
  private values!:Float64Array;
  readonly reasons:(string[]|undefined)[]=[];
  private first=Infinity;
  private last=-1;
  private previousIndex=-1;
  private previous!:ComparisonSample;
  constructor(readonly timeline:MotionSample[],private readonly original:Float64Array,private readonly storage:VelocityStorage){}
  set(index:number,target:number,acceleration:number,current:number,speed:number,free:number,reasons:string[]){
    if(this.last<0){
      this.first=index;
      this.values=this.storage.reserve(Math.min(640,(this.timeline.length-index)*5));
    }
    this.last=index;
    const j=(index-this.first)*5;
    if(j>=this.values.length)this.values=this.storage.reserve(j+5,true);
    const v=this.values;
    v[j]=target;v[j+1]=acceleration;v[j+2]=current;v[j+3]=speed;v[j+4]=free;
    if(reasons.length)this.reasons[index]=reasons;
  }
  get known():PairedVelocities|undefined{return this.reasons.length?undefined:this;}
  targetAt(index:number){
    const i=Math.min(index,this.timeline.length-2);
    return i<this.first||i>this.last?this.original[i*5]:this.values[(i-this.first)*5];
  }
  currentAt(index:number){
    const i=Math.min(index,this.timeline.length-2);
    return i<this.first||i>this.last?this.original[i*5+2]:this.values[(i-this.first)*5+2];
  }
  freeAt(index:number){
    const i=Math.min(index,this.timeline.length-2);
    return i<this.first||i>this.last?this.original[i*5+4]:this.values[(i-this.first)*5+4];
  }
  private recorded=false;
  useRecorded(){this.recorded=true;}
  speedAt(index:number){
    const row=Math.min(index,this.timeline.length-2);
    if(this.recorded)return this.timeline[row].constrained!.mid;
    return row<this.first||row>this.last?this.original[row*5+3]:this.values[(row-this.first)*5+3];
  }
  at=(index:number):ComparisonSample=>{
    if(index===this.previousIndex)return this.previous;
    this.previousIndex=index;
    return this.previous=this.read(index,newPoint());
  };
  cursor(){
    const points=[newPoint(),newPoint()],indices=[-1,-1];
    return (index:number)=>{
      const slot=index&1;
      if(indices[slot]!==index){
        indices[slot]=index;
        this.read(index,points[slot]);
      }
      return points[slot];
    };
  }
  private read(index:number,point:ReturnType<typeof newPoint>){
    // The finish sample repeats the last movement, with a shorter interval.
    const row=Math.min(index,this.timeline.length-2),prior=Math.max(0,index-1);
    const current=row>=this.first&&row<=this.last,previous=prior>=this.first&&prior<=this.last;
    const v=current?this.values:this.original,j=(current?row-this.first:row)*5;
    const interval=previous?this.values:this.original,k=(previous?prior-this.first:prior)*5;
    point.time=this.timeline[index].time;point.selfActual=this.timeline[index].selfActual;
    point.acceleration=v[j+1];point.currentSpeedDelta=v[j+2];point.reasons=this.reasons[row]??noIssues;
    setBand(point.targetActive,v[j]);setBand(point.accelerationRange,v[j+1]);
    setBand(point.constrained,this.recorded?this.timeline[row].constrained!.mid:v[j+3]);
    setBand(point.intervalConstrained,this.recorded?this.timeline[prior].constrained!.mid:interval[k+3]);
    setBand(point.intervalFree,interval[k+4]);
    return point;
  }
}

function advance(speed:number,target:number,acceleration:number,dt:number,empty:boolean,deceleration:number){
  if(empty)return speed<=target?speed-1.2*dt:Math.max(target,speed-1.2*dt);
  return speed<target?Math.min(target,speed+Math.max(0,acceleration)*dt):Math.max(target,speed-deceleration*dt);
}

export function createTraceMotionEngine(race:Race,reference:ReferenceData,analysis:RaceAnalysis,trace:DecisionTrace,workspace?:MotionWorkspace) {
  // This provider supplies only differences for stat/mode/healthy-HP formulas.
  // Full paths use the trace directly, without fitting a hidden state from speed.
  const summaryOnly=workspace?.layout==='summary';
  const formulas=createRaceMotionEngine(race,reference,race.courseId,analysis);
  const cache=new Map<string,RunnerMotion>();
  const course=reference.courses[race.courseId??-1]??null;
  const runnerIds=new Map(race.runners.map(r=>[r.index,r.id]));
  const rows=new Map(race.runners.map(r=>[r.id,traceIndex(trace).motion.get(r.index)??[]]));
  const laneMoves=new Map<string,ReturnType<typeof previousLaneMoves>>();
  const powerReleases=new Map(race.runners.map(r=>[r.id,powerSummary(traceIndex(trace).events.get(r.index)??[],undefined,r.finishTimeRaw??race.duration).releases]));
  const physics=formulas.comparisonPhysics!;
  // Tick context is independent of the effect being removed. Share the static
  // bands, terrain and deceleration across all marginal paths.
  const dashLimit=.85*(20-((race.distance??2000)-2000)/1000);
  type TraceEffects={key:string;type:number;start:number;end:number;value:number|null}[];
  const laneActivations=new Map<string,{key:string;activation:SkillActivation}[]>();
  const effectsByRunner=new Map<string,TraceEffects>(race.runners.map(r=>[r.id,[]]));
  for(const source of race.runners)for(const a of analysis.runners[source.id].skillActivations){
    const key=activationMotionKey(source.id,a),skill=a.referenceSkillId??a.skillId;
    if(a.effects.some(e=>e.type===28&&(e.targetType??1)===1)){
      let entries=laneActivations.get(source.id);
      if(!entries)laneActivations.set(source.id,entries=[]);
      entries.push({key,activation:a});
    }
    for(const e of a.effects)if((e.targetType??1)===1){
      effectsByRunner.get(source.id)!.push({key,type:e.type,start:e.appliedStart??a.start,
        end:e.appliedEnd??a.effectiveEnd??a.start,value:effectValue(source,skill,e)});
    }
    for(const id in a.simulatedRecipients){
      if(id===source.id)continue;
      const effects=effectsByRunner.get(id);if(!effects)continue;
      for(const e of a.simulatedRecipients[id])effects.push({key,type:e.type,start:e.appliedStart??a.start,
        end:e.appliedEnd??a.effectiveEnd??a.start,value:effectValue(source,skill,e)});
    }
  }
  const buffers=new Map(race.runners.map((runner,i)=>[runner.id,workspace?.runner(i)??new RunnerBuffers()]));
  function initContext(c:ReturnType<typeof newContext>,r:number[],stop:number,previous:number){
    c.physics=c.healthy=undefined;
    c.time=r[m.time];c.dt=Math.min(r[m.dt],stop-c.time);c.empty=r[m.hp]<=0;
    c.minimum=r[m.minimum];c.cap=r[m.cap];
    c.dash=previous<dashLimit-1e-4&&r[m.phase]===0&&r[m.acceleration]>20;
    c.deceleration=c.empty?1.2:referenceDeceleration(r[m.position],race.distance??2000,r[m.paceMode]===4);
    if(summaryOnly)return;
    setBand(c.base,r[m.base]+r[m.section]);
    setBand(c.downhill,r[m.downhill]?0.3+Math.abs(course?.slopes.find(s=>r[m.position]>=s.start&&r[m.position]<s.start+s.length)?.slopePercent??0)/10:0);
  }
  const comparisons=new Map<string,PairedVelocities>();
  const primary=new Map<string,RunnerMotion>();
  function selection(id:string,options:RaceMotionOptions){
    const excluded=new Set([...(options.excludeActivationKeys??[]),...(options.excludeActivationKey?[options.excludeActivationKey]:[])]);
    const key=JSON.stringify([id,[...excluded].sort(),options.excludeEffectTypes,options.excludeStatusKey,options.excludePowerRelease]);
    return {excluded,key};
  }
  function compare(options:RaceMotionOptions & {runnerId:string}){
    const id=options.runnerId,{key,excluded}=selection(id,options);
    const cached=comparisons.get(key);if(cached)return cached;
    const full=primary.get(id)??build({runnerId:id}).runners[id],storage=buffers.get(id)!;
    const path=new PairedVelocities(full.samples,storage.original.values,storage.next());
    const runner=race.runners.find(r=>r.id===id)!;
    walk(runner,options,excluded,path);
    comparisons.set(key,path);return path;
  }
  // Lane bonuses are shared, even across overlapping activations. Count
  // all owners once. Remove a bonus only when the last owner is excluded.
  const lanes=new Map<string,Float64Array>();
  function laneSchedule(id:string,timeline:MotionSample[]){
    let lane=lanes.get(id);if(lane)return lane;
    const ticks=rows.get(id)!,count=timeline.length-1,effects=effectsByRunner.get(id)!;
    const power=analysis.runners[id].statBreakdown.stats.power.final;
    const added=effects.filter(e=>e.type===3&&e.start>0);
    const moved=previousLaneMoves(race,id,ticks);
    laneMoves.set(id,moved);
    lane=buffers.get(id)!.lane.reserve(count*2);
    lane.fill(0,0,count*2);
    for(const e of effects)if(e.type===28){
      for(let i=firstSampleAt(timeline,e.start);i<count&&timeline[i].time<e.end;i++){
        if(lane[2*i]++>0||ticks[i][m.hp]<=0||moved[i]===false)continue;
        // An ambiguous tick needs the full diagnostic path and its
        // propagation of unresolved inputs past the activation.
        let delta=0;
        for(const a of added)if(timeline[i].time>=a.start&&timeline[i].time<a.end)delta+=a.value??NaN;
        lane[2*i+1]=moved[i]===null||power===null||ticks[i][m.target]>=30||Number.isNaN(delta)?NaN:laneTargetBonus(power+delta);
      }
    }
    lanes.set(id,lane);
    return lane;
  }
  // Direct effects have no effect on the held inputs. Compile their
  // contribution in activation order, visiting only the affected ticks.
  // The time of a type-22 impulse uses the engine's step, even at finish.
  function walkDirect(id:string,path:PairedVelocities,selected:TraceEffects,
                      releases:PowerRelease[],start:number,until:number,lane:Float64Array|null){
    const ticks=rows.get(id)!,context=buffers.get(id)!.contexts,storage=buffers.get(id)!;
    const count=path.timeline.length-1;
    if(start>=count)return true;
    const raw=storage.original.values;
    // A type-21 modifier is applied after acceleration. It cannot change
    // the internal speed or transfer a residual to the following step.
    if(selected.length===1&&selected[0].type===21&&!releases.length){
      const e=selected[0];
      for(let i=firstSampleAt(path.timeline,e.start);i<count&&context[i].time<e.end;i++){
        const c=context[i],j=i*5,current=raw[j+2]-e.value!;
        path.set(i,raw[j],raw[j+1],current,Math.min(c.cap,Math.max(c.minimum,c.self+current)),
          Math.min(30,Math.max(c.minimum,c.freeSelf+current)),noIssues);
      }
      return true;
    }
    const changes=storage.adjustments.reserve(count*6);
    // The common single target or acceleration effect has only one
    // active window. No other changes need to be accumulated for it.
    const single=selected.length===1&&(selected[0].type===27||selected[0].type===31)?selected[0]:null;
    if(!single)changes.fill(0,6*start,6*count);
    for(let k=0;!single&&k<selected.length;k++){
      const e=selected[k],col=e.type===21?0:e.type===22?1:e.type===27?2:e.type===31?3:e.type===28?5:-1;
      if(col<0)continue;
      let i=firstSampleAt(path.timeline,e.start);
      if(col===5){
        for(;i<count&&ticks[i][m.time]<e.end;i++){
          if(++changes[6*i+5]===lane![2*i]&&Number.isNaN(lane![2*i+1]))return false;
        }
      }else for(;i<count&&ticks[i][m.time]<e.end;i++)changes[6*i+col]+=e.value!;
      if(e.type===22){
        // A later tick can have a longer step. Stop only once even the
        // longest step in this race cannot include the expiry.
        for(i=firstSampleAt(path.timeline,e.end-2e-7);i<count;i++){
          const r=ticks[i],time=r[m.time];
          if(e.end<=time-storage.maxStep+1e-7)break;
          if(e.end>time-r[m.dt]+1e-7&&e.end<=time+1e-7){
            changes[6*i+4]+=e.value!;
            until=Math.max(until,time);
          }
        }
      }
    }
    let self=start?context[start-1].self:3,freeSelf=start?context[start-1].freeSelf:3;
    for(let i=start;i<count;i++){
      const c=context[i],time=c.time,j=i*5,b=i*6;
      let current=raw[j+2],expired=0,target=raw[j],acceleration=raw[j+1];
      if(single){
        if(time>=single.start&&time<single.end){
          if(single.type===27)target-=single.value!;
          else acceleration-=single.value!;
        }
      }else{
        current-=changes[b];current-=changes[b+1];expired=changes[b+4];
        target-=changes[b+2];acceleration-=changes[b+3];
      }
      if(lane&&changes[b+5]>0&&changes[b+5]===lane[2*i]&&lane[2*i+1])target=Math.max(0,target-lane[2*i+1]);
      for(let k=0;k<releases.length;k++){
        const release=releases[k];
        if(time>=release.start&&time<release.end)acceleration-=release.acceleration!;
      }
      const goal=c.dash?Math.min(target,dashLimit):target;
      const {dt,minimum,cap,empty}=c;
      const step=advance(self,goal,acceleration,dt,empty,c.deceleration);
      const freeStep=self===freeSelf?step:advance(freeSelf,goal,acceleration,dt,empty,c.deceleration);
      self=Math.max(minimum,Math.min(cap,step+c.residual-expired));
      freeSelf=Math.max(minimum,Math.min(30,freeStep+c.residual-expired));
      path.set(i,target,acceleration,current,Math.min(cap,Math.max(minimum,self+current)),Math.min(30,Math.max(minimum,freeSelf+current)),noIssues);
      if(time>=until&&self===c.self&&freeSelf===c.freeSelf)break;
    }
    return true;
  }
  // Mode removal fixes the skill schedule. All modes use the same
  // midpoint inputs, including the spurt decision and the current speed.
  // A shared Physics instance means none of these inputs has changed.
  function walkMode(id:string,options:RaceMotionOptions|null,windows:StatusInterval[],count:number,path?:PairedVelocities){
    const storage=buffers.get(id)!,context=storage.contexts,raw=storage.original.values;
    const speeds=(options?storage.mode:storage.baseline).reserve(count+1);
    const currents=(options?storage.modeCurrent:storage.baselineCurrent).reserve(count+1);
    const normal=options&&!path?null:physics(id),without=options?physics(id,options):null;
    const incomplete=['Skill or mode comparison inputs are incomplete.'];
    let self=3,freeSelf=3,window=0,lastFull:Physics|undefined,lastReduced:Physics|undefined;
    // The neutral mode path includes the same addition/subtraction rounding
    // as a removal, which can differ from the recorded and direct paths.
    // Share its prefix and converged tail between all mode comparisons.
    let start=0;
    if(!path&&options){
      speeds.set(storage.baseline.values.subarray(0,count+1));
      currents.set(storage.baselineCurrent.values.subarray(0,count+1));
      if(!windows.length)return {speeds,current:currents};
      while(start<count&&context[start].time<windows[0].start)start++;
      if(start>0)self=context[start-1].neutral;
    }
    for(let i=start;i<count;i++){
      const c=context[i],time=c.time,j=i*5;
      while(window<windows.length){
        const w=windows[window];
        if(time<(w.end??w.estimatedEnd??w.observedUntil??w.start))break;
        window++;
      }
      const full=c.physics??=normal!(time);
      let reduced=full;
      if(window<windows.length&&time>=windows[window].start){
        if(lastFull!==full){lastReduced=without!(time);lastFull=full;}
        reduced=lastReduced!;
      }
      // Keep the two operations separate even outside an active window.
      // Native rounding in the neutral trajectory can affect recovery.
      let target=raw[j],acceleration=raw[j+1],current=raw[j+2],reasons=noIssues;
      if(full.target!==null&&reduced.target!==null&&full.acceleration!==null&&reduced.acceleration!==null){
        target+=reduced.target;target-=full.target;
        acceleration+=reduced.acceleration;acceleration-=full.acceleration;
        current+=reduced.current;current-=full.current;
      }else reasons=incomplete;
      const goal=c.dash?Math.min(target,dashLimit):target;
      const {dt,minimum,cap,empty}=c;
      self=Math.max(minimum,Math.min(cap,advance(self,goal,acceleration,dt,empty,c.deceleration)+c.residual));
      const speed=Math.min(cap,Math.max(minimum,self+current));
      if(path){
        freeSelf=Math.max(minimum,Math.min(30,advance(freeSelf,goal,acceleration,dt,empty,c.deceleration)+c.residual));
        path.set(i,target,acceleration,current,speed,Math.min(30,Math.max(minimum,freeSelf+current)),reasons);
      }else{
        speeds[i]=speed;currents[i]=current;
        if(!options)c.neutral=self;
        else if(self===c.neutral){
          if(window===windows.length)break;
          while(i+1<count&&context[i+1].time<windows[window].start)i++;
          self=context[i].neutral;
        }
      }
    }
    if(count>0){speeds[count]=speeds[count-1];currents[count]=currents[count-1];}
    return {speeds,current:currents};
  }
  function windowsFor(intervals:StatusInterval[],kind:string){
    const modeled=kind+'-model';
    return intervals.filter(i=>i.kind===kind||i.kind===modeled).sort((a,b)=>a.start-b.start);
  }
  function modeSpeeds(id:string,kind:string,samples:MotionSample[]){
    const storage=buffers.get(id)!;
    if(!storage.baselineReady){
      walkMode(id,null,[],samples.length-1);
      storage.baselineReady=true;
    }
    const windows=windowsFor(analysis.runners[id].intervals,kind);
    return walkMode(id,{runnerId:id,excludeStatusKey:'kind:'+kind,applyInferredModes:true},windows,samples.length-1);
  }
  function walk(runner:Runner,options:RaceMotionOptions,excluded:Set<string>,paired?:PairedVelocities){
    const detail=analysis.runners[runner.id],ticks=rows.get(runner.id)!,stop=runner.finishTimeRaw??race.duration;
    const effects=effectsByRunner.get(runner.id)!;
    const releases=powerReleases.get(runner.id)!;
    const selected=effects.filter(e=>excluded.has(e.key)&&(!options.excludeEffectTypes||options.excludeEffectTypes.includes(e.type)));
    const laneEffects=selected.some(e=>e.type===28)?effects.filter(e=>e.type===28):[];
    const contextRows=buffers.get(runner.id)!.contexts;
    const positiveEffects=paired?[]:effects.filter(e=>e.type===27&&e.value!==null&&e.value>0&&!excluded.has(e.key)).sort((a,b)=>a.start-b.start||a.key.localeCompare(b.key));
    const modeKind=options.excludeStatusKey?.startsWith('kind:')?options.excludeStatusKey.slice(5):null;
    const localMode=modeKind!=null&&['pace-up','pace-down','speed-up','overtake','downhill-mode','extra-pace-up','dueling','spot-struggle','rushed','rushed-boost'].includes(modeKind);
    let modeIndex=0;
    const modeWindows=localMode?windowsFor(detail.intervals,modeKind):[];
    // HP, lane position and other decisions are held fixed in this comparison.
    // Only stat effects need the formula difference; a speed + heal skill is
    // still a direct removal of its known speed modifier.
    const complicated=selected.some(e=>[1,2,3,4,5].includes(e.type));
    const altered=selected.length>0||!!options.excludeStatusKey||!!options.excludePowerRelease;
    // Before a direct removal starts, every counterfactual follows the
    // same residual-corrected path. Save that path once. The recorded path
    // alone is insufficient because of native clamping and float rounding.
    const storage=buffers.get(runner.id)!;
    const original=!paired&&!altered?storage.original.reserve(ticks.length*5):null;
    const windows=options.excludePowerRelease?[...releases,...selected]:selected;
    const local=paired&&altered&&!complicated&&!options.excludeStatusKey&&windows.length>0;
    const until=local?windows.reduce((end,e)=>Math.max(end,e.end),-Infinity):Infinity;
    let start=0;
    if(local){
      const begin=windows.reduce((from,e)=>Math.min(from,e.start,e.end-2e-7),Infinity);
      start=firstSampleAt(paired.timeline,begin);
      if(selected.every(e=>e.value!==null)&&(!options.excludePowerRelease||releases.every(r=>r.acceleration!==null))){
        const lane=laneEffects.length?laneSchedule(runner.id,paired.timeline):null;
        if(walkDirect(runner.id,paired,selected,options.excludePowerRelease?releases:[],start,until,lane)){
          return {samples:paired.timeline,distance:0,timeLoss:0};
        }
      }
    }
    if(paired&&localMode&&!selected.length&&!options.excludePowerRelease){
      walkMode(runner.id,options,modeWindows,paired.timeline.length-1,paired);
      return {samples:paired.timeline,distance:0,timeLoss:0};
    }
    const record=paired?null:recorder(runner.id,positiveEffects,original&&workspace?storage.points:null,altered);
    if(original)return buildPrimary(runner.id,record!,original,stop);
    if(paired&&!altered){
      // No targeted effects: use the recorded velocity, not the slightly
      // different residual-corrected counterfactual used before a removal.
      paired.useRecorded();
      return {samples:paired.timeline,distance:0,timeLoss:0};
    }
    const normalPhysics=physics(runner.id);
    const reducedPhysics=complicated||options.excludeStatusKey?physics(runner.id,options):null;
    const healthyPhysics=paired?null:physics(runner.id,{},true);
    const noReasons:string[]=[];
    let self=start?contextRows[start-1].self:3,freeSelf=start?contextRows[start-1].freeSelf:3;
    let previousRaw=start?ticks[start-1][m.selfSpeed]:3,laneUnknown=false;
    for(let index=start;index<ticks.length;index++){
      const r=ticks[index],time=r[m.time];if(time>=stop)break;
      const context=contextRows[index]??=newContext();
      if(!paired&&!primary.has(runner.id))initContext(context,r,stop,previousRaw);
      const dt=context.dt;
      let speed21=0,speed22=0,target27=0,accel31=0,unknown=false;
      for(const e of selected)if(time>=e.start&&time<e.end){
        const v=e.value??0;unknown ||= e.value===null;
        if(e.type===21)speed21+=v;else if(e.type===22)speed22+=v;else if(e.type===27)target27+=v;else if(e.type===31)accel31+=v;
      }
      let target=r[m.target]-target27,acceleration=r[m.acceleration]-accel31,current=r[m.skillSpeed]-r[m.selfSpeed]-speed21-speed22;
      let healthyTarget=r[m.target],healthyAccel=r[m.acceleration];
      let reasons=unknown?['Skill effect magnitude unavailable.']:noReasons;
      // Intervals and ticks are time-ordered, including repeated episodes.
      while(modeIndex<modeWindows.length){
        const i=modeWindows[modeIndex];
        if(time<(i.end??i.estimatedEnd??i.observedUntil??i.start))break;
        modeIndex++;
      }
      const removeMode=!!options.excludeStatusKey&&(!localMode||modeIndex<modeWindows.length&&time>=modeWindows[modeIndex].start);
      const useFormula=complicated||!!options.excludeStatusKey||!paired&&r[m.hp]<=0;
      if(useFormula){
        const full=context.physics??=normalPhysics(time);
        if(complicated||options.excludeStatusKey){
          const reduced=complicated||removeMode?reducedPhysics!(time):full;
          if(full.target!==null&&reduced.target!==null&&full.acceleration!==null&&reduced.acceleration!==null){
            target=r[m.target]+reduced.target-full.target;
            acceleration=r[m.acceleration]+reduced.acceleration-full.acceleration;
            current=r[m.skillSpeed]-r[m.selfSpeed]+reduced.current-full.current;
          }else reasons=[...reasons,'Skill or mode comparison inputs are incomplete.'];
        }
        if(!paired&&r[m.hp]<=0){const healthy=context.healthy??=healthyPhysics!(time);
          if(full.target!==null&&healthy.target!==null)healthyTarget=r[m.target]+healthy.target-full.target;
          if(healthy.acceleration!==null)healthyAccel=healthy.acceleration;
        }
      }
      const activeLane=laneEffects.length===0?laneEffects:laneEffects.filter(e=>time>=e.start&&time<e.end);
      if(activeLane.length&&r[m.hp]>0&&activeLane.some(e=>selected.includes(e))&&!activeLane.some(e=>!selected.includes(e))){
        // The engine grants one shared bonus, regardless of how many lane
        // skills overlap, and reads the previous tick's movement latch.
        let moves=laneMoves.get(runner.id);
        if(!moves)laneMoves.set(runner.id,moves=previousLaneMoves(race,runner.id,ticks));
        const moved=moves[index];
        if(moved===null){
          reasons=[...reasons,'Skill lane-movement starting position unavailable.'];
        }else if(moved){
          const initialPower=detail.statBreakdown.stats.power.final;
          const addedPower=effects.filter(e=>e.type===3&&e.start>0&&time>=e.start&&time<e.end);
          if(initialPower===null||addedPower.some(e=>e.value===null))reasons=[...reasons,'Skill lane-movement Power unavailable.'];
          else if(r[m.target]>=30)reasons=[...reasons,'Skill lane-movement bonus is obscured by the target-speed ceiling.'];
          else {
            const bonus=laneTargetBonus(initialPower+addedPower.reduce((n,e)=>n+e.value!,0));
            target=Math.max(0,target-bonus);
          }
        }
      }
      if(reasons.length&&reasons.some(reason=>reason.startsWith('Skill lane-movement')))laneUnknown=true;
      else if(laneUnknown)reasons=[...reasons,'Skill lane-movement comparison has incomplete earlier inputs.'];
      if(options.excludePowerRelease){
        for(const release of releases)if(time>=release.start&&time<release.end){
          if(release.acceleration===null)reasons=[...reasons,'Skill power-release acceleration unavailable.'];
          else acceleration-=release.acceleration;
        }
      }
      const {minimum,cap,empty,dash}=context;
      const deceleration=context.deceleration,movementTarget=dash?Math.min(target,dashLimit):target;
      // Carry the same recorded-step residual through both paths. This anchors
      // the no-removal path exactly, including native float/order details.
      const residual=paired?context.residual:r[m.unclamped]-advance(previousRaw,
        dash?Math.min(r[m.target],dashLimit):r[m.target],r[m.acceleration],dt,empty,deceleration);
      let expired=0;for(const e of selected)if(e.type===22&&e.end>time-r[m.dt]+1e-7&&e.end<=time+1e-7)expired+=e.value??0;
      self=altered?Math.max(minimum,Math.min(cap,advance(self,movementTarget,acceleration,dt,empty,deceleration)+residual-expired)):r[m.selfSpeed];
      freeSelf=Math.max(minimum,Math.min(30,advance(freeSelf,movementTarget,acceleration,dt,empty,deceleration)+residual-expired));
      const constrained=altered?Math.min(cap,Math.max(minimum,self+current)):r[m.speed];
      const free=Math.min(30,Math.max(minimum,freeSelf+current));
      previousRaw=r[m.selfSpeed];
      if(paired){
        paired.set(index,target,acceleration,current,constrained,free,reasons);
        // Stop only once both paths rejoin exactly. Preserve any unresolved
        // lane comparison through the finish, including inactive intervals.
        if(local&&time>=until&&!laneUnknown&&self===context.self&&freeSelf===context.freeSelf)break;
        continue;
      }
      record!.add(index,target,acceleration,current,constrained,free,healthyTarget,healthyAccel,reasons);
    }
    return record?.finish()??{samples:paired!.timeline,distance:0,timeLoss:0};
  }
  function buildPrimary(id:string,record:ReturnType<typeof recorder>,original:Float64Array,stop:number){
    const ticks=rows.get(id)!,storage=buffers.get(id)!,context=storage.contexts;
    let self=3,freeSelf=3,previous=3;
    let normal:ReturnType<typeof physics>|undefined,healthy:ReturnType<typeof physics>|undefined;
    for(let i=0;i<ticks.length;i++){
      const r=ticks[i],time=r[m.time];
      if(time>=stop)break;
      const c=context[i]??=newContext();
      initContext(c,r,stop,previous);
      if(storage.maxStep<r[m.dt])storage.maxStep=r[m.dt];
      const {minimum,cap,dt,empty,dash,deceleration}=c;
      const target=r[m.target],acceleration=r[m.acceleration],current=r[m.skillSpeed]-r[m.selfSpeed];
      const goal=dash?Math.min(target,dashLimit):target;
      const step=advance(previous,goal,acceleration,dt,empty,deceleration);
      const residual=r[m.unclamped]-step;
      self=Math.max(minimum,Math.min(cap,(self===previous?step:advance(self,goal,acceleration,dt,empty,deceleration))+residual));
      freeSelf=Math.max(minimum,Math.min(30,(freeSelf===previous?step:advance(freeSelf,goal,acceleration,dt,empty,deceleration))+residual));
      previous=r[m.selfSpeed];
      c.self=self;c.freeSelf=freeSelf;c.residual=residual;
      const free=Math.min(30,Math.max(minimum,freeSelf+current)),j=i*5;
      original[j]=target;original[j+1]=acceleration;original[j+2]=current;
      original[j+3]=Math.min(cap,Math.max(minimum,self+current));original[j+4]=free;
      let healthyTarget=target,healthyAccel=acceleration;
      if(empty){
        const full=c.physics??=(normal??=physics(id))(time);
        const hp=c.healthy??=(healthy??=physics(id,{},true))(time);
        if(full.target!==null&&hp.target!==null)healthyTarget=target+hp.target-full.target;
        if(hp.acceleration!==null)healthyAccel=hp.acceleration;
      }
      record.add(i,target,acceleration,current,r[m.speed],free,healthyTarget,healthyAccel,noIssues);
    }
    return record.finish();
  }
  function recorder(id:string,positiveEffects:TraceEffects,pool:MotionSample[]|null,altered:boolean){
    const compact=summaryOnly&&!!pool;
    const samples:MotionSample[]=pool?buffers.get(id)!.timeline:[],positives:TraceEffects=[];
    const ticks=rows.get(id)!,contextRows=buffers.get(id)!.contexts;
    let length=0;
    const assumptions=altered?[note]:noIssues;
    let distance=0,timeLoss=0,priorTarget=NaN,stackUntil=-Infinity,stack:NonNullable<MotionSample['targetStack']>|undefined;
    function add(index:number,target:number,acceleration:number,current:number,constrained:number,free:number,
                 healthyTarget:number,healthyAccel:number,reasons:string[]){
      const r=ticks[index],context=contextRows[index];
      const {time,dt,cap,empty,dash}=context;
      if(!compact){
        distance+=Math.max(0,free-constrained)*dt;timeLoss+=Math.max(0,free-constrained)/Math.max(.001,constrained)*dt;
      }
      const prior=samples[length-1];
      let point=pool?.[index];
      if(!point){
        point=newSample(compact);
        if(pool)pool[index]=point;
        // Each point owns its bands and always follows the same slot.
        point.trafficTargetActive=point.targetActive;
        point.healthyTrafficTargetActive=point.healthyTargetActive=point.targetActive;
        point.healthyAccelerationRange=point.accelerationRange;
        point.intervalConstrained=prior?.constrained??point.constrained;
        point.intervalFree=prior?.free??point.free;
      }
      const targetBand=point.targetActive!,accelBand=point.accelerationRange!;
      if(compact){
        targetBand.mid=target;accelBand.mid=acceleration;point.constrained!.mid=constrained;point.free!.mid=free;
      }else{
        setBand(targetBand,target);setBand(accelBand,acceleration);
        setBand(point.constrained!,constrained);setBand(point.free!,free);
      }
      const healthyBand=healthyTarget===target?targetBand:exact(healthyTarget);
      if(time>=stackUntil||time<(prior?.time??time)){
        positives.length=0;
        stackUntil=Infinity;
        for(let i=0;i<positiveEffects.length;i++){
          const e=positiveEffects[i];
          if(e.start>time)stackUntil=Math.min(stackUntil,e.start);
          else if(e.end>time){positives.push(e);stackUntil=Math.min(stackUntil,e.end);}
        }
        stack=undefined;
      }
      if((!compact||positives.length)&&(!stack||target!==priorTarget)){
        priorTarget=target;
        let boost=0;
        for(let i=0;i<positives.length;i++)boost+=positives[i].value!;
        stack={baseline:positives.length?exact(target-boost):targetBand,floors:{},ceilings:{}};
        let cumulative=stack.baseline.mid;
        for(let p=0;p<positives.length;){
          let q=p,sum=0;
          while(q<positives.length&&positives[q].start===positives[p].start)sum+=positives[q++].value!;
          const floor=cumulative;cumulative+=sum;
          for(let j=p;j<q;j++){stack.floors[positives[j].key]=exact(floor);stack.ceilings[positives[j].key]=exact(cumulative);}
          p=q;
        }
      }
      point.time=time;point.distance=r[m.position];point.actual=r[m.speed];point.selfActual=r[m.selfSpeed];
      point.currentSpeedDelta=current;
      if(healthyTarget!==target||healthyAccel!==acceleration||point.hpEmpty||!compact){
        point.healthyTargetActive=point.healthyTrafficTargetActive=healthyBand;
        point.healthyAccelerationRange=healthyAccel===acceleration?accelBand:exact(healthyAccel);
      }
      point.hpEmpty=empty;point.acceleration=acceleration;
      if(r[m.blocker]<0)point.constraint=noBlock;
      else point.constraint={kind:'recorded-block',cap,runnerId:runnerIds.get(r[m.blocker])??null,detail:'Matched movement tick.'};
      if(!compact){
        point.targetBase=context.base;point.downhillTargetDelta=context.downhill;
        point.blockCap=r[m.blocker]>=0?cap:null;
        point.nearbySlowdown=r[m.nearFrontSeconds]>0||r[m.nearBehindSeconds]>0;
        point.blockingClamps=r[m.selfLoss]===0&&r[m.finalLoss]===0?noClamp:{self:r[m.selfLoss],final:r[m.finalLoss]};
        setBand(point.cumulativeDistance,distance);setBand(point.cumulativeTime,timeLoss);
        point.reasons=reasons;point.assumptions=assumptions;
      }
      point.pace=paceNames[r[m.paceMode]]??'normal';point.startDash=dash;
      point.targetStack=stack;point.intervalTargetStack=prior?prior.targetStack:stack;
      samples[length++]=point;
    }
    return {add,finish(){samples.length=length;return {samples,distance,timeLoss};}};
  }
  function build(options:RaceMotionOptions={}){
    const runners:Record<string,RunnerMotion>={};
    for(const runner of race.runners.filter(r=>!options.runnerId||r.id===options.runnerId)){
      const {key,excluded}=selection(runner.id,options);
      const cached=cache.get(key);if(cached){runners[runner.id]=cached;continue;}
      const detail=analysis.runners[runner.id],stop=runner.finishTimeRaw??race.duration;
      const {samples,distance,timeLoss}=walk(runner,options,excluded);
      const last=samples.at(-1);if(last&&last.time<stop)samples.push({...last,time:stop,intervalConstrained:last.constrained,intervalFree:last.free,intervalTargetStack:last.targetStack});
      // Counterfactual consumers use paired samples, not traffic/HP cards.
      // Compute those diagnostics only when requested, sharing one result.
      let losses:ReturnType<typeof motionLosses>|undefined;
      const loss=()=>losses??=motionLosses(race,runner,samples,course,analysis,undefined,true);
      const initialStats=Object.fromEntries(Object.entries(detail.statBreakdown.stats).map(([k,s])=>[k,s.final==null?null:exact(s.final)])) as unknown as RunnerMotion['initialStats'];
      const value:RunnerMotion={samples,sections:[],coverage:{target:1,free:1,constrained:1,calibrated:1,assessedDuration:stop,duration:stop},
        distanceLoss:exact(distance),timeLoss:exact(timeLoss),assessedDistanceLoss:exact(distance),assessedTimeLoss:exact(timeLoss),
        get trafficLoss(){return loss().trafficLoss;},get exhaustionLoss(){return loss().exhaustionLoss;},
        get observedTrafficDeficit(){return loss().trafficLoss.distanceLoss;},get observedTrafficTime(){return loss().trafficLoss.timeLoss;},get observedTrafficDuration(){return loss().trafficLoss.duration;},
        get observedTrafficAssessedDuration(){return loss().trafficLoss.assessedDuration;},get observedTrafficCoverage(){return loss().trafficLoss.coverage;},initialStats,
        paceStarts:detail.intervals.filter(i=>/pace|overtake|speed-up/.test(i.kind)).map(i=>({time:i.start,kind:i.kind.replace(/-model$/,''),detail:i.detail})),detail:note};
      if(!excluded.size&&!options.excludeStatusKey&&!options.excludePowerRelease)primary.set(runner.id,value);
      cache.set(key,value);runners[runner.id]=value;
    }
    return {runners,detail:note};
  }
  function speedPotential(runnerId:string,keys:readonly string[]){
    const potential=formulas.speedPotential(runnerId,keys);if(!potential)return null;
    const lane=laneActivations.get(runnerId)?.filter(e=>keys.includes(e.key)).map(e=>e.activation);
    if(!lane?.length)return potential;
    const full=build({runnerId}).runners[runnerId],without=compare({runnerId,excludeActivationKeys:keys,excludeEffectTypes:[28]});
    const known=without.known,lookup=known?null:without.cursor();
    let next=0;
    for(const a of lane.sort((a,b)=>a.start-b.start)){
      const end=a.effectiveEnd??a.start;
      next=Math.max(next,firstSampleAt(full.samples,a.start));
      for(;next<full.samples.length-1&&full.samples[next].time<end;next++){
        const sample=full.samples[next],other=lookup?.(next);
        if(other?.reasons.some(r=>r.startsWith('Skill lane-movement'))||!sample.targetActive)return null;
        const target=known?known.targetAt(next):other?.targetActive?.mid;
        if(target==null)return null;
        const area=Math.max(0,sample.targetActive.mid-target)*(full.samples[next+1].time-sample.time);
        potential.min+=area;potential.mid+=area;potential.max+=area;
      }
    }
    return potential;
  }
  return {build,compare,modeSpeeds,physics:formulas.physics,speedPotential,summaryOnly} satisfies ReplayMotionEngine;
}
