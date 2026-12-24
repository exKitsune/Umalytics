import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {gzip,ungzip} from 'pako';
import {loadReference} from '../scripts/offline-analysis';
import {projectSimulation,ProjectionWorkspace} from '../src/simulation/project';
import {enrichSimulation} from '../src/simulation/enrich';
import {simulationConditions,simulationRestriction,summaryRestriction} from '../src/simulation/conditions';
import {atTime,crossing,sampleCursor,indexSimulationFrames,simulationLandmarks,trace as runnerTrace} from '../src/data/effect-sampling';
import {createTraceMotionEngine,MotionWorkspace} from '../src/simulation/replay-motion';
import {packDashboard} from '../src/analysis/dashboard-codec';
import {mechanicsContext,movementLimits,baselineTarget,baseAcceleration} from '../src/data/mechanics-model';
import {packDerived,restoreDerived} from '../src/simulation/derived-cache';
import {motionIndex as m,TRACE_SCHEMA,type DecisionEvent} from '../src/simulation/trace';
import {activationMotionKey,createRaceMotionEngine} from '../src/data/race-motion';
import {measureMotionBenefit} from '../src/data/motion-benefit';
import {traceLaneBonus,laneBonusStatuses} from '../src/simulation/lane-bonus';
import type {Race} from '../src/data/types';

const report=JSON.parse(execFileSync('python',['tests/globalsim/export_contract_fixtures.py'],{encoding:'utf8',windowsHide:true})).trial;
const reference=await loadReference();
const id=840001;
reference.metadata.skills[id]={name:'Synthetic direct speed',rarity:1,activateLot:0,branches:[{branchIndex:0,condition:'always==1',rawDuration:20000,durationUsage:1,effects:[{type:21,rawValue:10000,valueUsage:1,levelUsage:1,targetType:1}]}]} as any;
reference.metadata.skillNames[id]='Synthetic direct speed';
const runner={id:'r0',index:0,gate:1,name:'Synthetic runner',charaId:null,cardId:null,trainer:null,strategy:'Pace Chaser',strategyCode:2,finishTime:4,finishTimeRaw:4,finishOrder:1,stats:{speed:800,stamina:800,power:800,guts:800,wisdom:800},skills:[{id,level:1}]};
const race:Race={id:'test',title:'Synthetic fixed replay',source:'normalized',sourceLabel:'test',distance:2500,duration:4,courseId:10506,runners:[runner],frames:[],events:[],warnings:[],synthetic:true};
let sequence=0;
const event=(kind:string,time:number,data:DecisionEvent['data'],skillId=String(id),horseIndex=0):DecisionEvent=>({kind,time,lastTime:time,tick:Math.round(time*10),lastTick:Math.round(time*10),sequence:++sequence,lastSequence:sequence,count:1,stage:'activation',skillId,horseIndex,detail:0,data});
const events=[event('initial-stats',0,{speed:800,stamina:800,power:800,guts:800,wisdom:800},''),event('skill-activated',1,{}),event('effect-evaluated',1,{type:21,ability:0,modifier:1,duration:2}),event('effect-applied',1,{type:21,ability:0,modifier:1,duration:2}),event('effect-ended',3,{}),
  event('spurt-input',3,{position:2000,hp:300,max_speed:24,base_speed:20,distance:2500,wisdom:800},''),
  ...[24,23,22].map(speed=>event('spurt-search',3,{speed,start:2000,feasible:true},'')),
  event('spurt-roll',3,{speed:24,start:2000,roll:80,threshold:40,passed:false},''),event('spurt-roll',3,{speed:23,start:2000,roll:20,threshold:40,passed:true},''),event('spurt-accepted',3,{speed:23,start:2000},'')];
