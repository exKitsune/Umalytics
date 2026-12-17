import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {mergeScreenshots} from '../src/ocr/recognition';
import {countEffect,positionReason,combinationLabel,relatedGroups,packSlots,packSetup,strengthChoice,resizeSlots,selectedSlots,fieldMix,strategyShares,asEstimate,soloComparison,splitTimes,chance,decision,fieldChanges,fieldVerdict,scenarioRows,fieldContribution,fieldInteraction,purchaseDecision,swapChoices,frequency,locations,maxDebuffers,pressureChoice,pressureImpact,fieldRisk,staminaError,fieldRiskRange,rivalRange,debufferLabel,packCondition,timingReason,trialEvidence,trialGap,type SoloCheck,type SoloResult} from '../src/data/advisor-solo';
import {reviewedRunner} from '../src/ocr/reviewed-runner';
import {finishChart,finishClock,hpChart} from '../src/data/advisor-finishes';
import {tradeoff as buildTradeoff,buildCards,comparisonCard,fieldContrasts,comparisonNote,opportunity} from '../src/data/advisor-tradeoffs';
import type {ComparisonStats} from '../src/data/advisor-changes';
import type {ReferenceData} from '../src/data/reference';
import {addOffer,changeOutfit,changePotential,customRunner,learn,learned,manualOffer,nativeOffers,priceSteps,rebuild} from '../src/data/advisor-custom';

assert.equal(countEffect({targets:[210282],before:20,after:19},i=>i===210282?"Earth's Blessing":'unknown'),
  "The learned skill bonus for Earth's Blessing falls from +20% to +19%.");
assert.match(countEffect({targets:[1,2],before:0,after:2},String),/1, 2 rises from \+0% to \+2%/);
assert.match(positionReason({target:1,change:.04,kind:'lead'},'Angling and Scheming','This purchase'),/may make Angling and Scheming more likely.*being in the lead/);
assert.match(positionReason({target:1,change:-.06,kind:'draft'},'Skill','This swap'),/less likely.*following another runner/);
assert.equal(combinationLabel(['A','B'],2),'B');
assert.equal(combinationLabel(['A','B','C','D'],5),'A + C');
assert.equal(combinationLabel(['A','B','C'],7),'All 3');
const potential=[1,2,3,4,5,6].map(form=>({form,purchase:form>1?form:undefined,tags:[]}));
assert.deepEqual(relatedGroups(potential,[
  {target:1,need:3,phase:'heal',sources:[1,2,3,4,2]},
  {target:2,need:3,phase:'middle',sources:[1,2,6]},
  {target:5,need:3,phase:'middle',sources:[1,2,6]},
  {target:3,need:1,phase:'randomGold',sources:[2,4]}
]),[{target:1,ids:[2,3,4]},{target:5,ids:[2,6]}]);

const six=[...potential,{form:7,purchase:7,tags:[]}];
assert.deepEqual(relatedGroups(six,[{target:1,need:3,phase:'heal',sources:[2,3,4,5,6,7]}]),[{target:1,ids:[2,3,4,5,6,7]}]);
assert.equal(combinationLabel(['A','B','C','D','E','F'],63),'All 6');
const match={faster:48,slower:41,delta:-.002,margin:.008};
const finalist={finishTime:94.432,samples:100,soloAgainst:{other:match}} as unknown as SoloResult;
const alternative={finishTime:94.434,label:'other'} as SoloResult;
const skillsToCompare={
  1:{form:1,purchase:1,tags:[],opportunity:.85},
  2:{form:2,purchase:2,tags:[],opportunity:.62},
  3:{form:3,purchase:3,tags:[],opportunity:.3,typicalError:.34},
  4:{form:4,purchase:4,tags:[],opportunity:.9,locked:true},
  5:{form:5,purchase:5,tags:[],opportunity:.91},
  6:{form:6,tags:[],opportunity:.9},
  7:{form:7,purchase:7,tags:[],opportunity:.71},
};
const projected={...finalist,advice:{skills:skillsToCompare,links:[]},activations:{1:40,5:2}};
const rival={...alternative,advice:{skills:{5:skillsToCompare[5]},links:[]}};
assert.deepEqual(fieldChanges(projected,rival).map(x=>x.form),[7,2]);
assert.deepEqual(fieldChanges({...projected,samples:10},rival),[]);
assert.deepEqual(fieldChanges(projected),[]);
assert.deepEqual(fieldChanges({...projected,activations:{1:40,2:85,7:71,3:96}},rival).map(x=>x.form),[3,1]);
assert.equal(fieldContribution({edge:'other',slight:true}),'Leans toward skipping');
assert.equal(fieldContribution({edge:'close'}),'Too close');
assert.match(fieldInteraction({pair:[2,0],boost:true,driver:'triggers'},['One','Two','Three']),/Three and One.*better together.*activate/);
assert.match(fieldInteraction({pair:[0,1],boost:false,driver:'stamina'},['A','B']),/overlap.*recovery/);
assert.match(fieldInteraction({pair:[0,1],withOthers:[3],boost:true,driver:'triggers'},['A','B','C','D'],
  [{target:9,need:3,phase:'heal',sources:[11,12,13,14]}],[11,12,13,14],id=>id===9?'Festive Miracle':'C'),
  /A and B.*with D equipped.*Festive Miracle reach 3 recoveries\. C can also contribute/);
