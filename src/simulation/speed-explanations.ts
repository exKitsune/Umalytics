import type {Race,Runner} from '../data/types';
import {runnerName,skillName,type ReferenceData} from '../data/reference';
import type {SpeedChange,SpeedChangeReason} from '../data/speed-changes';
import {motionIndex as m,paceModes,type DecisionEvent} from './trace';
import type {LaneBonusTick} from './lane-bonus';

// Preserve the exact displayed decimal strings. The dashboard stores
// this pattern once, without reparsing thousands of generated sentences.
const tickParts=["Executed tick ", ": target ", " m/s (base ", ", section ", ", pace ×", "); acceleration ", " m/s² over ", " s. Before clamp ", " → self speed ", " → after current-speed effects ", " → final ", " m/s. Self/final cuts ", " / ", " m/s; floor ", ", ceiling ", " m/s. Separate clamp stages are not added as race-time loss."];
export const tickPattern=tickParts.join('\u0001n');
const tickNumbers=new WeakMap<SpeedChangeReason,string[]>();
export function formattedTick(reason:SpeedChangeReason){return tickNumbers.get(reason);}
const signed=(n:number)=>(n>=0?'+':'')+n.toFixed(3);
const tickColumns=[m.tick,m.target,m.base,m.section,m.pace,m.acceleration,m.dt,m.unclamped,m.selfSpeed,m.skillSpeed,m.speed,m.selfLoss,m.finalLoss,m.minimum,m.cap];
function tickFormatter(){
  // Tick fields such as the phase target and floor can be unchanged for
  // hundreds of frames. Reuse only exact matches at the same precision.
  const last:number[]=[],strings:string[]=[];
  return (row:number[],out:string[])=>{
    out[0]=String(row[m.tick]);
    for(let i=1;i<tickColumns.length;i++){
      const col=tickColumns[i],n=row[col];
      if(last[i]!==n){
        strings[i]=col===m.section||col===m.acceleration?signed(n):n.toFixed(4);
        last[i]=n;
      }
      out[i]=strings[i];
    }
  };
}
const tickDetail:PropertyDescriptor={
  enumerable:true,configurable:true,
  get(this:SpeedChangeReason){
    const numbers=tickNumbers.get(this)!;
    let text=tickParts[0];
    for(let j=0;j<numbers.length;j++)text+=numbers[j]+tickParts[j+1];
    return text;
  }
};

/** Mirror the matched engine's one-shot slope events and inclusive boundaries.
 * The motion position is the position used by the current tick's course pass. */
export function traceSlopeGrades(rows:number[][],slopes:{start:number;length:number;slopePercent:number}[]):number[]{
  let next=0,region:number|null=null,end=0,grade=0;
  return rows.map(row=>{
    if(row[m.tick]<=1)return 0; // First moving pass has no course-event update.
    const position=Math.fround(row[m.position]);
    while(next<slopes.length&&position>=Math.fround(slopes[next].start)){
      const event=slopes[next++];
      const index=slopes.findIndex(s=>Math.sign(s.slopePercent)===Math.sign(event.slopePercent)
        &&Math.fround(s.start)<=position&&position<=Math.fround(Math.fround(s.start)+Math.fround(s.length)));
      region=index<0?null:index;
      grade=region===null?0:Math.fround(event.slopePercent);
      if(region!==null)end=Math.fround(Math.fround(slopes[region].start)+Math.fround(slopes[region].length));
    }
    if(region!==null&&position>end){region=null;grade=0;}
    return grade;
  });
}

/** Explain the executed velocity pipeline directly, including ordinary ticks
 * between skill/status transitions. No causal fitting to sampled positions. */