const motion=Array.from({length:40},(_,i)=>{const r=Array(43).fill(0),time=i/10,speed=20+(time>=1&&time<3?1:0);Object.assign(r,{[m.horse]:0,[m.time]:time,[m.dt]:.1,[m.tick]:i,[m.hp]:400,[m.position]:500+time*20,[m.base]:20,[m.target]:20,[m.acceleration]:2,[m.minimum]:1,[m.cap]:30,[m.blocker]:-1,[m.unclamped]:20,[m.selfSpeed]:20,[m.skillSpeed]:speed,[m.speed]:speed,[m.phase]:1,[m.pace]:1});return r;});
report.simulation.capabilities.hiddenState='simulated_trace';
report.simulation.modeled={results:[{finishOrder:0,finishTime:4,finishTimeRaw:4,startDelayTime:0,actualLastSpurtStartDistance:-1}],frames:[...motion,motion.at(-1)!].map((r:number[],i:number)=>({t:i/10,horses:[{pos:i*2,speed:r[m.speed],hp:400,lane:0,temptationMode:0,blockFrontHorseIndex:-1}]})),skillEvents:[{horseIndex:0,skillId:id,t:1,duration:2}],decisionTrace:{schema:TRACE_SCHEMA,complete:true,dropped:0,events,motion,motionColumns:[]}};
const trace=report.simulation.modeled.decisionTrace;
const value=projectSimulation(race,report,reference)!;
const analysis={...value.analysis,source:undefined};
const engine=createTraceMotionEngine(value.race,reference,analysis,trace);
const activation=analysis.runners.r0.skillActivations[0],key=activationMotionKey('r0',activation);
const full=engine.build({runnerId:'r0'}).runners.r0;
assert.deepEqual(full.samples.slice(0,-1).map(s=>s.constrained!.mid),motion.map(r=>r[m.speed]),'No-removal path is exactly native, never inferred');
const without=engine.build({runnerId:'r0',excludeActivationKey:key}).runners.r0;
const benefit=measureMotionBenefit(full,without,[{start:1,end:3}]);
assert.ok(Math.abs(benefit.distance!.mid-2)<1e-8,'1 m/s for two seconds = 2 m');
assert.ok(Math.abs(benefit.time!.mid+.1)<1e-8,'2 m at 20 m/s = .1 s equivalent travel time');
assert.equal(benefit.coverage,1);
assert.ok(without.samples.every(s=>s.constrained!.mid===20));
assert.equal(engine.build({runnerId:'r0',excludeActivationKey:key}).runners.r0,without,'Repeated comparisons reuse indexed paths');
// Mixed speed + HP/lane effects keep the trace's HP and field positions fixed.
// They must not require a reference-course formula to remove a known speed bonus.
const mixedAnalysis=structuredClone(analysis);
mixedAnalysis.runners.r0.skillActivations[0].effects.push(...[9,28].map(type=>({type,rawValue:1000,evaluatedValue:.1,valueUsage:1,levelUsage:0,targetType:1})));
const mixed=createTraceMotionEngine({...value.race,courseId:null},reference,mixedAnalysis,trace);
const mixedWithout=mixed.build({runnerId:'r0',excludeActivationKey:key}).runners.r0;
assert.deepEqual(mixedWithout.samples.map(s=>s.constrained),without.samples.map(s=>s.constrained));
const mixedBenefit=measureMotionBenefit(mixed.build().runners.r0,mixedWithout,[{start:1,end:3}],mixed.build({runnerId:'r0',excludeActivationKey:key,excludeEffectTypes:[21,22,27]}).runners.r0,mixed.speedPotential('r0',[key]));
assert.equal(mixedBenefit.coverage,1);assert.equal(mixedBenefit.carryoverComplete,true);assert.equal(mixedBenefit.carryoverEfficiency,0);
const blockedTrace=structuredClone(trace);
blockedTrace.motion.forEach((r:number[])=>{r[m.cap]=20;r[m.blocker]=1;r[m.finalLoss]=r[m.skillSpeed]-20;r[m.speed]=20;});
const blocked=createTraceMotionEngine(value.race,reference,analysis,blockedTrace);
const noGain=measureMotionBenefit(blocked.build().runners.r0,blocked.build({excludeActivationKey:key}).runners.r0,[{start:1,end:3}]);
assert.equal(noGain.distance!.mid,0,'Final cap removes the entire direct-speed gain');
assert.ok(Math.abs(noGain.blockedDistance!.mid-2)<1e-8);

// Lane skills grant one shared target bonus while the prior tick moved.
// An overlap correction alone must not earn that bonus.
const laneReport=structuredClone(report),laneRace=structuredClone(race),laneTrace=laneReport.simulation.modeled.decisionTrace,laneReference=structuredClone(reference);
laneReference.metadata.skills[id].branches[0].effects[0].type=28;
laneTrace.events=[event('initial-stats',0,{speed:800,stamina:800,power:800,guts:800,wisdom:800},''),
  event('skill-activated',.5,{}),event('effect-evaluated',.5,{type:28,ability:0,modifier:.1,duration:1.5}),
  event('effect-applied',.5,{type:28,ability:0,modifier:.1,duration:1.5}),event('effect-ended',2,{})];