assert.match(fieldInteraction({pair:[0,1],withOthers:[2,3,4],boost:true,driver:'triggers'},['A','B','C','D','E']),
  /with C, D, and E equipped/);
const roleGate={form:200871,tags:['roster'],rivalTargets:{style:2,known:0,open:0,chance:0}};
assert.match(packCondition(roleGate),/No rival is a Pace Chaser/);
assert.match(packCondition({...roleGate,rivalTargets:{style:2,known:0,open:2,chance:.75}}),/75%/);
assert.match(packCondition({...roleGate,rivalTargets:{style:1,known:1,open:0,chance:1}}),/1 rival uses/);
assert.deepEqual(strategyShares([.375,.25,.125,.25],8),['3','2','1','2']);
assert.deepEqual(strategyShares([.375,.25,.125,.25],7),['38%','25%','12%','25%']);
assert.deepEqual(strategyShares([.3333,.3333,.3333,0]),['34%','33%','33%','0%']);
assert.match(soloComparison(finalist,alternative,'Build 2'),/too close to call/);
assert.match(soloComparison({...finalist,finishTime:94.32},alternative,'Build 2'),/114 ms faster than Build 2/);
assert.deepEqual(splitTimes({faster:1,slower:1,delta:0,margin:.02},3),[33.3,33.4,33.3]);
assert.deepEqual(splitTimes({faster:0,slower:5,delta:.03,margin:.02},5),[0,0,100]);
assert.deepEqual(splitTimes({faster:0,slower:0,delta:0,margin:0},100),[0,100,0]);

const reference={metadata:JSON.parse(readFileSync('public/data/metadata.json','utf8'))} as ReferenceData;
import {blankUma} from '../src/sandbox/model';
import {defaultOutfitSkills,withOwnUnique} from '../src/sandbox/editor';
import {offers as nativeUnlocks} from '../src/data/advisor-reference.json';
import gm from '../src/data/grandmasters.json';
import {tier} from '../src/data/advisor-custom';
import {installMasterCareer} from '../src/data/installed-master';
import type {Choice} from '../src/data/advisor-shop';
const swaps=[
  {id:1,group:1,price:100},{id:2,group:2,price:170},{id:3,group:2,price:100},
  {id:4,group:1,price:140},{id:5,group:3,price:151},{id:6,group:4,price:110,via:1},
  {id:7,group:5,price:90,conflict:'Unsupported'},{id:8,group:6,price:60}
] as Choice[];
assert.deepEqual(swapChoices(swaps,[],[1,2],1,320,[8],[]).map(c=>c.id),[4]);
assert.deepEqual(swapChoices(swaps,[],[1,2],1,320,[],[1]),[]);
assert.deepEqual(swapChoices(swaps,[],[1,6],1,320,[],[]),[]);
assert.deepEqual(swapChoices(swaps,[],[1,2],2,320,[8],[]).map(c=>c.id),[3,5,6]);
assert.ok(purchaseDecision({favored:true,drivers:['traffic']} as SoloCheck).includes('traffic'));
assert.ok(purchaseDecision({favored:false} as SoloCheck).includes('leaving'));
const d=customRunner(reference);
assert.equal(d.uma.cardId,100101);
const shopIds=()=>d.offers.flatMap(o=>priceSteps(d,o).map(s=>s.id)).sort();
assert.deepEqual(shopIds(),nativeOffers(100101,5).sort());
changeOutfit(d,100201,reference);
assert.deepEqual(shopIds(),nativeOffers(100201,5).sort());
assert.equal(d.budget,3200);
assert.equal(d.uma.skills.length,1);
changePotential(d,1,reference);
assert.deepEqual(shopIds(),[200432,200552,200712]);
const focus=d.offers.find(o=>o.id===200432)!;
manualOffer(focus,focus.id);focus.hint=3;
changePotential(d,5,reference);
assert.equal(d.offers.find(o=>o.id===200431)?.white,3);
changeOutfit(d,100101,reference);
assert.equal(d.offers.find(o=>o.id===200432)?.hint,3);
changeOutfit(d,100201,reference);
assert.deepEqual(shopIds(),nativeOffers(100201,5).sort());
const a=defaultOutfitSkills(blankUma(),reference);
const suzuka={...a.uma,cardId:100201,charaId:1002};
const b=defaultOutfitSkills({...suzuka,skills:[...suzuka.skills,{id:200492,level:1}]},reference,a.automatic);
assert.deepEqual(b.automatic.sort(),[200022,200431,200542,200551,200712].sort());
assert.deepEqual(withOwnUnique(b.uma,reference).skills,b.uma.skills);
assert.ok(b.uma.skills.some(s=>s.id===200492));
assert.ok(!b.uma.skills.some(s=>s.id===200432));
assert.deepEqual(defaultOutfitSkills({...blankUma(),cardId:100201,skills:[{id:200432,level:1}]},reference)
  .uma.skills.filter(s=>[200431,200432].includes(s.id)).map(s=>s.id),[200432]);
