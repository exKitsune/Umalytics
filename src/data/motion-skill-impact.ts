import {postProcPotential} from './post-proc';
import {firstSampleAt,pairedSamples,type KnownTrace} from './motion-sample-index';
import type { Race } from './types';
import { preparedFor } from '../analysis/prepared';
import type { RaceAnalysis,SkillActivation } from './analytics';
import type { ReferenceData } from './reference';
import type { EffectUtilization } from './effect-types';
import { motionFor, motionBenefitFor, comparisonFor } from './motion-analysis';
import { activationMotionKey,type MotionBand,type MotionSample } from './race-motion';
import { atTime } from './effect-sampling';
import { accelerationUse } from './acceleration-use';
import { effectValue } from './effect-value';
import type { MotionBenefit } from './motion-benefit';

export interface MotionSkillImpact extends MotionBenefit {
  effects:EffectUtilization[];detail:string;
  /** Sum of per-proc movement scores, with one expected activation as 100%. */
  effectivenessScore?:number|null;
}
export function procEffectiveness(effects:EffectUtilization[]):number|null {
  if(effects.length===0)return null;
  if(effects.length===1){
    const e=effects[0];
    return e.potential?e.potential.score:e.assessedDuration>0?(e.usefulDuration??0)/e.assessedDuration:null;
  }
  // Acceleration supplies the primary score; the speed group adds bonus credit.
  // Target-speed + current-speed components retain their existing average.
  const acceleration=effects.filter(e=>e.kind==='acceleration'),speed=effects.filter(e=>e.kind!=='acceleration');
  if(acceleration.length&&speed.length){
    const base=procEffectiveness(acceleration),bonus=procEffectiveness(speed);
    return base===null||bonus===null?null:base+bonus;
  }
  if(effects.some(e=>e.potential)){
    const scores=effects.map(e=>e.potential?e.potential.score:e.assessedDuration>0?(e.usefulDuration??0)/e.assessedDuration:null);
    return scores.length&&scores.every(s=>s!==null)?scores.reduce<number>((n,s)=>n+s!,0)/scores.length:null;
  }
  const assessed=effects.reduce((n,e)=>n+e.assessedDuration,0);
  return assessed>0?effects.reduce((n,e)=>n+(e.usefulDuration??0),0)/assessed:null;
}
const zero=():MotionBand=>({min:0,mid:0,max:0});
const channels=['min','mid','max'] as const;
const envelope=(b:MotionBand):MotionBand=>({min:Math.min(b.min,b.mid,b.max),mid:b.mid,max:Math.max(b.min,b.mid,b.max)});
const cache=new WeakMap<RaceAnalysis,Map<string,MotionSkillImpact|null>>();
const groupedActivations=new WeakMap<SkillActivation[],Map<number,SkillActivation[]>>();
function activationsFor(rows:SkillActivation[],id:number){
  let groups=groupedActivations.get(rows);
  if(!groups){
    groups=new Map();groupedActivations.set(rows,groups);
    for(const row of rows){
      const key=row.referenceSkillId??row.skillId;
      const group=groups.get(key);
      if(group)group.push(row);else groups.set(key,[row]);
    }
  }
  return groups.get(id);
}
/** Split a linearly sampled interval where self speed crosses either target.
 * The targets are conditional reference scenarios, not recovered native draws. */