let laneSpeed=20;
laneTrace.motion.forEach((r:number[],i:number)=>{
  const target=20+(i>=6&&i<=15?.4:0);
  laneSpeed=laneSpeed<target?Math.min(target,laneSpeed+.2):Math.max(target,laneSpeed-.08);
  r[m.lane]=Math.max(0,Math.min(10,i-4))*.01;r[m.target]=target;
  r[m.unclamped]=r[m.selfSpeed]=r[m.skillSpeed]=r[m.speed]=laneSpeed;
});
laneReport.simulation.modeled.frames.forEach((f:any,i:number)=>f.horses[0].lane=laneTrace.motion[Math.min(i,39)][m.lane]);
const laneValue=projectSimulation(laneRace,laneReport,laneReference)!;
const laneStatuses=laneValue.analysis.runners.r0.intervals.filter(i=>i.kind==='lane-bonus');
assert.deepEqual(laneStatuses.map(i=>[i.start,i.end]),[[.6,1.6]],'Status follows the previous movement tick, not the whole skill timer');
assert.ok(Math.abs(laneStatuses[0].model!.speedDelta!-.4)<1e-6);
const laneReason=(time:number)=>laneValue.runners.r0.speedChanges.find(c=>c.start===time)!.reasons.map(r=>r.label).join(' ');
assert.match(laneReason(.6),/Synthetic direct speed lane bonus \+0\.400 m\/s/);
assert.match(laneReason(1.6),/lane bonus ends.*−0\.400 m\/s target/);
assert.match(laneReason(1.6),/Settling to lower target/);
assert.doesNotMatch(laneReason(1.6),/acceleration|Accelerating/,'Positive acceleration capacity does not mean the runner is accelerating');
assert.match(laneReason(1),/lane bonus/,'Steady speed still identifies the active bonus');
const laneActivation=laneValue.analysis.runners.r0.skillActivations[0],laneKey=activationMotionKey('r0',laneActivation);
const laneEngine=createTraceMotionEngine(laneValue.race,reference,laneValue.analysis,laneTrace);
const laneWithout=laneEngine.build({excludeActivationKey:laneKey}).runners.r0;
assert.ok(laneWithout.samples.every(s=>Math.abs(s.constrained!.mid-20)<1e-6),'Remove the forward target bonus, including its deceleration tail');
// Every consumer of a compact comparison must see the same samples as
// an independent full path, including the shortened finish and recovery.
function compareSamples(provider:typeof engine,options:Parameters<typeof engine.build>[0]){
  const query={runnerId:'r0',...options},path=provider.compare(query);
  const expected=provider.build(query).runners.r0;
  assert.equal(path.timeline.length,expected.samples.length);
  for(const [index,sample] of expected.samples.entries()){
    const pair=path.at(index);
    for(const k of Object.keys(pair) as (keyof typeof pair)[])assert.deepEqual(pair[k],sample[k],k+' at '+index);
    assert.equal(path.speedAt(index),sample.constrained!.mid);
    if(path.known){
      assert.equal(path.known.freeAt(index),sample.free!.mid);
      assert.equal(path.known.currentAt(index),sample.currentSpeedDelta);
      assert.equal(path.known.targetAt(index),sample.targetActive!.mid);
    }
  }
  const primary=provider.build({runnerId:'r0'}).runners.r0;
  for(const windows of [[],[{start:.5,end:3}],[{start:1,end:1}],
    [{start:2.71,end:4.3},{start:.31,end:1.015},{start:.55,end:2},{start:.31,end:.55}],
    [{start:.999999999,end:1.21},{start:1.800000001,end:2.1},{start:3.57,end:3.82}]]){
    assert.deepEqual(measureMotionBenefit(primary,path,windows),measureMotionBenefit(primary,expected,windows));
    assert.deepEqual(measureMotionBenefit(primary,path,windows,null),measureMotionBenefit(primary,expected,windows,null));
  }
}
for(const provider of [engine,blocked,mixed])compareSamples(provider,{excludeActivationKey:key});
compareSamples(engine,{excludePowerRelease:true});
compareSamples(engine,{excludePowerRelease:true,excludeActivationKey:key});
compareSamples(engine,{excludeStatusKey:'kind:rushed'});
compareSamples(laneEngine,{excludeActivationKey:laneKey});
// A type-22 impulse can span multiple ticks if the engine step changes.
// Its expiry uses the original dt even on a clipped final interval.
const variable=structuredClone(trace),impulse=structuredClone(analysis);
variable.motion[31][m.dt]=.05;
variable.motion[32][m.dt]=.35;
variable.motion[0][m.phase]=0;variable.motion[0][m.acceleration]=28;
variable.motion[37][m.hp]=0;
impulse.runners.r0.skillActivations[0].effects[0].type=22;
impulse.runners.r0.skillActivations[0].effects.push({type:27,rawValue:1200,evaluatedValue:.12,
  valueUsage:1,levelUsage:0,targetType:1,appliedStart:1.051,appliedEnd:2.385});