installMasterCareer({schema:2,source:{sha256:'new'},outfitSkills:{100201:[[200022,0],[200432,5]]}});
assert.deepEqual(nativeOffers(100201,5),[200022,200432]);
assert.deepEqual(nativeOffers(100201,4),[200022]);
installMasterCareer(undefined);
assert.equal(nativeOffers(100201).length,7);
assert.deepEqual(nativeOffers(108501),[202542,200502,202402,201392,202541,200851,202401]);
assert.deepEqual(nativeOffers(108501,2),[202542,200502,202402,201392]);
// Exercise the same outfit changes in both editors across the live fallback.
const globalRef={...reference,metadata:{...reference.metadata,skills:{...reference.metadata.skills,...gm.skills}}} as ReferenceData;
const draft=customRunner(globalRef);
let run=defaultOutfitSkills(blankUma(),globalRef);
for(const [card,rows] of Object.entries(nativeUnlocks)){
  const id=Number(card);
  changeOutfit(draft,id,globalRef);
  for(const rank of [1,2,3,4,5]){
    changePotential(draft,rank,globalRef);
    const known=rows.filter(([,n])=>rank>=n).map(([i])=>i);
    const accessible=draft.offers.flatMap(o=>priceSteps(draft,o).map(step=>step.id));
    assert.deepEqual(known.filter(i=>!accessible.includes(i)),[],card+' potential '+rank);
    assert.ok(draft.offers.every(o=>o.automatic&&known.includes(o.id)&&o.hint===0&&o.white===0));
    assert.equal(new Set(accessible).size,accessible.length);
  }
  run=defaultOutfitSkills({...run.uma,cardId:id,charaId:Math.floor(id/100)},globalRef,run.automatic);
  const unlocked=nativeOffers(id);
  const endpoints=unlocked.filter(i=>!unlocked.some(j=>tier(i).group===tier(j).group&&tier(j).order>tier(i).order));
  assert.deepEqual([...run.automatic].sort(),endpoints.sort(),card);
  assert.equal(run.uma.skills.length,endpoints.length+1,card);
  assert.ok(run.uma.skills.every(s=>globalRef.metadata.skills[s.id]?.rarity!==6));
}
d.offers=[]; // isolate the existing price and refund checks

