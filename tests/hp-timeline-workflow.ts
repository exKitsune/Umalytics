/** Whole-file offline import → playback/readout → exported telemetry workflow. */
import assert from 'node:assert/strict';
import { readFile, writeFile, mkdir, readdir } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { importRace } from '../src/data/index';
import { assembleReferenceData } from '../src/data/reference';
import { hpTimeline, hpAt, hpSampledBridges, hpHitEvidence } from '../src/data/hp-timeline';
import { sampleAt } from '../src/data/sample';
import { metricPaths, timedPlotPath } from '../src/telemetry';
import { analyzeRace } from '../src/data/analytics';
import type {StatusInterval} from '../src/data/analytics';
import {statusHpFactor} from '../src/data/mechanics-effects';
const combinedModes=['spot-struggle-model','rushed','pace-down-model','downhill-mode-model'].map(kind=>({kind,start:1,end:3})) as StatusInterval[];
assert.equal(statusHpFactor(combinedModes,2,5),7.7*.6*.4);
assert.equal(statusHpFactor(combinedModes,2,2),3.6*.6*.4);
assert.equal(statusHpFactor(combinedModes,2,5,'rushed'),3.5*.6*.4);
assert.equal(statusHpFactor(combinedModes,2,5,'downhill-mode'),7.7*.6);
assert.equal(statusHpFactor(combinedModes,3,5),1,'Status end boundaries are exclusive.');
assert.equal(statusHpFactor(combinedModes,NaN,5),1);
const run=promisify(execFile),root=resolve(import.meta.dirname,'..'),folder=resolve(process.argv[2]);
await mkdir(folder,{recursive:true});
const metadata=JSON.parse(await readFile(join(root,'public/data/metadata.json'),'utf8'));
const source=JSON.parse(await readFile(join(root,'public/data/reference-source.json'),'utf8'));
for(const [id,value,target,usage] of [[820101,550,1,1],[820102,1000,1,1],[820103,550,1,2],[820104,550,2,1]])metadata.skills[id]={name:'Synthetic instantaneous HP',rarity:1,groupId:id,branches:[{branchIndex:0,condition:'always==1',rawDuration:0,durationUsage:1,effects:[{type:9,rawValue:value,targetType:target,valueUsage:usage,levelUsage:1,additionalActivateType:0}]}]};
metadata.skills[820105]=structuredClone(metadata.skills[820101]);delete metadata.skills[820105].branches[0].effects[0].targetType;
metadata.skills[820106]=structuredClone(metadata.skills[820101]);metadata.skills[820106].branches[0].effects.push({...metadata.skills[820101].branches[0].effects[0],rawValue:-300});
metadata.skills[820107]=structuredClone(metadata.skills[820104]);metadata.skills[820107].branches[0].effects[0].rawValue=-50;
metadata.skills[820108]=structuredClone(metadata.skills[820107]);metadata.skills[820108].branches[0].effects[0].rawValue=-10;
metadata.skills[820109]=structuredClone(metadata.skills[820101]);Object.assign(metadata.skills[820109].branches[0],{rawDuration:40000});Object.assign(metadata.skills[820109].branches[0].effects[0],{type:21,rawValue:10000});
metadata.skills[820110]=structuredClone(metadata.skills[820109]);Object.assign(metadata.skills[820110].branches[0].effects[0],{targetType:2,rawValue:-10000});
// Build the immutable reference snapshot after all fixture definitions exist.
const reference=assembleReferenceData(metadata,{99991:{distance:2000,raceTrackId:10006,surface:1,turn:1,course:1,laneMax:10000,courseSetStatus:[],corners:[],straights:[{start:0,end:2000}],slopes:[]}},source,[]);
const event=(id=820101,time=15,branch=0,sourceIndex=0,mask?:number)=>({time,type:3,runnerId:`fixture-${sourceIndex}`,skillId:id,label:'Synthetic instantaneous recovery',params:[sourceIndex,id,0,branch,...(mask==null?[]:[mask])]});
const base=()=>({schemaVersion:1,synthetic:true,title:'Synthetic HP playback',distance:1600,courseId:null,
  runners:[0,1].map(i=>({id:`fixture-${i}`,name:'Synthetic runner',gate:i+1,cardId:100101+i*100,teamGroup:i+1,finishTimeRaw:80,finishOrder:i+1,skills:[820101,820102,820103,820104].map(id=>({id,level:1}))})),
  frames:[0,10,20].map((time,n)=>({time,runners:[0,1].map(i=>({runnerId:`fixture-${i}`,distance:time*20,speed:20,hp:[1000,800,830][n],lane:.1+i*.1}))})),events:[event()],warnings:[]});