compareSamples(createTraceMotionEngine(value.race,reference,impulse,variable),{excludeActivationKey:key});
const workspace=new MotionWorkspace();
for(const [stop,model,ticks] of [[3.974,impulse,variable],[.72,analysis,blockedTrace],[4,analysis,trace],[3.974,impulse,variable]] as const){
  const clip={...value.race,runners:[{...value.race.runners[0],finishTimeRaw:stop}]};
  const pooled=createTraceMotionEngine(clip,reference,model,ticks,workspace);
  compareSamples(pooled,{excludeActivationKey:key});
  const owned=createTraceMotionEngine(clip,reference,model,ticks).build().runners.r0;
  const actual=pooled.build().runners.r0;
  for(const field of ['free','constrained','targetActive','healthyTargetActive','healthyAccelerationRange'] as const){
    assert.deepEqual(actual.samples.map(s=>s[field]?.mid),owned.samples.map(s=>s[field]?.mid),field+' after resize');
  }
}
const checks=[event('skill-definition',0,{condition:'phase>=1'})];
for(const more of [[],[event('condition',1,{passed:false})],[event('condition',1,{passed:true}),event('target-available',1,{passed:false})],
  [{...event('static-condition',0,{predicate:'phase',operator:'>=',argument:1,dynamic:false,windows:[]}),stage:'build-condition'}],
  [event('condition',1,{passed:false}),{...event('skill-definition',0,{condition:'always==1'}),detail:1}]]){
  const all=[...checks,...more];
  assert.equal(summaryRestriction(all,motion,1).failed,simulationRestriction(all,simulationConditions(all,motion,1)).failed);
}
// Compare cached trace midpoints to the complete formula, including
// changes in the neighbor geometry, phase, HP, skill and spurt.
const physicsRace=structuredClone(value.race),physicsAnalysis=structuredClone(analysis);
const subject=physicsRace.runners[0];
subject.aptitudes={turf:'A',dirt:'A',long:'A',middle:'A',short:'A',mile:'A'};
subject.lastSpurtDistance=1800;
physicsRace.runners.push({...subject,id:'other',index:1});
physicsAnalysis.runners.other={...physicsAnalysis.runners.r0,skillActivations:[],skillRows:[]};
for(const [i,frame] of physicsRace.frames.entries()){
  const row=frame.runners[0];
  row.distance=i*60;row.lane=.2;row.hp=i<36?400:0;
  row.temptationMode=i===15?4:0;
  frame.runners.push({...row,runnerId:'other',lane:i%3===1?.19:0});
}
indexSimulationFrames(physicsRace);
assert.equal(simulationLandmarks(physicsRace,'r0')!.late,28);
assert.equal(simulationLandmarks(physicsRace,'r0')!.firstZero,36);
// Binary crossing lookup preserves the first rising bracket on a
// plateau. Missing or decreasing progress must fall back to a scan.
for(const distances of [[0,0,20,20,30],[0,10,null,30,40],[0,50,20,15,60]]){
  const input=structuredClone(physicsRace);
  input.frames.length=distances.length;
  input.frames.forEach((f,i)=>f.runners[0].distance=distances[i]);
  const unindexed=structuredClone(input);
  indexSimulationFrames(input);
  for(const d of [0,1,10,15,20,21,30,39,41,55,65]){
    assert.equal(crossing(input,'r0',d),crossing(unindexed,'r0',d));
  }
}
const sparse=structuredClone(physicsRace);
sparse.frames[2].runners.reverse();
sparse.frames[3].runners.shift();
indexSimulationFrames(sparse);
assert.equal(simulationLandmarks(sparse,'r0'),undefined);
assert.equal(runnerTrace(sparse,'r0').length,sparse.frames.length-1);
assert.equal(atTime(sparse,'r0',.2)?.lane,.2);
// Exact lookups, interpolation, missing runners, repeated frames, jumps and
// reverse seeks must follow the same rules as a retained random-access read.
const repeated=structuredClone(physicsRace);
repeated.frames[3].time=repeated.frames[2].time;
repeated.frames[4].runners[0].hp=null;
repeated.frames[4].runners[0].blockFrontRunnerIndex=1;
indexSimulationFrames(repeated);
for(const source of [physicsRace,sparse,repeated]){
  const read=sampleCursor(source,'r0'),rows=runnerTrace(source,'r0');
  let prior=null,priorTime=-1;
  for(const time of [-1,0,.04,.06,.11,.18,.2,.24,.3,.4,.43,2.5,3.9999,4,4.5,.15,2.66,.17,0]){
    const sample=read.at(time);
    assert.deepEqual(sample,atTime(source,'r0',time));
    assert.deepEqual(prior,atTime(source,'r0',priorTime),'The preceding interval endpoint must stay live.');
    assert.equal(read.after(time),rows.filter(row=>row.time<=time).length);
    prior=sample;priorTime=time;
  }
}
const formulas=createRaceMotionEngine(physicsRace,reference,physicsRace.courseId,physicsAnalysis);
for(const options of [{},{excludeActivationKey:key}]){
  const evaluate=formulas.comparisonPhysics!('r0',options);
  for(const time of [...physicsRace.frames.map(f=>f.time),.5,1,3.2,3.9]){
    const direct=formulas.physics('r0',time,options);
    assert.deepEqual(evaluate(time),{target:direct.target?.mid??null,acceleration:direct.accel?.mid??null,current:direct.current});
  }
}
const mechanicsCourse=reference.courses[physicsRace.courseId!];
const context=mechanicsContext({...physicsRace,distance:mechanicsCourse.distance},subject,mechanicsCourse,physicsAnalysis.runners.r0.statBreakdown,2)!;
const limits=movementLimits(context);
const edges=[0,mechanicsCourse.distance/6,mechanicsCourse.distance*2/3,subject.lastSpurtDistance!,...mechanicsCourse.slopes.flatMap(s=>[s.start,s.start+s.length])];
for(const d of [...edges,...edges.slice().reverse()]){
  for(const distance of [d-1e-7,d,d+1e-7])for(const dash of [true,false]){
    assert.deepEqual(limits(distance,dash),{
      range:baselineTarget(context,distance),baseAccel:baseAcceleration(context,distance,19,dash),
    });
  }
}
const modeAnalysis=structuredClone(physicsAnalysis);
modeAnalysis.runners.r0.intervals.push(...[.51,1.01,2.31].map(start=>({kind:'pace-up-model',label:'Pace',
  start,end:start+.62,evidence:'simulated' as const,detail:'',model:{speedMultiplier:1.04,speedDelta:.8}})));