assert.deepEqual(d.uma.skills.map(s=>[s.id,s.level]),[[100021,5]]);
addOffer(d,200432);
d.offers[0].hint=3;
addOffer(d,200431);
assert.deepEqual(d.offers,[{id:200431,hint:0,white:3}]);
d.offers[0].hint=1;
d.fast=true;
assert.deepEqual(priceSteps(d,d.offers[0]).map(s=>s.price),[84,112]);
learn(d,200432);
assert.deepEqual(priceSteps(d,d.offers[0]).map(s=>s.price),[112]);
d.budget=112;
rebuild(d,reference);
assert.equal(d.budget,196);
assert.equal(learned(d,reference).length,0);
learn(d,200431);
assert.equal(d.offers.length,0);
const scan=customRunner(reference,d.uma);
assert.equal(scan.budget,0);
assert.deepEqual(learned(scan,reference).map(s=>s.id),[200431]);
rebuild(scan,reference);
assert.equal(scan.budget,280);
assert.deepEqual(scan.offers,[{id:200431,hint:0,white:0}]);
rebuild(scan,reference);
assert.equal(scan.budget,280);
assert.equal(learned(d,reference).length,1);
const updates=JSON.parse(readFileSync('src/data/grandmasters.json','utf8'));
Object.assign(reference.metadata.skills,updates.skills);
const reviewed=mergeScreenshots([{image:0,lines:[],aptitudes:{Mile:'S'},stats:{speed:1450,stamina:950,power:1100,guts:705,wisdom:1120},
  skills:[{text:'Fully Focused',confidence:98,image:0}]}],reference,100201);
assert.equal(reviewed.skills[0].id,100201111);
const fromOcr=customRunner(reference,reviewedRunner(reviewed,reviewed.skills,reference));
assert.equal(fromOcr.uma.aptitudes.mile,'S');
assert.deepEqual(learned(fromOcr,reference).map(s=>s.id),[100201111]);
rebuild(fromOcr,reference);
assert.equal(fromOcr.budget,280);
assert.equal(fromOcr.offers[0].id,200431);
const check:SoloCheck={id:200431,form:100201111,active:300,value:.05,se:.005,changed:[],without:90};
const measured:SoloResult={ids:[200431],label:'Build 1',samples:2400,empty:0,activations:{100201111:2150},
  advice:{skills:{},links:[],checks:{200431:check},checked:330,empty:0}};
assert.deepEqual(trialEvidence(measured),{n:330,items:[check],empty:0});
assert.deepEqual(trialEvidence(measured,{n:700,items:[]}),{n:700,items:[]});
assert.deepEqual(asEstimate(check,330),{score:.05,se:.005,pairs:330});
assert.equal(locations([[500,501],[800,900]]),'500 m, 800–900 m');
assert.equal(chance(.004),'<1%');
assert.equal(frequency(1/1024),'<0.1%');
assert.equal(trialGap(90.123,90.245),'122 ms faster');
assert.match(decision(['traffic','timing']),/traffic.*acceleration/);
assert.equal(decision([]),'');
const rescore=scenarioRows({
  priority:{balanced:{edge:'close'},upside:{edge:'here',slight:true},reliable:{edge:'other',driver:'stamina'}},
  debuffers:{'0':{edge:'here'},auto:{edge:'close'},'1':{edge:'close'}}
},'balanced',undefined,'Build 2','My Build');
assert.equal(rescore.priority[1].choice,'My Build');
assert.match(rescore.priority[1].reason,/recovery/);
assert.deepEqual(rescore.pressure.map(x=>[x.label,x.current]),[['Auto',true],['No debuffers',false],['1 debuffer',false]]);
assert.equal(rescore.hint?.choice,'My Build');
const samePick=scenarioRows({priority:{balanced:{edge:'other'},upside:{edge:'close'},reliable:{edge:'other'}}},
  'reliable',undefined,'Build 1','Build 3');