export function explainTraceSpeed(race:Race,runner:Runner,reference:ReferenceData|null,rows:number[][],events:DecisionEvent[],laneBonus:LaneBonusTick[]=[],pool?:SpeedChange[]):SpeedChange[]{
  const changes:SpeedChange[]=[],effects=events.filter(e=>['effect-applied','effect-ended'].includes(e.kind)).sort((a,b)=>a.time-b.time);let effectIndex=0;
  const grades=traceSlopeGrades(rows,reference?.courses[race.courseId??-1]?.slopes??[]);
  const initialPower=events.find(e=>e.kind==='initial-stats')?.data.power;
  const applied=effects.filter(e=>e.kind==='effect-applied').map(e=>{
    const expected=e.time+Number(e.data.duration);
    return {start:e.time,end:Number(e.data.duration)<0?Infinity:effects.find(x=>x.kind==='effect-ended'&&x.skillId===e.skillId&&x.sequence>e.sequence&&x.time>=expected-.001&&x.time<=expected+.2)?.time??expected,
      type:Number(e.data.type),skillId:e.skillId,value:Number(e.data.modifier)};
  });
  const powerEffects=applied.filter(e=>e.type===3&&e.start>0);
  const movementTypes=new Set([1,3,4,21,22,27,28,31]);
  const movementIds=new Set(effects.filter(e=>e.kind==='effect-applied'&&movementTypes.has(Number(e.data.type))).map(e=>e.skillId));
  const effectName=(id:string)=>id==='asitame'?'Power release':id==='staminasyoubu'?'Stamina limit break':/^\d+$/.test(id)?skillName(reference,Number(id)):null;
  // Keep application order. The same modifier label can cover hundreds of ticks.
  const changesSpeed=applied.filter(e=>[21,22,27,31].includes(e.type)).map(e=>{
    const name=effectName(e.skillId);
    const unit=e.type===31?'m/s² acceleration':e.type===27?'m/s target':'m/s current speed';
    return {...e,label:name?name+' '+signed(e.value)+' '+unit:null};
  });
  const format=tickFormatter();
  const statusFlags=[[m.forceIn,'Inward positioning'],[m.spotStruggle,'Spot struggle'],[m.duel,'Dueling']] as const;
  let previousUphill=0,previousDownhill=0;
  for(let i=0;i<rows.length;i++){
    const r=rows[i],p=rows[i-1],start=r[m.time],end=Math.min(runner.finishTimeRaw??race.duration,rows[i+1]?.[m.time]??start+r[m.dt]);
    if(end<=start)continue;
    const from=p?.[m.speed]??0,to=r[m.speed],labels:string[]=[];
    if(r[m.hp]<=0)labels.push(to<from-.00001?'HP-empty deceleration':'HP empty · minimum speed');
    else if(r[m.unclamped]>(p?.[m.selfSpeed]??0)+.00001)labels.push(r[m.spurt]?'Last-spurt acceleration':'Accelerating toward target');
    else if(p&&r[m.unclamped]<p[m.selfSpeed]-.00001)labels.push('Settling to lower target');
    const lane=laneBonus[i],priorLane=laneBonus[i-1];
    if(lane?.active)labels.push(`${lane.skillIds.map(id=>skillName(reference,id)).join(' / ')} lane bonus${lane.bonus===null?'':` +${lane.bonus.toFixed(3)} m/s`}`);
    else if(lane?.active===false&&priorLane?.active)labels.push(`${priorLane.skillIds.map(id=>skillName(reference,id)).join(' / ')} lane bonus ends${priorLane.bonus===null?'':` (−${priorLane.bonus.toFixed(3)} m/s target)`}`);
    for(const e of changesSpeed){
      if(!e.label||!(e.start<start&&start<e.end))continue;
      if(e.type===21||e.type===22||r[m.hp]>0&&(e.type===27||r[m.acceleration]>0))labels.push(e.label);
    }
    let bonus=0;
    for(const e of powerEffects)if(start>=e.start&&start<e.end)bonus+=e.value;
    const power=typeof initialPower==='number'?Math.min(2000,Math.max(1,initialPower+bonus)):null;
    const grade=grades[i],uphill=r[m.hp]>0&&grade>0?(power===null?null:Math.fround(grade*(200/Math.fround(power)))):0;
    if(uphill===null||uphill>0)labels.push(`Uphill${uphill===null?'':` −${uphill.toFixed(3)} m/s target`}${r[m.acceleration]>0?'; lower base acceleration':''}`);
    else if(previousUphill>0)labels.push(r[m.hp]>0?`Uphill penalty ends (+${previousUphill.toFixed(3)} m/s target)`:'HP-empty target replaces hill adjustment');
    previousUphill=uphill??0;
    const downhill=r[m.hp]>0&&grade<0&&r[m.downhill]===1?.3+Math.abs(grade)/10:0;
    if(downhill>0)labels.push(`Downhill boost +${downhill.toFixed(3)} m/s target`);
    else if(previousDownhill>0)labels.push(`Downhill boost ends (−${previousDownhill.toFixed(3)} m/s target)`);
    previousDownhill=downhill;
    if(p&&r[m.spurt]!==p[m.spurt])labels.push(`Last spurt ${r[m.spurt]?'starts':'ends'}`);
    if(p&&Math.abs(r[m.section]-p[m.section])>.00001)labels.push(`Section target ${signed(r[m.section])} m/s`);
    if(p&&Math.abs(r[m.base]-p[m.base])>.00001)labels.push(`${r[m.spurt]?'Spurt':'Phase'} base ${r[m.base].toFixed(3)} m/s`);
    if(p&&(Math.abs(r[m.pace]-p[m.pace])>.00001||r[m.paceMode]!==p[m.paceMode]))labels.push(r[m.paceMode]===0?`${paceModes[p[m.paceMode]]} ends`:`${paceModes[r[m.paceMode]]} ×${r[m.pace].toFixed(3)}`);
    if(p&&r[m.downhill]!==p[m.downhill])labels.push(`Downhill mode ${r[m.downhill]?'starts':'ends'}`);
    for(const [column,name] of statusFlags){
      if(p&&r[column]!==p[column])labels.push(`${name} ${r[column]?'starts':'ends'}`);
    }
    if(p&&(r[m.rushing]>0)!==(p[m.rushing]>0))labels.push(`Rushed ${r[m.rushing]>0?'starts':'ends'}`);
    if(r[m.rushing]===4)labels.push('Rushed target speed ×1.040');
    else if(p?.[m.rushing]===4)labels.push('Rushed speed boost ends');
    if(r[m.forceIn]===1)labels.push(`Inward positioning +${r[m.forceInCoefficient].toFixed(3)} m/s target`);
    const selfCut=r[m.selfLoss],finalCut=r[m.finalLoss];
    if(selfCut>0||finalCut>0){const blocker=race.runners.find(other=>other.index===r[m.blocker]);labels.push(blocker?`Blocked by ${runnerName(reference,blocker)}`:'Speed ceiling');}
    else if(p&&Math.max(p[m.selfLoss],p[m.finalLoss])>0)labels.push(p[m.blocker]>=0?'Traffic speed cut ends':'Speed ceiling no longer limiting');
    const adjustment=r[m.skillSpeed]-r[m.selfSpeed];
    if(Math.abs(adjustment-(p?p[m.skillSpeed]-p[m.selfSpeed]:0))>.00001)labels.push(`Current-speed effects ${signed(adjustment)} m/s`);
    if(r[m.selfSpeed]>r[m.unclamped]+.00001)labels.push('Minimum-speed floor');
    while(effectIndex<effects.length&&effects[effectIndex].time<=start){const e=effects[effectIndex++];
      const name=effectName(e.skillId),type=Number(e.data.type),modifier=Number(e.data.modifier);
      // Expiry callbacks have no type. Consult the applied effects so a
      // vision-only expiry cannot masquerade as a cause of a velocity change.
      if(name&&(e.kind==='effect-ended'?movementIds.has(e.skillId):movementTypes.has(type))){
        const magnitude=e.kind==='effect-applied'&&Number.isFinite(modifier)?
          type===31?` · ${signed(modifier)} m/s² acceleration`:type===27?` · ${signed(modifier)} m/s target`:
          [21,22].includes(type)?` · ${signed(modifier)} m/s current speed`:type===28?' · lane movement':'':'';
        labels.push(`${name} ${e.kind==='effect-ended'?'ends':'applies'}${magnitude}`);
      }
    }
    if(p&&Math.abs(r[m.target]-p[m.target])>.00001)labels.push(`Target ${signed(r[m.target]-p[m.target])} m/s`);
    if(!labels.length)labels.push(Math.abs(to-from)<.00001?'Speed steady':'Velocity adjustment');
    const label=labels.length===1?labels[0]:[...new Set(labels)].join(' · ');
    let change=pool?.[changes.length];
    if(!change){
      const reason:SpeedChangeReason={label,evidence:'simulated',start,end};
      tickNumbers.set(reason,[]);
      Object.defineProperty(reason,'detail',tickDetail);
      change={start,end,from,to,reasons:[reason]};
      if(pool)pool[changes.length]=change;
    }else{
      const reason=change.reasons[0];
      reason.label=label;
      change.start=reason.start=start;change.end=reason.end=end;
      change.from=from;change.to=to;
    }
    format(r,tickNumbers.get(change.reasons[0])!);
    changes.push(change);
  }
  return changes;
}