modeAnalysis.runners.r0.intervals.reverse(); // Input order must not affect the window cursor.
const modeEngine=createTraceMotionEngine(physicsRace,reference,modeAnalysis,trace,workspace);
const modeFull=modeEngine.build({runnerId:'r0'}).runners.r0;
for(const kind of ['pace-up','rushed','pace-up']){
  const alternative=modeEngine.build({runnerId:'r0',excludeStatusKey:'kind:'+kind}).runners.r0;
  const columns=modeEngine.modeSpeeds('r0',kind,modeFull.samples);
  for(const [i,s] of alternative.samples.entries()){
    assert.equal(columns.speeds[i],s.constrained!.mid);
    assert.equal(columns.current[i],s.currentSpeedDelta);
  }
}
const laneGain=measureMotionBenefit(laneEngine.build().runners.r0,laneWithout,[{start:.5,end:2}]);
assert.ok(Math.abs(laneGain.distance!.mid-.46)<1e-6,'Lane movement gains 0.46m in the fixed trajectory');
assert.ok(laneGain.time!.mid<0);
await enrichSimulation(laneValue,laneTrace,laneReference);
assert.equal(laneValue.runners.r0.motion.samples.find(s=>s.time===.6)!.targetActive!.mid,20.4);
assert.notEqual(laneValue.runners.r0.motion.samples.find(s=>s.time===.6)!.free!.mid,20.4,
  'The unblocked trajectory is not the target speed while still accelerating');
assert.ok(Math.abs(laneValue.runners.r0.impacts[id]!.distance!.mid-.46)<1e-6,'Lane-only skill gains reach the dashboard');
assert.deepEqual(laneValue.runners.r0.impacts[id]!.effects,[],'No effectiveness percentage for lane movement');
assert.ok(Math.abs(laneValue.runners.r0.totals.benefit!.distance!.mid-.46)<1e-6,'Combined movement includes lane skills');
assert.equal(laneValue.runners.r0.impacts[id]!.carryoverEfficiency,null,'No invented lane carryover efficiency');
const laneSplit=laneValue.runners.r0.impacts[id]!.laneMovement!;
assert.ok(Math.abs(laneSplit.distance!.mid-.46)<1e-6);
assert.equal(laneSplit.otherDistance!.mid,0);assert.equal(laneSplit.otherLabel,null);
assert.deepEqual(laneValue.runners.r0.totals.benefit!.laneMovement,laneSplit,'Joint totals retain the lane breakdown');
const mixedLaneReport=structuredClone(laneReport),mixedLaneReference=structuredClone(laneReference),mixedLaneTrace=mixedLaneReport.simulation.modeled.decisionTrace;
mixedLaneReference.metadata.skills[id].branches[0].effects.push({type:31,rawValue:10000,valueUsage:1,levelUsage:0,targetType:1});
mixedLaneTrace.events=[event('initial-stats',0,{speed:800,stamina:800,power:800,guts:800,wisdom:800},''),event('skill-activated',.5,{}),
  event('effect-evaluated',.5,{type:28,ability:0,modifier:.1,duration:1.5}),event('effect-applied',.5,{type:28,ability:0,modifier:.1,duration:1.5}),
  event('effect-evaluated',.5,{type:31,ability:1,modifier:1,duration:1.5}),event('effect-applied',.5,{type:31,ability:1,modifier:1,duration:1.5}),event('effect-ended',2,{})];
let mixedLaneSpeed=21;
mixedLaneTrace.motion.forEach((r:number[],i:number)=>{
  const target=22+(i>=6&&i<=15?.4:0),accel=.5+(i>=5&&i<20?1:0);
  mixedLaneSpeed=mixedLaneSpeed<target?Math.min(target,mixedLaneSpeed+accel*.1):Math.max(target,mixedLaneSpeed-.08);
  r[m.target]=target;r[m.acceleration]=accel;r[m.unclamped]=r[m.selfSpeed]=r[m.skillSpeed]=r[m.speed]=mixedLaneSpeed;
});
mixedLaneReport.simulation.modeled.frames.forEach((f:any,i:number)=>f.horses[0].speed=mixedLaneTrace.motion[Math.min(i,39)][m.speed]);
const mixedLaneValue=projectSimulation(laneRace,mixedLaneReport,mixedLaneReference)!;
await enrichSimulation(mixedLaneValue,mixedLaneTrace,mixedLaneReference);
const mixedLaneImpact=mixedLaneValue.runners.r0.impacts[id]!,split=mixedLaneImpact.laneMovement!;
assert.equal(split.otherLabel,'Acceleration');
assert.ok(split.distance!.mid>0&&split.otherDistance!.mid>0,'Mixed skills have distinct lane and acceleration gains');
for(const c of ['min','mid','max'] as const){
  assert.ok(Math.abs(split.distance![c]+split.otherDistance![c]-mixedLaneImpact.distance![c])<1e-10,'Components add to total distance without counting interactions twice');
  assert.ok(Math.abs(split.time![c]+split.otherTime![c]-mixedLaneImpact.time![c])<1e-10,'Time components use the same reference speed and add to total time');
}
const restoredLane=projectSimulation(laneRace,mixedLaneReport,mixedLaneReference)!;
assert.equal(restoreDerived(restoredLane,'lane-split',packDerived(mixedLaneValue,'lane-split')),true);
assert.deepEqual(restoredLane.runners.r0.impacts[id]!.laneMovement,split,'Saved analysis retains the gain breakdown');
assert.deepEqual(restoredLane.runners.r0.motion.samples.map(s=>s.targetActive),mixedLaneValue.runners.r0.motion.samples.filter(s=>s.time<4).map(s=>s.targetActive),
  'Target-speed samples remain identical for freshly calculated and restored analysis');