assert.equal(samePick.hint,undefined);
assert.equal(samePick.pressure.length,0);
{
  const rule=(condition:string)=>({condition,rawDuration:0,durationUsage:0,effects:[]});
  assert.equal(opportunity([rule('is_lastspurt==1&corner==0')]),'a straight in the last spurt');
  assert.equal(opportunity([rule('near_count>=3'),rule('is_lastspurt==1')]),undefined);
  assert.equal(opportunity([rule('near_count>=3@is_lastspurt==1')]),undefined);
  const distribution={samples:200,medianTime:91.5,p10:91,p90:92,finishBins:{start:91000,width:16,counts:[...Array(100).fill(2)]}};
  const chart=finishChart(distribution,distribution)!;
  assert.equal(chart.length,50);
  assert.equal(chart.series[0].bars.at(-1)?.cumulative,100);
  assert.equal(chart.series[1].bars[0].hits,4);
  assert.equal(chart.series[0].spread,1000);
  assert.equal(chart.time(1),'1:31.032');
  assert.equal(finishClock(119.9998),'2:00.000');
  assert.equal(finishChart(distribution,{...distribution,samples:8}),undefined);
  assert.equal(finishChart(distribution,{samples:200}),undefined);
  assert.equal(finishChart(distribution,{...distribution,finishBins:{...distribution.finishBins,start:1}}),undefined);
  const health={samples:200,hpBins:{width:20,counts:[50,45,105,0],p10:0,p90:.4,median:.3,lowCount:200}};
  const reserve=hpChart(health,health)!;
  assert.equal(reserve.length,3);
  assert.equal(reserve.series[0].bars[0].pct,25);
  assert.equal(reserve.series[0].bars[1].cumulative,47.5);
  assert.equal(reserve.series[1].bars[2].cumulative,100);
  assert.equal(reserve.time(1),'0%');
  assert.equal(reserve.time(3),'0.4%');
  const zeros={...health,hpBins:{...health.hpBins,median:0,p90:0,counts:[200]}};
  assert.equal(hpChart(zeros,zeros)?.series[0].median,50);
  assert.equal(hpChart(health,zeros),undefined);
  assert.equal(hpChart(health,{samples:200}),undefined);
  assert.equal(hpChart(health,{...health,samples:201}),undefined);
  const stats:ComparisonStats={
    fields:{several:[500,77,68,65,55],none:[99,10,4,1,1],front:[400,90,15,30,60]},
    changes:{won:45,lost:44,allyWon:2,allyLost:3,fromAlly:12,toAlly:5},
    personal:[-.01,.025],team:[-.02,.02]
  };
  const slices=fieldContrasts(stats,1000);
  assert.deepEqual(slices.map(x=>[x.key,x.clear]),[['several',false],['front',true]]);
  assert.equal(slices[0].delta,1.8);
  assert.equal(slices[0].rest,2);
  assert.deepEqual(fieldContrasts({...stats,fields:{late:[200,200,1,0,0]}},1000),[]);
  const left={label:'A',cost:500,samples:1000,solo:200,team:400,ids:[1],against:{B:stats}};
  const right={...left,label:'B',solo:192,against:{}};
  const cm={goal:'solo'};
  assert.match(buildTradeoff(left,right,'Build 2',cm,String)!.title,/Front/);
  assert.match(comparisonNote(left,right,'Build 2',cm)!.body,/8 more.*8 fewer/);
  assert.equal(buildTradeoff(left,{...right,samples:50},'Build 2',cm,String),undefined);
  const result={...left,against:{B:{...stats,fields:{several:stats.fields?.several}}},activations:{42:400}};
  assert.match(buildTradeoff(result,{...right,activations:{42:500}},'Build 2',cm,String)!.note,/-10.0 pp/);
  const chase=rule('distance_type==3&is_lastspurt==1&corner==0&order_rate>=20&order_rate<=60');
  assert.match(buildTradeoff(result,right,'Build 2',cm,String,42,undefined,()=>[chase])!.note,/positions 2–5.*last spurt.*Leading/);
  assert.doesNotMatch(buildTradeoff(result,right,'Build 2',cm,String,42,undefined,()=>[chase,rule('corner==1')])!.note,/positions 2–5/);
  assert.match(comparisonNote(result,right,'Build 2',cm)!.condition,/No clear/);
  const lower={...result,solo:180,team:412,against:{B:{...stats,fields:undefined,changes:{
    won:20,lost:32,allyWon:24,allyLost:0,fromAlly:0,toAlly:0}}}};
  assert.match(buildTradeoff(lower,right,'Build 1',cm,String)!.note,/Personal WR was 1.20 pp below Build 1.*Team WR rose 1.20 pp.*uncertain/);
  assert.match(comparisonNote(lower,right,'Build 1',{goal:'team'})!.body,/Team WR was 1.20 pp higher.*personal WR fell 1.20/);
  const inferior={...lower,team:388,against:{B:{...lower.against.B,personal:[-.024,-.001] as [number,number]}}};
  assert.match(comparisonNote(inferior,right,'Build 1',cm)!.body,/gained 20 wins.*gave up 32.*Favor Build 1/);
  assert.doesNotMatch(comparisonNote(inferior,right,'Build 1',cm)!.body,/too close/);
  const nearTeam={...inferior,team:400};
  assert.match(comparisonNote(nearTeam,right,'Build 1',cm)!.body,/Teammates won.*within 0.05 pp/);
  const niche={...lower,against:{B:{...stats,fields:{front:[400,90,15,30,117] as [number,number,number,number,number]}}}};
  assert.match(buildTradeoff(niche,right,'Build 1',cm,String)!.note,/1.20 pp below.*18.75 pp.*14.50 pp.*44%/);
  const scenarios={priority:{balanced:{edge:'other'},upside:{edge:'close'},reliable:{edge:'other'}},
    pack:{mixed:{edge:'other'},front:{edge:'close'},late:{edge:'here',driver:'traffic'}}} as const;
  const field={edge:'other' as const,scenarios,other:['traffic']};
  const race={...left,finishTime:90.12,soloAgainst:{B:match},advice:{links:[],skills:{},fieldAgainst:{B:field}}};
  const rival={...right,finishTime:90.16};
  assert.match(buildTradeoff(race,rival,'Build 2',{goal:'time'},String)!.title,/Closer-heavy/);
  assert.match(comparisonNote(race,rival,'Build 2',{goal:'time'})!.condition,/favors this build/);
  assert.match(comparisonNote(race,rival,'Build 2',{goal:'time'})!.body,/traffic/);
  assert.equal(comparisonNote(race,left,'Itself',{goal:'time'}),undefined);
  const fast={...race,medianTime:90.05,fastDecile:89.8,slowDecile:90.4,p10:89.9,p90:90.25,
    soloAgainst:{B:{delta:-.05,margin:.004,faster:740,slower:185}}};
  const traffic={...rival,medianTime:90.1,fastDecile:89.86,slowDecile:90.45,p10:89.95,p90:90.3,
    activations:{31:871},advice:{links:[],skills:{
      30:{form:30,purchase:30,tags:['traffic'],price:120,opportunity:.84},
      31:{form:31,purchase:31,tags:['traffic'],price:220,opportunity:.62}
    }}};
  const depends={...traffic,advice:{...traffic.advice,fieldAgainst:{[fast.label]:{edge:'here' as const,here:['traffic']}}}};
  const reason=buildTradeoff(depends,fast,'Build 1',{goal:'time'},String,0,0,()=>
    [{...rule('phase_firsthalf_random==2'),precondition:'order_rate_out50_continue==1&temptation_count==0'}]);
  assert.match(reason!.note,/staying toward the back without rushing/);
  assert.doesNotMatch(buildTradeoff(depends,fast,'Build 1',{goal:'time'},String)!.note,/crowd/);
  const conflict=comparisonNote(fast,traffic,'Build 6',{goal:'time'},id=>'skill '+id)!;
  assert.match(conflict.body,/74%.*60 ms.*50 ms/);
  assert.match(conflict.condition,/skill 30.*84%/);
  assert.doesNotMatch(comparisonNote(fast,{...traffic,p90:90.2},'Build 6',{goal:'time'})!.body,/74%/);
  const backed={...fast,advice:{...fast.advice,reserveTie:{against:'B',gain:27,reduction:18,checks:2,count:null}}};
  assert.match(buildTradeoff(backed,traffic,'Build 2',{goal:'time'},String)!.note,/27 ms.*at least 18 percentage points.*zero and one/);
  assert.match(comparisonNote(depends,backed,'Build 1',{goal:'time'},String)!.body,/Build 1 averaged 27 ms/);
  const oldTie={...backed,advice:{...backed.advice,original:true}};
  assert.match(comparisonNote(oldTie,traffic,'Build 2',{goal:'time'})!.body,/original search/);
  assert.doesNotMatch(buildTradeoff(backed,{...traffic,label:'C'},'Build 3',{goal:'time'},String)!.note,/27 ms/);
  const promoted={...fast,advice:{...fast.advice,paceTie:{against:'B',skill:31,start:116,final:42}}};
  assert.match(buildTradeoff(promoted,traffic,'Build 2',{goal:'time'},String)!.note,/31.*116 ms.*42 ms/);
  assert.match(comparisonNote(promoted,traffic,'Build 2',{goal:'time'},String)!.condition,/broke the tie/);
  assert.doesNotMatch(buildTradeoff(promoted,{...traffic,label:'C'},'Build 3',{goal:'time'},String)!.note,/116 ms/);
  // Rows are in display order. Similar alternatives should explain their own swap
  // even when they all use the same expensive conditional skill.
  const cardRow=(label:string,ids:number[],cost:number)=>({...race,label,ids,evolved:[],cost,
    advice:{...traffic.advice,skills:{...traffic.advice.skills,7:{form:7,purchase:7,tags:['rank'],first:1,last:4,opportunity:.18},
      8:{form:8,purchase:8,tags:['corner','velocity']}},
      fieldAgainst:{A:{edge:'close' as const,here:['traffic']},B:{edge:'close' as const,here:['traffic']}}}});
  const shopGroups=[[1],[2],[3],[30],[31],[6,9],[7],[8]].map(group=>({key:String(group[0]),
    steps:group.map(id=>({id,offer:{price:id===6?200:id===9?50:100}}))}));
  const candidates=[cardRow('A',[1,2,3],300),cardRow('B',[30,31,6],400),
    cardRow('C',[30,31,6,7],500),cardRow('D',[30,31,9,8],350)];
  const list=buildCards(candidates,{goal:'time'},String,()=>undefined,[],[],shopGroups);
  assert.deepEqual(list.map(x=>x.rival),[1,0,1,1]);
  assert.equal(list[2].reference,'Build 2');
  const switched=comparisonCard(candidates,2,candidates[0],{goal:'time'},String,()=>undefined,[],[],shopGroups)!;
  assert.equal(comparisonCard(candidates,2,candidates[2],{goal:'time'},String,()=>undefined,[],[],shopGroups),undefined);
  assert.equal(switched.reference,'Build 1');
  assert.equal(switched.rival,0);
  assert.ok(switched.changes>list[2].changes);
  assert.notDeepEqual(switched.reason,list[2].reason);
  const manualCard=comparisonCard(candidates,0,cardRow('Your plan',[1,2,8],300),
    {goal:'time'},String,()=>undefined,[],[],shopGroups)!;
  const cmCards=[{...left,evolved:[]},{...right,evolved:[]},{...right,label:'C',evolved:[]}];
  assert.match(comparisonCard(cmCards,0,cmCards[1],cm,String,()=>undefined,[],[],shopGroups)!.reason!.title,/Front/);
  // Unmatched builds have no paired evidence. Do not reuse the previous verdict.
  assert.equal(comparisonCard(cmCards,0,cmCards[2],cm,String,()=>undefined,[],[],shopGroups)!.reason,undefined);
  assert.equal(manualCard.reference,'My Build');
  assert.equal(manualCard.added,3);
  assert.equal(manualCard.removed,8);
  assert.equal(list[2].added,7);
  assert.match(list[2].reason!.note,/top 4.*18%/);
  assert.equal(list[3].lower,9);
  assert.equal(list[3].removed,6);
  assert.equal(list[3].reason!.title,'Speed on corners');
  assert.match(list[3].reason!.note,/9 instead of 6 to fit 8/);
  for(const item of list)assert.doesNotMatch(JSON.stringify(item.reason),/\d+ SP/);
  const rematched={...left,against:{B:{...stats,pace:[600,300,95,40] as [number,number,number,number]}}};
  assert.match(comparisonNote(rematched,right,'Build 2',cm)!.condition,/600 races.*95/);
}
const verdict=fieldVerdict({edge:'here',here:['traffic','mean'],other:['timing']},'Build 1','My Build');
assert.match(verdict.title,/favors Build 1/);
assert.match(verdict.note,/traffic/);
assert.doesNotMatch(verdict.note,/course/);
assert.match(fieldVerdict({edge:'close',here:['traffic'],other:['timing']},'Build 1','My Build').note,/tradeoff.*traffic.*course/);
assert.match(fieldVerdict({edge:'other',slight:true},'Build 1','My Build').title,/Slight edge for My Build/);
assert.match(fieldVerdict({edge:'missing'},'Build 1','My Build').title,/unavailable/);
assert.match(fieldVerdict({edge:'close'},'Build 1','My Build').title,/No clear favorite/);
assert.match(packCondition({form:1,tags:['shared']}),/four other/);
const forecast={outfits:119,profiles:{mixed:[.25,.25,.25,.25],front:[.5,.25,.2,.05],late:[.05,.1,.35,.5]}};
assert.deepEqual(fieldMix(forecast,'mixed',[5,1,3,0]),[.5625,.0625,.3125,.0625]);
assert.deepEqual(fieldMix(forecast,'late',[1,5,2,4]),[.5,.25,0,.25]);
assert.deepEqual(fieldMix(forecast,'front',[0]),forecast.profiles.front);
assert.equal(pressureImpact({before:.56,after:.234,count:1},'the swap'),
  'With 1 debuffer, the swap lowers estimated exhaustion in traffic from 56% to 23%.');
