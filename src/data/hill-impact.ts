import {firstSampleAt} from './motion-sample-index';
import type { Race, Runner } from './types';
import type { RunnerAnalysis, RaceAnalysis } from './analytics';
import type { CourseReference } from './reference';
import type { ContributionTotal, HillImpact } from './effect-types';
import { sampleCursor, crossing, observedWindow, stopTime, trace } from './effect-sampling';
import { mechanicsContext, hpDrain } from './mechanics-model';
import { effectiveStrategyCode } from './skill-details';
import { selfSpeedAt, statusHpFactor } from './mechanics-effects';

/** Uphill target penalty is a reference steady-speed equivalent. It is not an
 * observed split of travel time from acceleration, blocking or active skills. */
export function hillImpactsFor(race:Race,runner:Runner,course:CourseReference|null,detail:RunnerAnalysis,analysis:RaceAnalysis,summaryOnly=false):HillImpact[] {
  if(!course||course.distance!==race.distance)return [];
  const power=detail.statBreakdown.stats.power.final,ctx=summaryOnly?null:mechanicsContext(race,runner,course,detail.statBreakdown,effectiveStrategyCode(runner,detail.skillRows));
  const drain=ctx?hpDrain(ctx):null;
  const downhill=summaryOnly?[]:detail.intervals.filter(i=>i.kind==='downhill-mode-model');
  const cursor=summaryOnly?null:sampleCursor(race,runner.id);
  // Batch metrics use uphill distance only. Downhill gain comes from
  // the mode comparison, and observed HP belongs to the detailed cards.
  return course.slopes.filter(s=>(summaryOnly?s.slopePercent>0:s.slopePercent!==0)&&s.start<course.distance).map(slope=>{
    const distanceEnd=Math.min(course.distance,slope.start+slope.length),start=crossing(race,runner.id,slope.start),crossEnd=crossing(race,runner.id,distanceEnd),end=crossEnd===null?null:Math.min(stopTime(race,runner.id),crossEnd);
    const duration=start!==null&&end!==null&&end>=start?end-start:null,up=slope.slopePercent>0;
    const penalty=power!==null?Math.abs(slope.slopePercent)*200/power:null,mitigation=power!==null&&up?Math.abs(slope.slopePercent)*200*(1/1000-1/power):null;
    let assessed=0,distanceDelta=0,timeDelta=0,hpDelta=0,hpSeconds=0,powerTime=0,powerSeconds=0,modeDuration=0;
    // For a fully covered uphill the distance integral depends only on
    // the penalty and exact step lengths. Keep the same 15 Hz summation
    // order, including the partial step. Gaps retain the sampled path.
    let covered=summaryOnly&&up&&penalty!==null&&start!==null&&end!==null;
    if(covered){
      const rows=trace(race,runner.id);
      covered=rows.length>0&&rows[0].time<=start!&&rows[rows.length-1].time>=end!;
      for(let i=Math.max(0,firstSampleAt(rows,start!)-1);covered&&i<rows.length;i++){
        if(i>0&&rows[i-1].time>end!)break;
        const sample=rows[i].sample;
        covered=sample.distance!==null&&sample.speed!==null&&sample.speed>0;
      }
    }
    if(covered){
      for(let time=start!;time<end!-1e-6;){
        const finish=Math.min(end!,time+1/15),dt=finish-time;
        assessed+=dt;distanceDelta-=penalty!*dt;time=finish;
      }
    }else if(start!==null&&end!==null&&(up||downhill.some(i=>i.start<end&&(i.end??i.start)>start))){
      const samples=cursor??sampleCursor(race,runner.id);
      for(let time=start;time<end-1e-6;){const finish=Math.min(end,time+1/15),dt=finish-time,mid=(time+finish)/2,p=samples.at(mid);time=finish;
        if(!p||p.speed===null||p.distance===null||p.speed<=0)continue;
        if(up){if(penalty===null)continue;assessed+=dt;distanceDelta-=penalty*dt;timeDelta+=penalty/(p.speed+penalty)*dt;
          if(mitigation!==null&&p.speed-mitigation>0){powerTime+=(1-p.speed/(p.speed-mitigation))*dt;powerSeconds+=dt;}
        }else{
          let mode;
          for(const i of downhill)if(mid>=i.start&&mid<(i.end??i.start)){mode=i;break;}
          if(!mode)continue;
          const bonus=mode.model?.speedDelta;if(bonus==null||p.speed-bonus<=0)continue;
          assessed+=dt;modeDuration+=dt;distanceDelta+=bonus*dt;timeDelta-=bonus/(p.speed-bonus)*dt;
          if(ctx&&drain){const self=selfSpeedAt(race,analysis,runner.id,mid,p.speed);if(self!==null&&p.hp!==null&&p.hp>0){const full=drain(self,p.distance),without=drain(Math.max(0,self-bonus),p.distance);if(full!==null&&without!==null){const factor=statusHpFactor(detail.intervals,mid,ctx.style,'downhill-mode');hpDelta+=(full*.4-without)*factor*dt;hpSeconds+=dt;}}}
        }
      }
    }
    const observed=!summaryOnly&&start!==null&&end!==null?observedWindow(race,runner.id,start,end):{observedDistance:null,observedHpConsumed:null,observedHpRecovered:null};
    const modelDistance=assessed>0?distanceDelta:null,modelTime=!covered&&assessed>0?timeDelta:null,modelHp=!up&&assessed>0&&Math.abs(hpSeconds-assessed)<1e-4?hpDelta:null;
    return {kind:up?'uphill':'downhill',start,end,distanceStart:slope.start,distanceEnd,slopePercent:slope.slopePercent,duration,assessedDuration:assessed,
      evidence:assessed>0?'estimated':'unknown',modeledSpeedDelta:up&&penalty!==null?-penalty:!up&&modeDuration>0?0.3+Math.abs(slope.slopePercent)/10:null,
      powerMitigationSpeed:mitigation,powerReference:1000,powerTimeDelta:duration!==null&&Math.abs(powerSeconds-duration)<1e-4?powerTime:null,
      modeDuration:up?null:modeDuration,modeledHpSaved:modelHp===null?null:-modelHp,...observed,modeledDistanceDelta:modelDistance,modeledTimeDelta:modelTime,modeledHpDelta:modelHp,
      detail:up?`Reference uphill target-speed penalty = grade ×200 / final power. Distance/time are a steady-target equivalent at retained observed speed, not measured hill-caused loss; acceleration, speed caps and blocking can reduce or change realization. Power comparison is against1000 final power, all other sampled conditions fixed. Negative powerTimeDelta means the actual-power model is faster. ${duration===null?'Slope crossing coverage is incomplete.':''}`
        :`Reference downhill-mode target bonus0.3+abs(grade)/10 and HP factor0.4, only over identified modeled downhill-mode windows (${modeDuration.toFixed(2)} s of ${duration?.toFixed(2)??'?'} s). Unidentified parts remain unassessed; absence of a model candidate is not proof that downhill mode was off. HP savings compare the reference curve at retained speed against speed without this bonus; not observed causal savings. Resolved current-speed modifiers are removed for the self-speed HP curve; known compound status factors are held fixed. Unknown scaling/timing withholds HP; interactions remain a conditional model.`} satisfies HillImpact;
  });
}
export function hillTotals(values:HillImpact[]):Record<'uphill'|'downhill',ContributionTotal>{
  const total=(kind:'uphill'|'downhill'):ContributionTotal=>{const rows=values.filter(v=>v.kind===kind),complete=rows.every(v=>v.duration!==null&&Math.abs(v.assessedDuration-v.duration)<1e-4),overlap=rows.some((v,i)=>v.start!==null&&rows.slice(0,i).some(p=>p.end!==null&&p.end>v.start!));
    const sum=(key:'observedDistance'|'observedHpConsumed'|'observedHpRecovered'|'modeledDistanceDelta'|'modeledTimeDelta'|'modeledHpDelta',modeled=false)=>!overlap&&(!modeled||complete)&&rows.every(v=>v[key]!==null)?rows.reduce((n,v)=>n+v[key]!,0):null;
    return {intervals:rows.length,duration:rows.reduce((n,v)=>n+(v.duration??0),0),assessedDuration:rows.reduce((n,v)=>n+v.assessedDuration,0),observedDistance:sum('observedDistance'),observedHpConsumed:sum('observedHpConsumed'),observedHpRecovered:sum('observedHpRecovered'),modeledDistanceDelta:sum('modeledDistanceDelta',true),modeledTimeDelta:sum('modeledTimeDelta',true),modeledHpDelta:sum('modeledHpDelta',true),detail:`${kind} reference contributions. Totals require complete nonoverlapping slope/window coverage; otherwise they stay unknown. Per-slope entries can expose assessed subsets. ${rows.map(v=>v.detail).filter((d,i,a)=>a.indexOf(d)===i).join(' ')}`};};
  return {uphill:total('uphill'),downhill:total('downhill')};
}