const twoLaneAnalysis=structuredClone(laneValue.analysis);
twoLaneAnalysis.runners.r0.skillActivations.push({...laneActivation,skillId:id+1});
const twoLane=createTraceMotionEngine(laneValue.race,reference,twoLaneAnalysis,laneTrace);
assert.deepEqual(twoLane.build({excludeActivationKey:laneKey}).runners.r0.samples.map(s=>s.constrained),twoLane.build().runners.r0.samples.map(s=>s.constrained),'Another lane skill preserves the single shared bonus');
assert.ok(Math.abs(measureMotionBenefit(twoLane.build().runners.r0,twoLane.build({excludeActivationKeys:[laneKey,activationMotionKey('r0',{...laneActivation,skillId:id+1})]}).runners.r0,[{start:.5,end:2}]).distance!.mid-.46)<1e-6,'Removing both lane skills removes the bonus once');
compareSamples(twoLane,{excludeActivationKey:laneKey});
compareSamples(twoLane,{excludeActivationKeys:[laneKey,activationMotionKey('r0',{...laneActivation,skillId:id+1})]});
const stationaryLane=structuredClone(laneTrace);
stationaryLane.motion.forEach((r:number[])=>{r[m.lane]=0;r[m.target]=r[m.unclamped]=r[m.selfSpeed]=r[m.skillSpeed]=r[m.speed]=20;});
const stationaryRace=structuredClone(laneValue.race);stationaryRace.frames.forEach(f=>f.runners[0].lane=0);
const stationaryEngine=createTraceMotionEngine(stationaryRace,reference,laneValue.analysis,stationaryLane);
assert.deepEqual(laneBonusStatuses(traceLaneBonus(stationaryRace,stationaryRace.runners[0],stationaryLane.motion,[laneActivation],800),reference),[]);
assert.equal(measureMotionBenefit(stationaryEngine.build().runners.r0,stationaryEngine.build({excludeActivationKey:laneKey}).runners.r0,[{start:.5,end:2}]).distance!.mid,0,'Stationary lane skills do not gain forward speed');
const overlapTrace=structuredClone(stationaryLane),overlapRace=structuredClone(stationaryRace);
overlapTrace.motion.forEach((r:number[],i:number)=>r[m.lane]=i*.01);
overlapRace.frames.forEach((f,i)=>f.runners[0].lane=(i+1)*.01);
const overlapEngine=createTraceMotionEngine(overlapRace,reference,laneValue.analysis,overlapTrace);
assert.deepEqual(laneBonusStatuses(traceLaneBonus(overlapRace,overlapRace.runners[0],overlapTrace.motion,[laneActivation],800),reference),[],'Overlap corrections never produce a lane-bonus status');
assert.equal(measureMotionBenefit(overlapEngine.build().runners.r0,overlapEngine.build({excludeActivationKey:laneKey}).runners.r0,[{start:.5,end:2}]).distance!.mid,0,'Post-motion collision separation is not a lane skill move');
const incompleteLane=createTraceMotionEngine({...laneValue.race,frames:[]},reference,laneValue.analysis,laneTrace);
assert.deepEqual(laneBonusStatuses(traceLaneBonus({...laneValue.race,frames:[]},laneValue.race.runners[0],laneTrace.motion,[laneActivation],800),reference),[],'Missing lane starts cannot invent a status');
assert.equal(measureMotionBenefit(incompleteLane.build().runners.r0,incompleteLane.build({excludeActivationKey:laneKey}).runners.r0,[{start:.5,end:2}]).distance,null,'Missing starting lanes cannot be silently treated as a measured zero');

// Both skills alone fill the cap. Individual marginal removals are zero, but
// jointly removing them loses 2 m: the total must be its own comparison.
const pairedAnalysis=structuredClone(analysis),pairedTrace=structuredClone(trace);
pairedAnalysis.runners.r0.skillActivations.push({...activation,skillId:id+1});
pairedTrace.motion.forEach((r:number[])=>{if(r[m.time]>=1&&r[m.time]<3){r[m.skillSpeed]=22;r[m.speed]=21;r[m.cap]=21;r[m.blocker]=1;r[m.finalLoss]=1;}});
const paired=createTraceMotionEngine(value.race,reference,pairedAnalysis,pairedTrace);
const pairedFull=paired.build().runners.r0;
assert.equal(measureMotionBenefit(pairedFull,paired.build({excludeActivationKey:key}).runners.r0,[{start:1,end:3}]).distance!.mid,0);
assert.ok(Math.abs(measureMotionBenefit(pairedFull,paired.build({excludeActivationKeys:[key,activationMotionKey('r0',{...activation,skillId:id+1})]}).runners.r0,[{start:1,end:3}]).distance!.mid-2)<1e-8);