assert.equal(maxDebuffers(18,2),4);
assert.equal(maxDebuffers(2,0),1);
assert.equal(maxDebuffers(4,2),1);
assert.deepEqual(pressureChoice('auto',4),{stress:0});
assert.deepEqual(pressureChoice('r0',4),{stress:0,debuffers:0});
assert.deepEqual(pressureChoice('r3',4),{stress:0,debuffers:3});
assert.deepEqual(pressureChoice('r2',1),{stress:0});
assert.deepEqual(pressureChoice('3',3),{stress:3});
assert.deepEqual(pressureChoice('30',4),{stress:30});
for(const bad of ['r5','31','-1','null','r','one'])assert.deepEqual(pressureChoice(bad,4),{stress:0});
assert.deepEqual([.00001,.564,.999].map(fieldRisk),['<1%','56%','>99%']);
const range={count:null,estimates:[.14,.34,.38,.47,.50],typicalError:.07};
const measuredErrors={...range,errors:[.04,.06,.07,.1,.12]};
assert.equal(staminaError(measuredErrors),'4–12');
assert.equal(staminaError({...measuredErrors,count:0}),'4');
assert.equal(staminaError({...measuredErrors,count:3}),'10');
assert.equal(staminaError(range),'7');
assert.equal(fieldRiskRange(range),'14–50%');
assert.equal(fieldRiskRange({...range,count:0}),'14%');
assert.equal(fieldRiskRange({...range,estimates:[0,.995]}),'<1% to >99%');
assert.equal(fieldRiskRange({...range,estimates:[.14,.141]}),'14%');
assert.equal(rivalRange({...range,estimates:[0,.12]}),'0 or 1 debuffer');
assert.equal(rivalRange(range),'0–4 debuffers');
assert.equal(rivalRange({...range,count:0}),'No debuffers');
assert.deepEqual([0,1,2].map(debufferLabel),['No debuffers','1 debuffer','2 debuffers']);
assert.deepEqual(packSlots([1,7]),Array(8).fill(0));
assert.deepEqual(packSetup({pack:'alone'}),{pack:'mixed',allyCount:2,slots:Array(8).fill(0)});
assert.equal(strengthChoice(undefined),'typical');
assert.equal(strengthChoice('stronger'),'stronger');
assert.equal(strengthChoice('weaker'),'weaker');
assert.equal(strengthChoice('unsupported'),'typical');
assert.deepEqual(packSetup({fieldSize:2,allyCount:2}),{pack:'mixed',allyCount:0,slots:[0]});
assert.deepEqual(packSetup({fieldSize:12,allyCount:0,pack:'front',lineup:Array(11).fill(4)}),
  {pack:'front',allyCount:0,slots:Array(11).fill(4)});