let cases=0;
async function imported(name:string,input:any){
  const path=join(folder,`${name}.json`),output=join(folder,`${name}-portable`);await writeFile(path,JSON.stringify(input));
  await run(process.execPath,['--import','tsx',join(root,'scripts/import-race.ts'),path,output],{cwd:root,windowsHide:true,timeout:15000});
  const bytes=await readFile(join(output,(await readdir(output))[0]));const races=await importRace(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength) as ArrayBuffer,'portable.json');cases++;return races[0];
}
// Read the plotted move/line commands as numbers, independent of decimal padding.
function verticesOf(path:string){
  return [...path.matchAll(/([ML])\s*([-+\d.eE]+)[,\s]+([-+\d.eE]+)/g)]
    .map(([,command,x,y])=>({command,x:Number(x),y:Number(y)}));
}
function checkFinish(path:string){
  const end=verticesOf(path).at(-1);
  assert.equal(end?.command,'L');
  near(end!.x,80);near(end!.y,600);
}
const near=(a:number|null,b:number)=>{assert.ok(a!=null&&Math.abs(a-b)<1e-5,`${a} != ${b}`);};
let race=await imported('instant',base()),id=race.runners[0].id,before=JSON.stringify(race);
let points=hpTimeline(race,id,reference),jump=points.filter(p=>p.time===15);assert.deepEqual(jump.map(p=>p.kind),['jump-before','jump-after']);near(jump[0].hp,787.5);near(jump[1].hp,842.5);
near(hpAt(race,id,15,reference),842.5);near(sampleAt(race,15,reference)[0].hp,842.5);near(hpAt(race,id,10,reference),800);near(hpAt(race,id,20,reference),830);assert.ok(hpAt(race,id,15-1e-5,reference)!<788);
const path=metricPaths(race,'hp','time',v=>v,v=>v,reference)[0].path;const jumpLine=verticesOf(path);
assert.ok(jumpLine.some((v,i)=>v.command==='L'&&v.x===15&&v.y===787.5&&jumpLine[i+1]?.command==='L'&&jumpLine[i+1].x===15&&jumpLine[i+1].y===842.5));assert.equal(JSON.stringify(race),before);assert.equal(hpTimeline(race,id,reference),points);
// Imported runout must not extend either the main metric or secondary overlay.
const runout:any=base();runout.events=[];runout.runners[1].finishTimeRaw=82;
runout.frames=[0,70,79,81,85].map(time=>({time,runners:[0,1].map(i=>({runnerId:`fixture-${i}`,distance:1600*time/(i?82:80),speed:20+time*.01,hp:1000-5*time,lane:.1+i*.1}))}));
const ended=await imported('finish-cutoff-with-runout',runout);
for(const axis of ['time','distance'] as const)for(const metric of ['speed','hp','lane','position'] as const){
  const plotted=metricPaths(ended,metric,axis,v=>v,v=>v,reference);
  plotted.forEach((p,i)=>{const vertices=verticesOf(p.path),end=axis==='time'?(i?82:80):1600;assert.ok(vertices.length);near(vertices.at(-1)!.x,end);assert.ok(vertices.every(v=>v.x<=end));});
}
const endedId=ended.runners[0].id,overlay=timedPlotPath(ended,endedId,'time',hpTimeline(ended,endedId,reference).map(p=>({time:p.time,value:p.hp})),v=>v,v=>v);
checkFinish(overlay);
checkFinish(timedPlotPath(ended,endedId,'time',[{time:79,value:605},{time:81,value:595}],v=>v,v=>v));
const afterFinish=structuredClone(runout);afterFinish.events=[event(820101,81)];afterFinish.frames[3].runners[0].hp+=55;afterFinish.frames[4].runners[0].hp+=55;
const healedAfter=await imported('post-finish-heal-excluded',afterFinish);
checkFinish(metricPaths(healedAfter,'hp','time',v=>v,v=>v,reference)[0].path);
let input:any=base();input.events=[event(820102)];input.frames[1].runners[0].hp=990;input.frames[2].runners[0].hp=950;
race=await imported('partial-cap',input);id=race.runners[0].id;jump=hpTimeline(race,id,reference).filter(p=>p.time===15);near(jump[0].hp,940);near(jump[1].hp,1000);
const unresolved=[['unknown-branch',()=>{const r=base();r.events=[event(820101,15,99)];return r;}],['unknown-scaling',()=>{const r=base();r.events=[event(820103)];return r;}],['unknown-mask',()=>{const r=base();r.events=[event(820104,15,0,1)];return r;}],['same-tick',()=>{const r=base();r.events.push(event(820102));return r;}],['missing-max',()=>{const r=base();r.frames.shift();return r;}],['unexplained-gain',()=>{const r=base();r.events=[];return r;}],['insufficient-heal',()=>{const r=base();r.frames[2].runners[0].hp=900;return r;}],['clamp-plateau',()=>{const r=base();r.events=[event(820102,20)];r.frames[1].runners[0].hp=990;r.frames[2].runners[0].hp=1000;return r;}]] as const;
for(const [name,make] of unresolved){race=await imported(name,make());id=race.runners[0].id;const raw=JSON.stringify(race),start=race.frames.find(f=>f.time===10)!.runners[0].hp!,end=race.frames.find(f=>f.time===20)!.runners[0].hp!;near(hpAt(race,id,15.1,reference),start+(end-start)*.51);assert.equal(hpSampledBridges(race,id,reference).length,1,name);assert.equal(hpTimeline(race,id,reference).some(p=>p.kind==='jump-after'),false,name);assert.equal(hpAt(race,id,20,reference),end);assert.equal(JSON.stringify(race),raw);const path=metricPaths(race,'hp','time',v=>v,v=>v,reference)[0].path;assert.ok(verticesOf(path).some(v=>v.command==='M'&&v.x===20));}
input=base();input.events=[event(820104,15,0,1,1)];race=await imported('recorded-recipient',input);id=race.runners[0].id;near(hpAt(race,id,15,reference),842.5);
input=base();input.events=[];input.frames[2].runners[0].hp=700;race=await imported('ordinary-drain',input);id=race.runners[0].id;near(hpAt(race,id,15,reference),750);near(sampleAt(race,15)[0].hp,750);
for(const [name,idValue] of [['default-self',820105],['source-slot',820101]] as const){input=base();input.events=[event(idValue)];if(name==='source-slot')input.events[0].runnerId=null as any;race=await imported(name,input);near(hpAt(race,race.runners[0].id,15,reference),842.5);}
for(const [name,idValue,sourceIndex] of [['mixed-hp-order',820106,0],['foreign-unknown-definition',829999,1]] as const){input=base();input.events=[event(idValue,15,0,sourceIndex)];race=await imported(name,input);near(hpAt(race,race.runners[0].id,15,reference),815);assert.equal(hpSampledBridges(race,race.runners[0].id,reference).length,1);}
input=base();input.events=[event(820107,15,0,1,1)];input.frames[2].runners[0].hp=770;for(const r of input.runners)delete (r as any).teamGroup;
race=await imported('conditional-hp-hit-sampled-display',input);id=race.runners[0].id;before=JSON.stringify(race);const display=hpSampledBridges(race,id,reference);assert.equal(display.length,1);assert.deepEqual([display[0].start,display[0].end,display[0].startHp,display[0].endHp],[10,20,800,770]);near(hpAt(race,id,15,reference),785);near(sampleAt(race,15,reference)[0].hp,785);near(hpAt(race,id,10,reference),800);near(hpAt(race,id,20,reference),770);assert.equal(hpTimeline(race,id,reference).some(p=>p.kind==='jump-after'),false);assert.ok(hpTimeline(race,id,reference).some(p=>p.kind==='unknown'));assert.match(display[0].reason,/between recorded samples/);assert.equal(JSON.stringify(race),before);
input.runners[0].teamGroup=1;input.runners[1].teamGroup=2;race=await imported('known-hp-hit-keeps-instant-step',input);id=race.runners[0].id;assert.equal(hpSampledBridges(race,id,reference).length,0);near(hpAt(race,id,15,reference),782.5);assert.equal(hpTimeline(race,id,reference).filter(p=>p.time===15).length,2);
for(const [name,modify] of [['conditional-hit-sampled-increase',(r:any)=>{r.frames[2].runners[0].hp=830;}],['conditional-hit-sampled-unknown-mask',(r:any)=>{r.events[0].params.pop();}]] as const){input=base();input.events=[event(820107,15,0,1,1)];for(const r of input.runners)delete (r as any).teamGroup;modify(input);race=await imported(name,input);id=race.runners[0].id;assert.equal(hpSampledBridges(race,id,reference).length,1);near(hpAt(race,id,15,reference),815);assert.ok(hpHitEvidence(race,id,reference).every(e=>e.immunityInference==='unresolved'));}
for(const [name,end,support] of [['immunity-strict-insufficient-drop',798,true],['immunity-equal-drop-not-proof',795,false],['immunity-rounding-margin',796,false],['immunity-zero-endpoint',0,false]] as const){input=base();input.events=[event(820107,15,0,1,1)];input.frames[2].runners[0].hp=end;for(const r of input.runners)delete (r as any).teamGroup;race=await imported(name,input);id=race.runners[0].id;before=JSON.stringify(race);const evidence=hpHitEvidence(race,id,reference);assert.equal(evidence.length,1);assert.equal(evidence[0].immunityInference,support?'same-team-supported':'unresolved');near(evidence[0].nominalHpLoss,5);near(evidence[0].observedWindowDrop,800-end);assert.equal(hpSampledBridges(race,id,reference)[0].reason.includes('immunity inferred'),support);assert.equal(JSON.stringify(race),before);assert.ok(race.runners.every(r=>r.teamGroup==null));}
for(const [name,extra] of [['immunity-shared-recovery',event(820101,16)],['immunity-unknown-hp-event',event(820103,16)]] as const){input=base();input.events=[event(820107,15,0,1,1),extra];input.frames[2].runners[0].hp=798;for(const r of input.runners)delete (r as any).teamGroup;race=await imported(name,input);assert.equal(hpHitEvidence(race,race.runners[0].id,reference)[0].immunityInference,'unresolved');}
input=base();input.frames[1].runners[0].hp=null as any;race=await imported('missing-actual-hp-stays-gap',input);id=race.runners[0].id;assert.equal(hpSampledBridges(race,id,reference).length,0);assert.equal(hpAt(race,id,15,reference),null);assert.equal(hpAt(race,id,10,reference),null);near(hpAt(race,id,20,reference),830);
const running=()=>{const r=base();r.distance=2000;r.courseId=99991 as any;(r as any).category='practice';(r as any).conditions={ground:'1',weather:'1',season:'4'};for(const runner of r.runners){delete(runner as any).teamGroup;Object.assign(runner,{strategyCode:1,mood:3,lastSpurtDistance:-1,stats:{speed:1000,stamina:1000,power:1000,guts:1000,wisdom:600},aptitudes:{turf:7,middle:7,front:7,late:7}});}r.frames=[0,10,11].map((time,n)=>({time,runners:r.runners.map((runner,i)=>({runnerId:runner.id,distance:n===0?0:1000+(time-10)*20,speed:20,hp:[3000,1000,965][n],lane:.1+i*.1,temptationMode:0,blockFrontRunnerIndex:-1}))}));r.events=[event(820107,10.5,0,1,1)];return r;};
const model=async(name:string,input:any)=>{const race=await imported(name,input),id=race.runners[0].id,before=JSON.stringify(race),context={analysis:analyzeRace(race,reference),course:reference.courses[99991]},evidence=hpHitEvidence(race,id,reference,undefined,context)[0];assert.equal(JSON.stringify(race),before);return{race,id,context,evidence};};
let modeled=await model('normal-drain-plus-hit',running());near(modeled.evidence.normalHpMin!,20);near(modeled.evidence.normalHpMax!,20);near(modeled.evidence.hitLossMin!,35);assert.equal(modeled.evidence.hitInference,'applied-supported');assert.equal(modeled.evidence.immunityInference,'unresolved');assert.match(hpSampledBridges(modeled.race,modeled.id,reference,undefined,modeled.context)[0].reason,/Running drain20\.00 HP|Running drain 20\.00 HP/);
input=running();input.frames[2].runners[0].hp=980;modeled=await model('normal-drain-no-hit',input);assert.equal(modeled.evidence.hitInference,'immunity-supported');assert.equal(modeled.evidence.immunityInference,'same-team-supported');assert.ok(modeled.evidence.observedWindowDrop>modeled.evidence.nominalHpLoss);assert.ok(modeled.race.runners.every(r=>r.teamGroup==null));
input=running();input.frames[2].runners[0].hp=978;const downCourse={...reference.courses[99991],slopes:[{start:900,length:300,slopePercent:-1}]};race=await imported('downhill-unknown-mode-bound',input);id=race.runners[0].id;let context={analysis:analyzeRace(race,reference),course:downCourse};let modeledHit=hpHitEvidence(race,id,reference,undefined,context)[0];near(modeledHit.normalHpMin!,8);near(modeledHit.normalHpMax!,20);assert.equal(modeledHit.hitInference,'both-possible');
input=running();input.runners[0].strategyCode=3 as any;for(const f of input.frames)if(f.time){f.runners[0].distance-=500;f.runners[0].hp=f.time===10?1000:980;}input.events=[event(820108,10.5,0,1,1)];modeled=await model('early-pace-down-bounded',input);near(modeled.evidence.normalHpMin!,12);near(modeled.evidence.normalHpMax!,20);assert.equal(modeled.evidence.hitInference,'both-possible');
input=running();input.events.push({...event(820109,9,0,0),params:[0,820109,30000,0,0]});for(const f of input.frames)if(f.time)f.runners[0].speed=21;modeled=await model('direct-speed-not-hp-speed',input);near(modeled.evidence.normalHpMin!,20);assert.equal(modeled.evidence.hitInference,'applied-supported');
input=running();input.events.push({...event(820109,10.5,0,0),params:[0,820109,30000,0,0]});modeled=await model('direct-transition-withheld',input);assert.equal(modeled.evidence.normalHpMin,null);assert.equal(modeled.evidence.hitInference,'unresolved');
input=running();input.events.push({...event(820110,9,0,1,1),params:[1,820110,30000,0,1]});modeled=await model('foreign-direct-immunity-withheld',input);assert.equal(modeled.evidence.normalHpMin,null);assert.equal(modeled.evidence.hitInference,'unresolved');
input=running();const lateDrain=20*(1+200/Math.sqrt(600*1000));for(const f of input.frames)if(f.time){f.runners[0].distance+=500;if(f.time===11)f.runners[0].hp=1000-lateDrain-15;}modeled=await model('late-guts-drain',input);near(modeled.evidence.normalHpMin!,lateDrain);assert.equal(modeled.evidence.hitInference,'applied-supported');
input=running();for(const f of input.frames)if(f.time)f.runners[0].temptationMode=4 as any;input.frames[2].runners[0].hp=953;modeled=await model('rushed-hp-factor',input);near(modeled.evidence.normalHpMin!,32);near(modeled.evidence.normalHpMax!,32);assert.equal(modeled.evidence.hitInference,'applied-supported');
input=running();for(const f of input.frames)if(f.time)f.runners[0].distance+=500;input.runners[0].stats.guts=null as any;modeled=await model('late-missing-guts-withheld',input);assert.equal(modeled.evidence.normalHpMin,null);assert.equal(modeled.evidence.hitInference,'unresolved');
input=running();input.conditions.ground='3';input.frames[2].runners[0].hp=964.6;modeled=await model('heavy-ground-hp-factor',input);near(modeled.evidence.normalHpMin!,20.4);assert.equal(modeled.evidence.hitInference,'applied-supported');
input=running();input.events.push({time:9,type:5,runnerId:'fixture-0',skillId:null,label:'Synthetic dueling',params:[0]});const duelDrain=20*(12.2**2)/144;for(const f of input.frames)if(f.time)f.runners[0].speed=20.2;input.frames[2].runners[0].hp=1000-duelDrain-15;modeled=await model('duel-through-self-speed-only',input);near(modeled.evidence.normalHpMin!,duelDrain);near(modeled.evidence.normalHpMax!,duelDrain);assert.equal(modeled.evidence.hitInference,'applied-supported');
input=running();input.events.push({time:9,type:4,runnerId:'fixture-0',skillId:null,label:'Synthetic spot struggle',params:[0]});for(const f of input.frames)if(f.time){f.runners[0].distance-=500;f.runners[0].temptationMode=4;}input.frames[2].runners[0].hp=953;modeled=await model('spot-rushed-compound-bounds',input);near(modeled.evidence.normalHpMin!,32);near(modeled.evidence.normalHpMax!,72);assert.equal(modeled.evidence.hitInference,'both-possible');
console.log(JSON.stringify({cases,runningHpHypotheses:'passed',perHitEvidence:'passed',sampledDisplay:'passed',instantSteps:'passed',eventTimeCap:'passed',unknownTransitions:'passed',exactEndpoints:'passed',playbackAndSvg:'passed',portableFacts:'unchanged'}));