// Natural-deceleration current speed transfers into self speed at expiry.
const naturalAnalysis=structuredClone(analysis),naturalTrace=structuredClone(trace);
naturalAnalysis.runners.r0.skillActivations[0].effects[0].type=22;
naturalTrace.motion.forEach((r:number[])=>{if(r[m.time]>=3){r[m.unclamped]=r[m.selfSpeed]=r[m.skillSpeed]=r[m.speed]=21-(r[m.time]-3)*.8;}});
const natural=createTraceMotionEngine(value.race,reference,naturalAnalysis,naturalTrace);
assert.ok(natural.build({excludeActivationKey:key}).runners.r0.samples.every(s=>Math.abs(s.constrained!.mid-20)<1e-8),'Removed type-22 cannot retain its expiry impulse');
assert.ok(measureMotionBenefit(natural.build().runners.r0,natural.build({excludeActivationKey:key}).runners.r0,[{start:1,end:3}]).distance!.mid>2,'Natural-deceleration carryover survives its timer');
const choice=value.runners.r0.spurt.decisions[0];
assert.deepEqual(choice.candidates.map(c=>Number(c.probability.toFixed(4))),[.4,.24,.36]);
assert.equal(choice.matched,1);assert.equal(choice.betterChance,.4);assert.equal(choice.rolls!.length,2);

await enrichSimulation(value,trace,reference);
assert.ok(Math.abs(value.runners.r0.impacts[id]!.distance!.mid-2)<1e-8);
assert.ok(Math.abs(value.analysis.runners.r0.skillImpacts[0].modeledDistanceDelta!-2)<1e-8);
assert.equal(value.runners.r0.totals.score,1);
// The serial worker lends one set of dashboard buffers to different races.
// Snapshot each response just as the worker does before opening the next one.
const dashboardBuffers=new MotionWorkspace('dashboard'),projection=new ProjectionWorkspace();
for(const [source,input,data,expected] of [
  [race,report,reference,value],
  [laneRace,laneReport,laneReference,laneValue],
  [race,report,reference,value],
] as const){
  const projected=projectSimulation(source,input,data,projection)!;
  await enrichSimulation(projected,input.simulation.modeled.decisionTrace,data,undefined,false,dashboardBuffers);
  assert.deepEqual(JSON.parse(JSON.stringify(projected)),JSON.parse(JSON.stringify(expected)),'Reused motion buffers must not leak samples across races.');
  const packedExpected=JSON.stringify(packDashboard(structuredClone(projected)));
  assert.equal(JSON.stringify(packDashboard(projected,true)),packedExpected,'Matched tables must retain the complete chart representation.');
}
await assert.rejects(enrichSimulation(value,trace,reference,undefined,true,dashboardBuffers),/buffer layout/);
await assert.rejects(enrichSimulation(value,trace,reference,undefined,false,workspace),/buffer layout/);
const packed=packDerived(value,'authorized-synthetic-key'),restored=projectSimulation(race,report,reference)!;
assert.equal(restoreDerived(restored,'wrong-key',packed),false);
assert.equal(restoreDerived(restored,'authorized-synthetic-key',new Uint8Array([1,2])),false);
assert.equal(restoreDerived(restored,'authorized-synthetic-key',packed),true);
assert.deepEqual(restored.runners.r0.totals,value.runners.r0.totals);
// A missing optional field and an undefined one both mean no cost. Keep
// comparing every persisted value, including null (unknown) and zero.
const expectedImpacts=value.analysis.runners.r0.skillImpacts.map(row=>
  Object.fromEntries(Object.entries(row).filter(([,v])=>v!==undefined)));
assert.deepEqual(restored.analysis.runners.r0.skillImpacts,expectedImpacts);
const originals=value.analysis.runners.r0.skillImpacts;
try{
  const [impact]=originals;
  assert.equal(impact.selfHpCost,undefined);
  value.analysis.runners.r0.skillImpacts=[impact,...[null,0,12.5].map(selfHpCost=>({...impact,selfHpCost}))];
  const savedCosts=projectSimulation(race,report,reference)!;
  assert.ok(restoreDerived(savedCosts,'costs',packDerived(value,'costs')));
  const costs=savedCosts.analysis.runners.r0.skillImpacts;
  assert.equal(Object.hasOwn(costs[0],'selfHpCost'),false);
  assert.deepEqual(costs.map(row=>row.selfHpCost),[undefined,null,0,12.5]);
}finally{
  value.analysis.runners.r0.skillImpacts=originals;
}
assert.deepEqual(restored.runners.r0.metrics,value.runners.r0.metrics);
const malicious=JSON.parse(ungzip(packed,{to:'string'}));
malicious.runners.r0.analysis.skillActivations=[];malicious.runners.r0.prepared.spurt={rolls:[]};malicious.runners.r0.motion.samples=[];malicious.runners.r0.breakdown.stats.speed.final=99999;
const safe=projectSimulation(race,report,reference)!;
assert.equal(restoreDerived(safe,'authorized-synthetic-key',gzip(JSON.stringify(malicious))),true);
assert.equal(safe.analysis.runners.r0.skillActivations.length,1);assert.equal(safe.analysis.runners.r0.statBreakdown.stats.speed.final,800);
assert.equal(safe.runners.r0.spurt.decisions[0].rolls!.length,2);assert.ok(safe.runners.r0.motion.samples.length>0);