assert.deepEqual(resizeSlots([5,1,3,4,2],2,4,1),[5,3,4]);
assert.deepEqual(resizeSlots([3,4,2],0,6,2),[0,0,3,4,2]);
assert.deepEqual(resizeSlots([5,1,3,4,2],2,9,2),[5,1,3,4,2,0,0,0]);
assert.deepEqual(strategyShares([4/11,3/11,3/11,1/11],11,12),['4','3','3','1']);
assert.match(packCondition({form:1,tags:['post'],fieldSize:12,posts:[2,12]}),/2 of 12/);
assert.match(packCondition({form:1,tags:['rank'],fieldSize:18,first:4,last:9}),/positions 4–9/);
assert.equal(selectedSlots('alone',packSlots([5,2,0,0,1,0,0,0])),undefined);
assert.equal(selectedSlots('mixed',packSlots()),undefined);
assert.deepEqual(selectedSlots('front',packSlots([5,2,0,0,1,0,0,0])),[5,2,0,0,1,0,0,0]);
assert.match(packCondition({form:1,tags:['roster'],sameStyle:{minimum:3,maximum:4,op:'>=',need:4}}),/3–4/);
assert.match(packCondition({form:1,tags:['roster'],sameStyle:{minimum:2,maximum:3,op:'<=',need:1}}),/cannot trigger/);
assert.match(packCondition({form:1,tags:['rank'],first:2,last:4}),/positions 2–4/);
assert.match(timingReason({form:1,tags:['kick'],window:.2}),/limits/);
assert.match(timingReason({form:1,tags:['recover'],recovery:1.5}),/1.5% of max HP/);
assert.match(timingReason({form:1,tags:['spendsHp','velocity'],hpCost:2}),/cost 2% of max HP/);
const variableCost=timingReason({form:1,tags:['spendsHp','velocity'],hpCost:.96,costRolls:[[61,0],[30,2],[9,4]]});
assert.match(variableCost,/61%.*30%.*2%.*9%.*4%.*0.96%/);
assert.doesNotMatch(variableCost,/100%/);
console.log('Advisor custom workflow passed');