function addCrossing(cuts:number[],a:number,b:number){
  if(!(a*b<0))return;
  const value=-a/(b-a);
  let j=cuts.length;
  while(j>0&&cuts[j-1]>value){cuts[j]=cuts[j-1];j--;}
  cuts[j]=value;
}
const creditState=()=>({credit:0,accelerating:0,decelerating:0,full:0,below:0,capped:0,wasted:0});
function targetCredit(cuts:number[],result:ReturnType<typeof creditState>,self:number,after:number,normal:number,normalAfter:number,boost:number,boostAfter:number,benefit:number,benefitAfter:number,dt:number){
  // At most three boundaries per tick. Reuse both buffers for this proc.
  cuts.length=1;
  addCrossing(cuts,self-normal+.03,after-normalAfter+.03);
  addCrossing(cuts,self-boost+.03,after-boostAfter+.03);
  addCrossing(cuts,benefit-.001,benefitAfter-.001);
  cuts.push(1);
  result.credit=result.accelerating=result.decelerating=result.full=result.below=result.capped=result.wasted=0;
  for(let i=1;i<cuts.length;i++){
    const f=(cuts[i-1]+cuts[i])/2,seconds=(cuts[i]-cuts[i-1])*dt,s=self+(after-self)*f,n=normal+(normalAfter-normal)*f,b=boost+(boostAfter-boost)*f,rate=(after-self)/dt;
    if(b<=n+.00001){result.capped+=seconds;continue;}
    // Climbing back to the no-skill speed is not this skill's acceleration.
    if(s<n-.03){result.below+=seconds;result.wasted+=seconds;continue;}
    if(rate<-.02){
      if(benefit+(benefitAfter-benefit)*f>.001){result.full+=seconds;result.decelerating+=seconds;result.credit+=seconds;}
      else result.wasted+=seconds;
      continue;
    }
    if(s>=b-.03){result.full+=seconds;result.credit+=seconds;}
    // Later tiers also get half credit while climbing earlier tiers, starting
    // at the common normal target and ending at their cumulative ceiling.
    else if(rate>.001&&s+0.03>=n){result.accelerating+=seconds;result.credit+=seconds*.5;}
    else result.wasted+=seconds;
  }
  return result;
}
function addTargetScore(component:EffectUtilization,score:ReturnType<typeof creditState>){
  component.usefulDuration!+=score.credit;
  component.acceleratingDuration!+=score.accelerating;
  component.deceleratingEffectiveDuration!+=score.decelerating;
  component.fullyEffectiveDuration!+=score.full;
  component.belowBaselineDuration!+=score.below;
  component.wastedDuration!+=score.wasted;
  component.cappedDuration!+=score.capped;
}
// The common one-component matched skill has no scenario spread, separate
// follow-up budget or missing target. Read the numeric path directly and
// use the same target crossing rules as the full comparison.
function matchedSpeed(samples:MotionSample[],other:KnownTrace,part:EffectUtilization,key:string,
                      begin:number,end:number,expiry:number){
  const cuts=[0],score=creditState();
  for(let i=Math.max(1,firstSampleAt(samples,begin));i<samples.length;i++){
    const p=samples[i-1],q=samples[i];
    if(p.time>=end)break;
    const dt=Math.min(end,q.time)-Math.max(begin,p.time);
    if(dt<=0)continue;
    part.assessedDuration+=dt;
    const benefit=p.constrained!.mid-other.speedAt(i-1);
    if(part.kind==='current-speed'){
      const delta=Math.abs(p.currentSpeedDelta-other.currentAt(i-1));
      const useful=dt*(delta>.00001?Math.min(1,Math.abs(benefit)/delta):0);
      part.usefulDuration!+=useful;
      part.blockedDuration!+=dt-useful;
      continue;
    }
    const normal=other.targetAt(i-1),target=p.targetActive!.mid;
    if(target<normal-.00001){if(p.constrained!.mid<other.speedAt(i-1)-.001)part.usefulDuration!+=dt;continue;}
    // The trace holds p's stack through q's interval, including finish.
    const stack=p.targetStack,ceiling=stack?.ceilings[key];
    if(stack&&ceiling&&ceiling.mid<=stack.floors[key].mid+.00001){part.cappedDuration!+=dt;continue;}
    const base=ceiling&&stack?stack.baseline.mid:normal;
    const afterBase=ceiling?base:other.targetAt(i);
    const boostedAfter=ceiling?.mid??(q.time>=expiry-1e-8?afterBase+target-normal:q.targetActive!.mid);
    targetCredit(cuts,score,p.selfActual!,q.selfActual!,base,afterBase,ceiling?.mid??target,boostedAfter,
      benefit,q.constrained!.mid-other.speedAt(i),dt);
    addTargetScore(part,score);
  }
}
const activationCache=new WeakMap<RaceAnalysis,Map<string,WeakMap<SkillActivation,MotionSkillImpact|null>>>();
export function activationImpact(race:Race,reference:ReferenceData|null,analysis:RaceAnalysis,runnerId:string,a:SkillActivation,courseId?:number|null):MotionSkillImpact|null {
  let runners=activationCache.get(analysis);if(!runners)activationCache.set(analysis,runners=new Map());
  const key=`${courseId??race.courseId}/${runnerId}`;
  let entries=runners.get(key);if(!entries)runners.set(key,entries=new WeakMap());
  if(entries.has(a))return entries.get(a)!;
  const value=calculateActivationImpact(race,reference,analysis,runnerId,a,courseId);entries.set(a,value);return value;
}
function calculateActivationImpact(race:Race,reference:ReferenceData|null,analysis:RaceAnalysis,runnerId:string,a:SkillActivation,courseId?:number|null):MotionSkillImpact|null {
  const branch=reference?.metadata.skills[a.referenceSkillId??a.skillId]?.branches.find((b,i)=>(b.branchIndex??i)===a.effectBranch);
  const postProc=!!branch&&(branch.durationUsage===4||branch.effects.some(e=>(e.additionalActivateType??0)!==0));
  const effects=a.effects.filter(e=>(e.targetType??1)===1&&[21,22,27,31].includes(e.type));
  const laneGain=race.analysisSource==='simulation'&&a.effects.some(e=>(e.targetType??1)===1&&e.type===28);
  if((!effects.length&&!laneGain&&!postProc)||a.effectiveEnd===null||a.effectiveEnd<=a.start)return null;
  const activationKey=activationMotionKey(runnerId,a),keys=[activationKey];
  const withSkill=motionFor(race,reference,analysis,runnerId,courseId,undefined,true),without=comparisonFor(race,reference,analysis,runnerId,courseId,keys);
  const capUse=effects.some(e=>e.type===31)?accelerationUse(race,runnerId,withSkill,'timeline' in without?{start:a.start,end:a.effectiveEnd}:undefined):null;
  const stop=withSkill.samples.at(-1)?.time??race.duration,end=Math.min(stop,a.effectiveEnd);
  const benefit=motionBenefitFor(race,reference,analysis,runnerId,[a],courseId,{full:withSkill,without,keys});
  const types=[...new Set([...effects,...(postProc?branch!.effects.filter(e=>(e.targetType??1)===1&&[21,22,27,31].includes(e.type)):[])].map(e=>e.type===27?'target-speed':e.type===31?'acceleration':'current-speed'))] as EffectUtilization['kind'][];
  // Matched traces clip visible windows at the finish. Preserve the reported
  // full duration as the scoring budget so a late repeat cannot earn 100%
  // from only its brief pre-finish portion.
  const visible=a.effectiveDuration??Math.max(0,a.effectiveEnd-a.start);
  const scheduled=a.effectiveEnd>=stop-1e-6?Math.max(visible,a.duration??0):visible;
  const afterFinish=Math.max(0,scheduled-Math.max(0,stop-a.start));
  const runner=race.runners.find(r=>r.id===runnerId)!;
  const knownAcceleration=effects.filter(e=>e.type===31).reduce((n,e)=>n+(effectValue(runner,a.referenceSkillId??a.skillId,e)??0),0);
  const components:EffectUtilization[]=types.map(kind=>({kind,activeDuration:scheduled,assessedDuration:afterFinish,afterFinishDuration:afterFinish,usefulDuration:0,cappedDuration:0,blockedDuration:0,utilization:null,coverageRate:null,usefulAmongAssessed:null,
    ...(kind==='target-speed'?{scoringConvention:'target-speed-half-credit' as const,acceleratingDuration:0,deceleratingEffectiveDuration:0,fullyEffectiveDuration:0,belowBaselineDuration:0,wastedDuration:0,carryoverEfficiency:null}:{})} satisfies EffectUtilization));
  // A matched path has one scenario. Its useful duration is already
  // accumulated in active-tick order. Only follow-ups need a second sum.
  const exact='timeline' in without;
  const credited=exact?null:new Map(components.map(c=>[c,zero()]));
  const effectTypes=(kind:EffectUtilization['kind'])=>kind==='acceleration'?[31]:kind==='target-speed'?[27]:[21,22];
  const potential=!postProc?null:new Map(components.map(c=>[c,branch?postProcPotential(branch,runner,a.referenceSkillId??a.skillId,race.distance,a,effectTypes(c.kind)):null]));
  const areas=!potential?null:new Map(components.map(c=>[c,{base:0,bonus:0,
    terms:potential.get(c)?effects.filter(e=>effectTypes(c.kind).includes(e.type)).map(e=>({
      start:(e.appliedStart??a.start)-1e-8,end:(e.appliedEnd??a.effectiveEnd!)-1e-8,
      value:effectValue(runner,a.referenceSkillId??a.skillId,e)??0,followUp:e.followUp
    })):[]}]));
  function credit(component:EffectUtilization,channel:keyof MotionBand,useful:number,start:number,dt:number){
    if(credited)credited.get(component)![channel]+=useful;
    const plan=potential?.get(component);if(channel!=='mid'||!plan||plan.maximum===null||plan.duration===null)return;
    const area=areas!.get(component)!;
    let magnitude=0,baseMagnitude=0;
    for(let i=0;i<area.terms.length;i++){
      const term=area.terms[i];if(start<term.start||start>=term.end)continue;
      magnitude+=term.value;if(!term.followUp)baseMagnitude+=term.value;
    }
    const baseFraction=dt>0?Math.max(0,Math.min(1,(a.start+(plan.baseDuration??0)-start)/dt)):0;
    const baseArea=useful*Math.min(baseMagnitude,plan.baseValue)*baseFraction,total=useful*magnitude;
    area.base+=baseArea;area.bonus+=Math.max(0,total-baseArea);
  }
  if(exact&&without.known&&!potential&&components.length===1&&components[0].kind!=='acceleration'){
    matchedSpeed(withSkill.samples,without.known,components[0],activationKey,a.start,end,a.effectiveEnd);
  }else{
    const cuts=[0],scoresForTick=creditState();
    const other=pairedSamples(withSkill.samples,without);
    const scenarios=exact?['mid'] as const:channels;
    for(let i=Math.max(1,firstSampleAt(withSkill.samples,a.start));i<withSkill.samples.length;i++){
      const p=withSkill.samples[i-1],q=withSkill.samples[i];
      if(p.time>=end)break;
      const start=Math.max(a.start,p.time),finish=Math.min(end,q.time),dt=finish-start;
      if(dt<=0)continue;
      const u=other(i-1),v=other(i);
      // A block flag that changes between samples is held from the sample where it
      // is known. The changing bracket stays readable instead of becoming unknown time.
      const heldBlock=p.blockingClamps?null:
        atTime(race,runnerId,p.time)?.blockFrontRunnerIndex??atTime(race,runnerId,q.time)?.blockFrontRunnerIndex;
      const recordedBlocked=heldBlock!=null&&heldBlock>=0;
      const cap=p.constraint.cap;
      const geometryBlocked=p.constraint.kind==='geometry-block'&&cap!==null&&(p.free!==null&&p.free.min>cap+.02||p.selfActual!==null&&p.selfActual<=cap+.02);
      const blocked=recordedBlocked||geometryBlocked;
      for(let part=0;part<components.length;part++){
        const component=components[part];
        // Direct-speed modifiers are added after the front cap; only target and
        // acceleration effects lose use to blocking.
        if(blocked&&!p.blockingClamps&&component.kind!=='current-speed'){component.assessedDuration+=dt;component.blockedDuration!+=dt;continue;}
        if(p.constraint.kind==='unknown'&&p.selfActual===null)continue;
        if(!u||!v||p.selfActual===null||q.selfActual===null||!p.targetActive||!q.targetActive||!u.targetActive||!v.targetActive)continue;
        if(component.kind==='current-speed'){
          const delta=p.currentSpeedDelta-u.currentSpeedDelta;
          const fraction=p.blockingClamps&&p.constrained&&u.constrained&&Math.abs(delta)>.00001?Math.min(1,Math.abs(p.constrained.mid-u.constrained.mid)/Math.abs(delta)):Math.abs(delta)>.00001?1:0;
          component.assessedDuration+=dt;const useful=dt*fraction;component.usefulDuration!+=useful;
          if(p.blockingClamps)component.blockedDuration!+=dt-useful;
          if(credited||potential)for(let j=0;j<scenarios.length;j++)credit(component,scenarios[j],useful,start,dt);
          continue;
        }
        if(component.kind==='acceleration'){
          const rate=(q.selfActual-p.selfActual)/dt;
          component.assessedDuration+=dt;
          if((p.acceleration===null||u.acceleration===null)&&knownAcceleration<=.00001){component.cappedDuration!+=dt;continue;}
          // A zero/negative selected acceleration modifier cannot earn positive
          // acceleration credit merely because the runner's base force is positive.
          for(let j=0;j<scenarios.length;j++){
            const c=scenarios[j];
            const acceleration=p.accelerationRange?.[c]??p.acceleration??knownAcceleration,selected=acceleration-(u.accelerationRange?.[c]??u.acceleration??0);
            if(selected<=.00001)continue;
            const target=p.targetActive[c],targetAfter=q.time>=a.effectiveEnd-1e-8?v.targetActive[c]+p.targetActive[c]-u.targetActive[c]:q.targetActive[c];let useful=0,capped=0;
            const reconstructed=capUse?.get(p.time)?.[c];
            if(reconstructed){useful=reconstructed.useful;capped=reconstructed.capped;}
            else if(p.selfActual<=target+.03&&q.selfActual>=targetAfter-.03&&rate>.001){
              useful=acceleration>0?Math.min(dt,Math.max(0,target-p.selfActual)/acceleration):0;capped=dt-useful;
            }else if(Math.abs(p.selfActual-target)<.03&&Math.abs(q.selfActual-targetAfter)<.03&&Math.abs(rate)<.05)capped=dt;
            else if(p.selfActual<target&&rate>.001)useful=dt;
            if(credited||potential)credit(component,c,useful,start,dt);
            if(c==='mid'){component.usefulDuration!+=useful;component.cappedDuration!+=capped;}
          }
          continue;
        }
        component.assessedDuration+=dt;
        for(let j=0;j<scenarios.length;j++){
          const c=scenarios[j];
          if(p.targetActive[c]<u.targetActive[c]-.00001){const useful=p.constrained&&u.constrained&&p.constrained[c]<u.constrained[c]-.001?dt:0;if(credited||potential)credit(component,c,useful,start,dt);if(c==='mid')component.usefulDuration!+=useful;continue;}
          const stack=p.targetStack,nextStack=q.intervalTargetStack;
          const ceiling=stack?.ceilings[activationKey],nextCeiling=nextStack?.ceilings[activationKey];
          if(ceiling&&stack&&ceiling[c]<=stack.floors[activationKey][c]+.00001){if(c==='mid')component.cappedDuration!+=dt;continue;}
          const normal=ceiling&&stack?stack.baseline[c]:u.targetActive[c];
          const normalAfter=nextCeiling&&nextStack?nextStack.baseline[c]:v.targetActive[c];
          const boosted=ceiling?.[c]??p.targetActive[c];
          const boostedAfter=nextCeiling?.[c]??(q.time>=a.effectiveEnd-1e-8?v.targetActive[c]+p.targetActive[c]-u.targetActive[c]:q.targetActive[c]);
          const benefit=p.constrained&&u.constrained?p.constrained[c]-u.constrained[c]:0,benefitAfter=q.constrained&&v.constrained?q.constrained[c]-v.constrained[c]:0;
          const score=targetCredit(cuts,scoresForTick,p.selfActual,q.selfActual,normal,normalAfter,boosted,boostedAfter,benefit,benefitAfter,dt);
          if(credited||potential)credit(component,c,score.credit,start,dt);
          if(c==='mid')addTargetScore(component,score);
        }
      }
    }
  }
  for(const c of components){
    c.assessedDuration=Math.min(scheduled,c.assessedDuration);c.coverageRate=scheduled>0?Math.min(1,c.assessedDuration/scheduled):0;c.usefulAmongAssessed=c.assessedDuration>0?c.usefulDuration!/c.assessedDuration:null;
    if(c.assessedDuration>0&&scheduled>0){
      const scores=credited?.get(c),mid=c.usefulDuration!/scheduled;
      c.scenarioUtilization=scores?envelope({min:scores.min/scheduled,mid:scores.mid/scheduled,max:scores.max/scheduled}):{min:mid,mid,max:mid};
    }
    c.utilization=c.coverageRate>=.999&&c.scenarioUtilization&&c.scenarioUtilization.max-c.scenarioUtilization.min<.00001?c.usefulAmongAssessed:null;
    const plan=potential?.get(c);
    if(plan){
      const area=areas!.get(c)!,budget=plan.maximum!==null&&plan.duration!==null?plan.maximum*plan.duration:null;
      const complete=c.coverageRate>=.999&&budget!==null&&budget>0;
      const baseScore=complete?Math.max(0,Math.min(1,area.base/budget!)):null,bonusScore=complete?Math.max(0,Math.min(1-baseScore!,area.bonus/budget!)):null;
      c.potential={score:baseScore===null||bonusScore===null?null:baseScore+bonusScore,baseScore,bonusScore,maximumMagnitude:plan.maximum,maximumDuration:plan.duration};
    }
    if(c.assessedDuration===0){c.usefulDuration=null;c.cappedDuration=null;c.blockedDuration=null;}
  }
  return {...benefit,effects:components,effectivenessScore:procEffectiveness(components),
    detail:'Gain compares movement with and without this skill in the same replay context. Acceleration’s full head start is direct gain. Carryover is retained speed from speed effects. The two parts are counted once. Time is an equivalent travel saving, not a rerun finish time.'+(laneGain?' Lane skills include their forward-speed bonus during actual lane changes. The path and other runners stay fixed; escaping a block is not attributed to the skill.':'')};
}
export function motionSkillImpact(race:Race,reference:ReferenceData|null,analysis:RaceAnalysis,runnerId:string,skillId:number,courseId?:number|null):MotionSkillImpact|null {
  if((analysis.source==='simulation'||analysis.source==='recorded'))return preparedFor(analysis)?.runners[runnerId]?.impacts[skillId]??null;
  const ready=preparedFor(analysis)?.runners[runnerId];if(ready&&(courseId==null||courseId===race.courseId)&&skillId in ready.impacts)return ready.impacts[skillId];
  let map=cache.get(analysis);if(!map)cache.set(analysis,map=new Map());const key=`${courseId??race.courseId}/${runnerId}/${skillId}`;
  if(map.has(key))return map.get(key)!;
  const rows=analysis.runners[runnerId]?.skillActivations;
  const activations=rows&&activationsFor(rows,skillId);
  if(!activations)return null;
  const result=impactsForActivations(race,reference,analysis,runnerId,activations,courseId,true);
  map.set(key,result);
  return result;
}
// Projected simulator rows already own the ordered list of procs for
// this skill. A summary consumes the result once and needs no UI cache.
export function impactsForActivations(race:Race,reference:ReferenceData|null,analysis:RaceAnalysis,runnerId:string,
                                      activations:SkillActivation[],courseId?:number|null,memoize=false):MotionSkillImpact|null {
  if(!activations.length)return null;
  const calculate=memoize?activationImpact:calculateActivationImpact;
  if(activations.length===1)return calculate(race,reference,analysis,runnerId,activations[0],courseId);
  const values=activations.map(a=>calculate(race,reference,analysis,runnerId,a,courseId)).filter((v):v is MotionSkillImpact=>v!==null);
  return values.length===0?null:values.length===1?values[0]:combineImpacts(values,motionBenefitFor(race,reference,analysis,runnerId,activations,courseId));
}
function combineImpacts(values:MotionSkillImpact[],benefit:MotionBenefit):MotionSkillImpact {
  const kinds=[...new Set(values.flatMap(v=>v.effects.map(e=>e.kind)))];
  const effects:EffectUtilization[]=kinds.map(kind=>{
    const rows=values.flatMap(v=>v.effects.filter(e=>e.kind===kind));
    const active=rows.reduce((n,r)=>n+(r.activeDuration??0),0),assessed=rows.reduce((n,r)=>n+r.assessedDuration,0);
    const num=(key:keyof EffectUtilization)=>rows.reduce((n,r)=>n+(typeof r[key]==='number'?r[key] as number:0),0);
    const scored=rows.some(r=>r.scoringConvention==='target-speed-half-credit');
    const useful=num('usefulDuration'),full=num('fullyEffectiveDuration'),half=num('acceleratingDuration');
    const scenario=rows.every(r=>r.scenarioUtilization)?envelope({min:rows.reduce((n,r)=>n+r.scenarioUtilization!.min*(r.activeDuration??0),0)/active,mid:useful/active,max:rows.reduce((n,r)=>n+r.scenarioUtilization!.max*(r.activeDuration??0),0)/active}):undefined;
    const potential=rows.some(r=>r.potential)?{
      score:rows.every(r=>r.potential?.score!=null)?rows.reduce((n,r)=>n+r.potential!.score!,0)/rows.length:null,
      baseScore:rows.every(r=>r.potential?.baseScore!=null)?rows.reduce((n,r)=>n+r.potential!.baseScore!,0)/rows.length:null,
      bonusScore:rows.every(r=>r.potential?.bonusScore!=null)?rows.reduce((n,r)=>n+r.potential!.bonusScore!,0)/rows.length:null,
      maximumMagnitude:null,maximumDuration:rows.every(r=>r.potential?.maximumDuration!=null)?rows.reduce((n,r)=>n+r.potential!.maximumDuration!,0):null,
    }:undefined;
    return {...(potential?{potential}:{}),kind,activeDuration:active,assessedDuration:assessed,afterFinishDuration:num('afterFinishDuration'),usefulDuration:useful,cappedDuration:num('cappedDuration'),blockedDuration:num('blockedDuration'),
      coverageRate:active>0?Math.min(1,assessed/active):0,usefulAmongAssessed:assessed>0?useful/assessed:null,
      utilization:active>0&&Math.abs(active-assessed)<1e-3&&scenario&&scenario.max-scenario.min<1e-5?useful/active:null,scenarioUtilization:scenario,
      ...(scored?{scoringConvention:'target-speed-half-credit' as const,acceleratingDuration:half,deceleratingEffectiveDuration:num('deceleratingEffectiveDuration'),fullyEffectiveDuration:full,belowBaselineDuration:num('belowBaselineDuration'),wastedDuration:num('wastedDuration')}:{})};
  });
  const scores=values.map(v=>v.effectivenessScore??procEffectiveness(v.effects));
  return {...benefit,effects,effectivenessScore:scores.every(s=>s!==null)?scores.reduce<number>((n,s)=>n+s!,0):null,
    reasons:[...new Set([...benefit.reasons,...values.flatMap(v=>v.reasons)])],detail:values[0].detail};
}