// Removing the traced power-release acceleration retains its speed carryover.
// The field, RNG and activation schedule stay fixed; no simulator call is made.
const powerReport=structuredClone(report),powerRace=structuredClone(race);
powerRace.runners[0].skills=[];
const powerTrace=powerReport.simulation.modeled.decisionTrace;
powerTrace.events=[event('skill-activated',1,{},'asitame'),event('effect-applied',1,{type:31,modifier:1,duration:1},'asitame'),event('effect-ended',2,{},'asitame')];
let powerSpeed=20;
powerTrace.motion.forEach((r:number[])=>{const active=r[m.time]>=1&&r[m.time]<2;powerSpeed+=.1*(.5+Number(active));
  r[m.acceleration]=.5+Number(active);r[m.target]=24;r[m.unclamped]=r[m.selfSpeed]=r[m.skillSpeed]=r[m.speed]=powerSpeed;});
const powerValue=projectSimulation(powerRace,powerReport,reference)!;
const powerEngine=createTraceMotionEngine(powerValue.race,reference,powerValue.analysis,powerTrace);
const powerWithout=powerEngine.build({runnerId:'r0',excludePowerRelease:true}).runners.r0;
const powerGain=measureMotionBenefit(powerEngine.build().runners.r0,powerWithout,[{start:1,end:2}],null);
assert.ok(Math.abs(powerGain.distance!.mid-2.55)<1e-8,'One-second release saves 0.55m during release plus 2m of carryover before finish');
assert.ok(powerGain.time!.mid<0);assert.ok(powerWithout.samples.every(s=>Math.abs(s.constrained!.mid-(20+Math.min(4,s.time+.1)*.5))<1e-8));
await enrichSimulation(powerValue,powerTrace,reference);
assert.ok(Math.abs(powerValue.runners.r0.powerBenefit!.distance!.mid-2.55)<1e-8,'Dashboard uses the same fixed-velocity comparison');
const restoredPower=projectSimulation(powerRace,powerReport,reference)!;
assert.equal(restoreDerived(restoredPower,'power-key',packDerived(powerValue,'power-key')),true);
assert.deepEqual(restoredPower.runners.r0.powerBenefit,powerValue.runners.r0.powerBenefit,'Saved analysis retains power gain');
const cappedPower=structuredClone(powerTrace);
cappedPower.motion.forEach((r:number[])=>{r[m.unclamped]=20.1;r[m.selfSpeed]=r[m.skillSpeed]=r[m.speed]=20;r[m.cap]=20;r[m.blocker]=1;});
const powerBlocked=createTraceMotionEngine(powerValue.race,reference,powerValue.analysis,cappedPower);
assert.equal(measureMotionBenefit(powerBlocked.build().runners.r0,powerBlocked.build({excludePowerRelease:true}).runners.r0,[{start:1,end:2}],null).distance!.mid,0,'Traffic cap can consume the release acceleration entirely');

// A selected target is not a delivered effect. Only a recipient effect-applied
// event inside the native immediate-delivery sequence qualifies.
const foreign=structuredClone(report),foreignRace=structuredClone(race);
foreignRace.runners.push({...runner,id:'r1',index:1,gate:2});
foreign.simulation.modeled.results.push({...foreign.simulation.modeled.results[0],finishOrder:1});
foreign.simulation.modeled.frames.forEach((f:any)=>f.horses.push({...f.horses[0]}));
foreign.simulation.modeled.decisionTrace.motion.push(...motion.map(r=>{const copy=[...r];copy[m.horse]=1;return copy;}));
sequence=0;
foreign.simulation.modeled.decisionTrace.events=[event('skill-activated',1,{}),event('effect-evaluated',1,{type:21,ability:0,modifier:-1,duration:2}),event('effect-applied',1,{type:21,ability:0,modifier:-1,duration:2},String(id),1),event('effect-queued',1,{ability:0,targets:[1]})];
reference.metadata.skills[id].branches[0].effects[0].targetType=2;
let recipient=projectSimulation(foreignRace,foreign,reference)!.analysis.runners.r0.skillActivations[0];
assert.deepEqual(recipient.targetRunnerIds,['r1']);assert.equal(recipient.simulatedRecipients!.r1[0].evaluatedValue,-1);
foreign.simulation.modeled.decisionTrace.events=foreign.simulation.modeled.decisionTrace.events.filter((e:DecisionEvent)=>e.kind!=='effect-applied');
recipient=projectSimulation(foreignRace,foreign,reference)!.analysis.runners.r0.skillActivations[0];
assert.deepEqual(recipient.targetRunnerIds,[],'An immune/unapplied selection earns no incoming hit');
console.log('Fixed replay math, blocked gain, spurt odds, dashboard wiring and derived cache passed');
