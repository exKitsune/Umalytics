import assert from 'node:assert/strict';
import {impactPercent,impactText,buildUsage,savedFieldRanks,type SavedPilot,fieldOrder,fieldSummary,type FieldRank,activeRate,formScore,hasImpact,recoveryUpgrade,recoveryValue,perHundred,buildAverages,impactLabel,impactQuestions,otherForm,uncertain,type SearchScore} from '../src/data/advisor-impact';
import {balancedAce, changedSkills, skillExchanges, matchKey, lineupTables, changedFinishes, raceConditions, sharedSkillChanges, sharedSkillGate, activationRate, resultPair, staminaChange, winSources, type ComparisonStats, type Rematch} from '../src/data/advisor-changes';
import {readFileSync} from 'node:fs';
import {parseRaceJson} from '../src/data/import';
import {parseCareer,careerForHorse} from '../src/data/career';
import {toPortableRace,toShareableRace} from '../src/data/share';
import {rating,supportLevel,baseAffinity,careerReference,factorGroups,familyFactors,careerDate,g1Wins,g1WinGroups,raceAffinity,parentAffinity,grandparentAffinity,ancestorScenario,statRank} from '../src/data/career-display';
import {collectorStatus} from '../src/collector-status';
import {defaultSettings,type Health} from '../src/api';
import {mergeSkillMetrics,type SkillMetric} from '../src/data/skill-metrics';
import {skillCost,totalSkillCost} from '../src/data/skill-cost';
import {characterUrl,supportUrl} from '../src/data/career-display';

{
  const old={label:'Your plan',samples:4096,solo:800,team:1260};
  const alt={...old,label:'Build A',solo:790};
  const change:ComparisonStats={changes:{won:89,lost:81,fromAlly:0,toAlly:0,allyWon:1,allyLost:1},personal:[-.01,.01],team:[-.01,.01]};
  const test:Rematch={matchedRolls:true,teams:3400,rows:[
    {...old,samples:20000,solo:4008,team:7820,against:{'Build A':change}},
    {...alt,samples:20000,solo:4000,team:7812,against:{'Your plan':{...change,changes:{...change.changes,won:81,lost:89}}}}
  ]};
  assert.equal(matchKey(old.label,alt.label),matchKey(alt.label,old.label));
  assert.equal(resultPair(old,alt,test).result?.changes.won,89);
  assert.equal(resultPair(alt,old,test).result?.changes.won,81);
  assert.equal(resultPair(alt,old,test).second.solo,4008);
  assert.equal(resultPair(old,alt).first.solo,800);
  assert.equal(resultPair(old,{...alt,label:'Build B'},test).first.samples,4096);
  assert.equal(resultPair(old,old,test).test,undefined);
  assert.deepEqual(lineupTables(test,old.label),[]);
  assert.deepEqual(raceConditions(test,old.label),[]);
  assert.equal(changedFinishes(test,old.label),undefined);
  test.otherPlaces=[[50,10,0,0,0,0,0,29],[41,20,0,0,0,0,0,20]];
  const places=changedFinishes(test,old.label)!;
  assert.equal(places.second,9);
  assert.equal(places.max,50);
  assert.deepEqual(places.rows.map(r=>[r.place,r.net]),[['2nd',9],['3rd',-10],['9th',9]]);
  assert.equal(places.rows.reduce((v,r)=>v+r.net,0),8);
  assert.equal(changedFinishes(test,alt.label)?.second,-9);
  assert.equal(changedFinishes(test,'Old build'),undefined);
  assert.equal(changedFinishes({...test,otherPlaces:[[1],[2]]},old.label),undefined);
  assert.equal(changedFinishes({...test,otherPlaces:[test.otherPlaces[0],test.otherPlaces[0]]},old.label),undefined);
  assert.equal(activationRate(old,11),undefined);
  assert.equal(activationRate({...old,activations:null},11),undefined);
  assert.deepEqual(activationRate({...old,activations:{}},11),{n:0,rate:'0.0%'});
  assert.deepEqual(activationRate({...old,activations:{11:1024}},11),{n:1024,rate:'25.0%'});
  assert.deepEqual(sharedSkillChanges(test,old.label),[]);
  test.sharedActivations={11:[14500,13900,.009,.047],12:[3100,4000,-.065,-.02],
    13:[7350,7360,-.01,.01],14:[20005,0,.93,1],15:[0,500,.01,.03]};
  assert.deepEqual(sharedSkillChanges(test,old.label).map(r=>[r.id,r.first,r.second,r.delta]),[
    [12,15.5,20,-4.5],[11,72.5,69.5,3]
  ]);
  assert.deepEqual(sharedSkillChanges(test,alt.label).map(r=>[r.id,r.delta,+r.lower.toFixed(2),+r.upper.toFixed(2)]),[
    [12,4.5,2,6.5],[11,-3,-4.7,-.9]
  ]);
  assert.deepEqual(sharedSkillChanges(test,'Unknown'),[]);
  const calm={precondition:'distance_rate>=66&order_rate_out50_continue==1&temptation_count==0',
    condition:'running_style==4&phase_firsthalf_random==2'};
  assert.match(sharedSkillGate([calm]),/Rushed/);
  assert.equal(sharedSkillGate([calm,{condition:'phase==1'}]),'');
  assert.equal(sharedSkillGate([{condition:'temptation_count==0@phase==1'}]),'');
  assert.equal(sharedSkillGate([{condition:'running_style_temptation_count==0'}]),'');
  assert.equal(sharedSkillGate(undefined),'');
  test.conditions={rushed:[1430,2050,-.042,-.02],spurt:[19000,19001,-.01,.01]};
  const first=raceConditions(test,old.label),second=raceConditions(test,alt.label);
  assert.equal(first[0].favorable,true);
  assert.equal(first[0].delta,-3.1);
  assert.equal(second[0].delta,3.1);
  assert.equal(second[0].lower,2);
  assert.equal(second[0].favorable,false);
  assert.equal(second[1].clear,false);
  assert.deepEqual(raceConditions(test,'Stale build'),[]);
  test.byDebuffers=[
    {debuffers:0,samples:10000,personal:[2000,1950,-.01,.02],team:[4000,4000,-.02,.02]},
    {debuffers:2,samples:10000,personal:[2008,2050,-.02,.01],team:[3820,3812,-.02,.02],exhaustion:[500,750,-.05,-.01]}
  ];
  assert.deepEqual(lineupTables(test,'Stale build'),[]);
  const forward=lineupTables(test,old.label)[0].rows,reverse=lineupTables(test,alt.label)[0].rows;
  assert.deepEqual(forward.map(x=>x.count),['0','2+']);
  assert.equal(forward[0].cells[0]?.delta,.5);
  assert.equal(reverse[0].cells[0]?.delta,-.5);
  assert.equal(forward[0].cells[2],undefined);
  assert.equal(forward[0].cells[0]?.clear,false);
  assert.deepEqual(reverse[1].cells[2],{first:7.5,second:5,delta:2.5,lower:1,upper:5,clear:true});
  test.strategy=4;
  test.byStrategy=test.byDebuffers.map((r,i)=>({...r,shared:!!i}));
  test.byLineup=test.byDebuffers.map((r,i)=>({...r,shared:!!i}));
  const tabs=lineupTables(test,old.label);
  assert.deepEqual(tabs.map(t=>t.id),['roles','style','both']);
  assert.equal(tabs[1].header,'Other End Closers');
  assert.deepEqual(tabs[1].rows.map(r=>r.count),['0','1+']);
  assert.deepEqual(tabs[2].rows.map(r=>r.count),['0 · 0','2+ · 1+']);
  assert.equal(lineupTables(test,alt.label)[2].rows[0].cells[0]?.delta,-.5);
  assert.deepEqual(lineupTables({...test,byDebuffers:undefined},old.label).map(t=>t.id),['style']);
  assert.match(lineupTables({...test,strategy:1},old.label)[1].note,/Runaways/);
  assert.deepEqual(lineupTables({...test,strategy:99},old.label).map(t=>t.id),['roles']);
}

{
  const first={samples:4000,empty:100}, second={samples:4000,empty:120};
  assert.deepEqual(winSources({won:96,lost:103,fromAlly:34,toAlly:20,allyWon:50,allyLost:51}),{rivals:-7,allies:14});
  assert.deepEqual(staminaChange(first,second,[-.02,.01]),
    {rate:'2.50%',other:'3.00%',delta:-20,verdict:'Too close to call'});
  assert.equal(staminaChange(second,first,[.001,.02])?.verdict,'Higher risk');
  assert.equal(staminaChange(first,second,[-.02,-.001])?.verdict,'Lower risk');
  assert.equal(staminaChange(first,second)?.verdict,'');
  assert.equal(staminaChange(first,{...second,empty:null}),undefined);
  assert.equal(staminaChange(first,{...second,samples:200}),undefined);
  assert.equal(staminaChange({samples:55,empty:0},{samples:55,empty:0}),undefined);
}
const captured={trained_chara_id:71,owner_viewer_id:111222333444,card_id:100101,rank_score:12868,rank:14,rarity:3,talent_level:5,scenario_id:2,
  speed:1200,stamina:908,power:695,guts:545,wiz:497,proper_ground_turf:7,proper_distance_mile:8,nickname_id:97,
  skill_array:[{skill_id:200011,level:1}],support_card_list:[{position:1,support_card_id:30028,exp:37785,limit_break_count:1}],
  race_result_list:[{program_id:1,turn:40,result_rank:1,result_time:1000000}],factor_info_array:[{factor_id:100101,level:3}],
  succession_chara_array:[{position_id:10,card_id:100201,owner_viewer_id:222333444555,factor_info_array:[{factor_id:100101,level:2}]}],
  authentication_token:'not-career-data',private_envelope:{should:'never export'}};
const career=parseCareer(captured)!;
assert.equal(career.score,12868);assert.equal(career.stats.power,695);assert.equal(career.aptitudes.mile,8);assert.equal(career.epithetId,97);
assert.equal(career.legacies[0].trainerId,'222333444555');assert.equal(career.legacies[0].skills,null,'Missing skill list is not an empty list');
assert.equal(career.legacies[0].stats.speed,null);assert.equal(career.supports![0].borrowed,null,'Slot is not evidence of borrowing');
assert.equal(supportLevel(career.supports![0]),35);assert.equal(supportLevel({...career.supports![0],exp:118185}),50);
assert.equal(parseCareer({...captured,owner_viewer_id:0,viewer_id:999})!.trainerId,'999');
assert.equal(JSON.stringify(career).includes('not-career-data'),false);
assert.deepEqual(parseCareer(career),career,'Normalized career round trip');
const horse={trained_chara_id:71,owner_viewer_id:111222333444};
assert.equal(careerForHorse(horse,{trained_chara_array:[{...captured,owner_viewer_id:333},captured]})!.score,12868);
assert.equal(careerForHorse(horse,{trained_chara_array:[captured,{...captured}]}),undefined,'Ambiguous identity must not pick one');
assert.equal(careerForHorse({card_id:100101},{trained_chara_array:[captured]}),undefined,'Card alone does not identify a trained career');
assert.equal(careerForHorse({...horse,trainer_name:'Test trainer',trained_chara_data:captured},{})!.trainerName,'Test trainer');
const incompleteHistory={...captured,win_saddle_id_array:[],succession_chara_array:[
  {position_id:10,card_id:100201,win_saddle_id_array:[]},
  {position_id:11,card_id:100301,win_saddle_id_array:[12,16]},
  {position_id:12,card_id:100401},
]};
const raceHistory=careerForHorse({...horse,trained_chara_data:incompleteHistory},{})!;
assert.deepEqual(raceHistory.saddles,[],'An explicitly empty own history remains empty');
assert.equal(raceHistory.legacies[0].saddles,null,'Empty race ancestor histories are unavailable, not zero wins');
assert.deepEqual(raceHistory.legacies[1].saddles,[12,16],'Retain populated ancestor histories');
assert.equal(raceHistory.legacies[2].saddles,null);
assert.equal(grandparentAffinity(raceHistory.legacies[0],raceHistory.legacies[1]).race,null,'Unavailable history cannot produce a zero affinity bonus');
assert.deepEqual(parseCareer(incompleteHistory)!.legacies[0].saddles,[],'A complete profile can explicitly report no wins');
assert.deepEqual(parseCareer(raceHistory),raceHistory,'Unavailable race history survives normalized reimport');
assert.equal(careerForHorse(horse,{trained_chara_array:[incompleteHistory]})!.legacies[0].saddles,null,'Source-array and nested race careers follow the same rule');
assert.equal(rating(12099)?.label,'A');assert.equal(rating(12100)?.label,'A+');assert.equal(rating(19600)?.label,'UG');assert.equal(rating(28800)?.label,'UE');
assert.equal(rating(null,14)?.label,'A+');assert.equal(rating(null,null),null);
assert.equal(skillCost(200012).cost,90);assert.equal(skillCost(200011).cost,200);assert.equal(skillCost(200013).cost,0);
assert.equal(skillCost(100011).cost,0,'Native unique is not purchased');
assert.equal(skillCost(202491).cost,360,'Razor-Sharp Steps includes Sharp Steps');
assert.equal(skillCost(202492).cost,180);
assert.deepEqual(totalSkillCost([{id:202491,level:1},{id:202492,level:1}]),{total:360,unknown:0});
assert.equal(supportUrl(30097),'https://gametora.com/\u0075mamusume/supports/30097-mr-cb');
assert.equal(supportUrl(30128),'https://gametora.com/\u0075mamusume/supports/30128-sweep-tosho');
assert.equal(supportLevel({id:30128,exp:118185,level:null,limitBreak:4,position:6,borrowed:true}),50);
assert.equal(careerReference.supports[30128].command,106,'New Sweep Tosho is Wit');
assert.equal(characterUrl({cardId:105701} as any,'Mr. C.B.'),'https://gametora.com/\u0075mamusume/characters/105701-mr-cb');
assert.equal(supportUrl(987654321),null,'Never guess a URL from display text');
assert.deepEqual(totalSkillCost([{id:200011,level:1},{id:200012,level:1},{id:200011,level:1},{id:987654321,level:1}]),{total:200,unknown:1});
assert.equal(careerReference.programs[1].name,'February Stakes');assert.equal(careerReference.programs[36].name,'Manyo Stakes');assert.equal(careerReference.programs[1068].name,'Junior Make Debut');assert.ok(Object.values(careerReference.programs).every(r=>!/^Race \d+$/.test(r.name)));assert.equal(careerReference.scenarios[2],'Unity Cup');
const ids=Object.keys(careerReference.relations).map(Number).slice(0,3);
assert.equal(baseAffinity(ids[0],ids[1]),baseAffinity(ids[1],ids[0]));assert.ok(baseAffinity(...ids)!<=baseAffinity(ids[0],ids[1])!);
assert.equal(baseAffinity(ids[0],ids[0]),0);assert.equal(baseAffinity(ids[0],999999),null);
const knownFactor=Number(Object.keys(careerReference.factors)[0]);
const zeroLevel=parseCareer({...captured,factor_info_array:[{factor_id:knownFactor,level:0}]})!;
assert.equal(zeroLevel.factors![0].stars,null,'Capture level zero is not a zero-star spark');
assert.equal(factorGroups(zeroLevel.factors,null)[0].stars,careerReference.factors[knownFactor].stars);
const factor=Object.entries(careerReference.factors).find(([,f])=>f.skillIds.length)!;
assert.equal(factorGroups([{id:Number(factor[0]),stars:3}],null)[0].owned,false);
assert.equal(factorGroups([{id:Number(factor[0]),stars:3}],[{id:factor[1].skillIds[0],level:1}])[0].owned,true);
const fixture=JSON.parse(readFileSync('tests/fixtures/race.json','utf8'));fixture.runners[0].career=career;fixture.runners[0].rankScore=null;
const parsed=parseRaceJson(fixture)[0];assert.deepEqual(parsed.runners[0].career,career);assert.equal(parsed.runners[0].rankScore,12868);
const portable=toPortableRace(parsed);assert.deepEqual(parseRaceJson(portable)[0].runners[0].career,career);
assert.equal('career' in toShareableRace(parsed).runners[0],false,'Anonymous sharing must not leak career owner IDs');
console.log('Career projection, source identity, rating, public catalog, support levels, SP and portable data passed');

const speedFactors=Object.entries(careerReference.factors).filter(([,f])=>f.group===careerReference.factors[knownFactor].group);
const spark=(stars:number)=>({id:Number(speedFactors.find(([,f])=>f.stars===stars)![0]),stars:null});
const parent={...career,cardId:100201,factors:[spark(3)],saddles:[1,12,16,18,18,70]};
const gp={...career,cardId:100301,factors:[spark(2)],saddles:[12,16]};
const gp2={...career,cardId:100401,factors:[spark(1)],saddles:[12]};
assert.deepEqual([...g1Wins(parent)].sort((a,b)=>a-b),[12,16,18],'Only distinct individual G1 records count');
assert.deepEqual(g1WinGroups(parent).map(g=>[g.label,g.races.map(r=>r.id)]),[['Classics & fillies',[18,12,16]]]);
const allWins={...parent,saddles:Object.keys(careerReference.g1Wins).map(Number)};
const grouped=g1WinGroups(allWins);
assert.deepEqual(grouped.map(g=>g.label),['Junior','Classics & fillies','Mile','Sprint','Spring','Autumn','Dirt']);
assert.equal(grouped.flatMap(g=>g.races).length,g1Wins(allWins).size,'Every recorded G1 variant has exactly one category');
assert.equal(new Set(grouped.flatMap(g=>g.races.map(r=>r.id))).size,g1Wins(allWins).size);
assert.ok(grouped.find(g=>g.label==='Spring')!.races.some(r=>r.id===147),'Alternate Takarazuka record stays in Spring');
assert.ok(grouped.find(g=>g.label==='Dirt')!.races.some(r=>r.id===164),'Alternate JBC venue stays in Dirt');
assert.deepEqual(g1WinGroups({...parent,saddles:[]}),[],'Do not fill boxes with unwon races');
assert.equal(raceAffinity(parent,gp),6);assert.equal(raceAffinity({...parent,saddles:null},gp),null);
const joined=familyFactors([parent,gp,gp2],parent);
assert.equal(joined.length,1);assert.equal(joined[0].stars,6);assert.equal(joined[0].parentStars,3);
assert.equal(familyFactors([parent,gp,gp2],parent,gp)[0].stars,2);
assert.equal(familyFactors([parent,gp,gp2],parent,parent)[0].parentStars,0);
const fromGp=familyFactors([parent,{...gp,factors:[{id:3000101,stars:1}]}],parent);
assert.equal(fromGp.find(f=>f.id===3000101)?.parentStars,0);
assert.equal(parentAffinity(parent,[gp,gp2]).race,9,'Only the two parent–grandparent pairs contribute race bonuses');
assert.equal(grandparentAffinity(parent,gp).base,baseAffinity(1002,1003));
const familyBase=baseAffinity(1002,1003)!+baseAffinity(1002,1004)!;
assert.deepEqual(parentAffinity(parent,[gp,gp2]),{base:familyBase,race:9,total:familyBase+9});
assert.equal(parentAffinity(parent,[gp]).total,null,'Missing ancestor must not appear as complete affinity');
assert.equal(grandparentAffinity(parent,{...gp,cardId:null}).total,null);
assert.equal(parentAffinity(parent,[gp,{...gp2,saddles:null}]).total,null,'Missing win records are not zero wins');
assert.equal(ancestorScenario({...parent,scenarioId:null,factors:[]}),null,'Unknown scenario is hidden');
assert.equal(ancestorScenario({...parent,scenarioId:2}),'Unity Cup');
for(const win of Object.values(careerReference.g1Wins).filter(w=>w.races.length===1)){
  const art=careerReference.g1Artwork[win.races[0]];
  assert.ok(art,`G1 race ${win.races[0]} has an artwork lookup`);
  assert.ok(readFileSync(`public/career/race-${art}.png`).length>0,`G1 artwork ${art} is bundled`);
}
assert.equal(careerDate(34,1),'Classic Year Late May');
assert.equal(careerDate(68,2),'Senior Year Late Oct');
assert.equal(careerDate(74,1),'Late Jan Finale');
assert.equal(careerDate(74,null),'Date unavailable');
assert.equal(statRank(50)?.label,'G');assert.equal(statRank(51)?.label,'G+');
assert.equal(statRank(1149)?.label,'SS');assert.equal(statRank(1150)?.label,'SS+');
assert.equal(statRank(1200)?.label,'SS+');assert.equal(statRank(1201)?.label,'UG');
assert.equal(statRank(1210)?.label,'UG1');assert.equal(statRank(2000)?.label,'US9');
assert.equal(parseCareer({...captured,support_card_list:[{position:6,support_card_id:30028}]})?.supports?.[0].borrowed,true);
const health:Health={ok:true,mode:'desktop',analysisService:true,proxy:{state:'stopped',port:0}};
const paused={...defaultSettings(),collectionEnabled:false};
const trusted={trusted:true,exists:true};
const listening={...health,proxy:{state:'running',port:0,gameRunning:true}};
assert.equal(collectorStatus(listening,true,false,defaultSettings(),trusted),'Game running');
assert.equal(collectorStatus({...listening,proxy:{...listening.proxy,gameConnected:true}},true,false,defaultSettings(),trusted),'Game connected');
assert.equal(collectorStatus({...listening,proxy:{...listening.proxy,gameRunning:false}},true,false,defaultSettings(),trusted),'Waiting for game');
assert.equal(collectorStatus({...listening,proxy:{...listening.proxy,gameRunning:null}},true,false,defaultSettings(),trusted),'Collector ready');
assert.equal(collectorStatus(listening,true,false,defaultSettings(),null),'Certificate needed');
assert.equal(collectorStatus({...health,proxy:{state:'disabled',port:0}},true,false,defaultSettings(),null),'Local viewer');
assert.equal(collectorStatus(health,true,false,paused,null),'Collection paused');
assert.equal(collectorStatus(health,true,true,paused,null),'Reconnecting to collector');
assert.equal(collectorStatus(health,true,false,paused,null),'Collection paused');
assert.equal(collectorStatus(null,true,false,paused,null),'Connecting to collector');
assert.equal(collectorStatus(null,false,true,paused,null),'Local viewer');
console.log('Family spark aggregation, parent–grandparent affinity, G1 artwork, calendar, stat ranks and collector status passed');
const metric=(label:string,value:number,evidence:SkillMetric['evidence']):SkillMetric=>({label,value,unit:'',detail:'',evidence});
const merged=mergeSkillMetrics([metric('Speed stat',40,'simulated'),metric('Vision distance',4,'simulated')],
  [metric('Speed stat · 1',60,'reference'),metric('Vision modifier',4,'reference'),metric('Late target coefficient',.02,'reference')]);
assert.deepEqual(merged.map(m=>m.label),['Speed stat','Vision distance','Late target coefficient']);
assert.equal(merged[0].value,40,'Applied value wins over a reference estimate');
assert.equal(mergeSkillMetrics([metric('Speed stat',40,'simulated'),metric('Speed stat',40,'simulated')],[]).length,2,'Separate applied events are retained');

// Compare actual forms, including evolutions a player already owns the gold for.
{
  const opts=[{id:100,gold:10},{id:101,gold:10},{id:200,gold:20}];
  const checkout=(ids:number[],evolved:number[]=[],cost=300)=>({ids,evolved,cost});
  assert.deepEqual(changedSkills(checkout([10,12]),checkout([12,14],[],260),opts,[]),
    {added:[14],removed:[10],cost:-40});
  assert.deepEqual(changedSkills(checkout([10,12]),checkout([10,12],[100]),opts,[]),
    {added:[100],removed:[10],cost:0});
  assert.deepEqual(changedSkills(checkout([12],[100]),checkout([12],[101]),opts,[10,20]),
    {added:[101],removed:[100],cost:0});
  assert.deepEqual(changedSkills(checkout([12],[100]),checkout([12]),opts,[10]),
    {added:[10],removed:[100],cost:0});
  assert.deepEqual(changedSkills(checkout([12]),checkout([12,20],[200],510),opts,[]),
    {added:[200],removed:[],cost:210});
  assert.deepEqual(changedSkills(checkout([10,12],[101]),checkout([12,10],[101]),opts,[]),
    {added:[],removed:[],cost:0});
  const offers=[
    {key:'corners',steps:[{id:10,offer:{price:243}},{id:11,offer:{price:117}}]},
    {key:'straight',steps:[{id:21,offer:{price:71}},{id:22}]},
    {key:'recover',steps:[{id:30,offer:{price:50}}]}
  ];
  const a=checkout([10],[100],243),b=checkout([11,21,30],[],238);
  const moves=skillExchanges(a,b,opts,[22],offers);
  assert.equal(moves.priced,true);
  assert.deepEqual(moves.lines,[
    {first:11,second:100,delta:-126},{first:21,second:22,delta:71},
    {first:30,second:undefined,delta:50}
  ]);
  assert.deepEqual([moves.changes,moves.incoming,moves.outgoing,moves.cost],[2,1,0,-5]);
  const reverse=skillExchanges(b,a,opts,[22],offers);
  assert.deepEqual(reverse.lines,moves.lines.map(({first,second,delta})=>({first:second,second:first,delta:-delta!})));
  assert.deepEqual(skillExchanges(checkout([]),checkout([],[101]),opts,[10],offers).lines,
    [{first:101,second:10,delta:0}]);
  assert.equal(skillExchanges(a,checkout(b.ids,[],239),opts,[22],offers).priced,false);
  assert.equal(skillExchanges(a,b,opts,[22],offers.slice(0,2)).priced,false);
}

{
  const row=(label:string,team:number,solo:number,cost=500,samples=3650)=>({label,team,solo,cost,samples});
  const team=row('Build A',1000,210);
  assert.equal(balancedAce([]),-1);
  assert.equal(balancedAce([team]),-1);
  assert.equal(balancedAce([team,row('Build B',998,213)]),-1);
  assert.equal(balancedAce([team,row('Build B',998,215)]),1);
  assert.equal(balancedAce([team,row('Build B',999,215),row('Build C',980,226)]),1);
  assert.equal(balancedAce([team,row('Build B',999,212,470)]),1);
  assert.equal(balancedAce([team,row('Build B',1000,220,500,3500)]),-1);
  assert.equal(balancedAce([team,row('Build B',1002,213)]),-1);
  assert.equal(balancedAce([team,row('Build B',1000,210,475)]),-1);
}

{
  const avg:SearchScore={pairs:142,score:-100*2/142,se:2,bounds:[-9.8,6.6],gained:4,lost:6,
    builds:98,contexts:123,pairedBuilds:73,tournamentBuilds:56,activated:130};
  const rating:FieldRank={rank:5,total:50,perSP:1,priced:50,builds:5,better:5,worse:0,edge:'here'};
  assert.equal(impactPercent(rating),92);
  assert.equal(impactText(rating),'Impact 92%');
  assert.equal(impactText(rating,true),'Per SP 100%');
  assert.equal(impactPercent({...rating,rank:8,total:42}),83.3);
  assert.equal(impactPercent({...rating,perSP:4,priced:42},true),92.9);
  assert.equal(impactPercent({...rating,rank:50}),2);
  assert.equal(impactPercent({...rating,rank:1,total:1}),100);
  assert.equal(impactPercent({...rating,perSP:null},true),null);
  assert.equal(impactText({...rating,perSP:null},true),'No SP cost');
  const ranks={1:rating,2:{...rating,rank:3,perSP:6},3:{...rating,rank:1,perSP:null}};
  const items=[{id:4},{id:1},{id:2},{id:3}];
  assert.deepEqual([...items].sort(fieldOrder('field',ranks)).map(c=>c.id),[3,2,1,4]);
  assert.deepEqual([...items].sort(fieldOrder('fieldValue',ranks)).map(c=>c.id),[1,2,4,3]);
  assert.match(fieldSummary(rating),/favored buying in all 5/);
  assert.match(fieldSummary({...rating,better:3,worse:1}),/3 favored buying, 1 favored skipping, 1 too close/);
  assert.match(fieldSummary({...rating,better:0}),/little difference/);
  assert.match(fieldSummary({...rating,builds:1,better:1}),/Only one build/);
  // Older saved Custom jobs carry field utility in their pilot. A pooled
  // time cannot stand in for the two individual gold / evolved estimates.
  const v=(value:number)=>[value,.1,.2,.55,0,0,.08];
  const pilot:SavedPilot=[[1,1,v(.06),[]],[2,22,v(.5),[[2,v(-.01)],[22,v(.08)]]],
    [3,3,v(.06000002),[]],[4,44,v(1),[]],[5,5,[.25],[]],[6,6,v(.25),[]]];
  const offers=[{id:1,evo:null,price:90},{id:2,evo:22,price:250},{id:3,evo:null,price:0},
    {id:4,evo:null,price:20},{id:5,evo:null,price:50},{id:6,evo:null,price:100}];
  const source={1:avg,2:{...avg,evolvedPairs:42},3:avg,4:avg,5:avg};
  const old=savedFieldRanks(pilot,offers,source);
  assert.equal(old.size,4);
  assert.equal(old.get(22)?.rank,1);
  assert.equal(old.get(1)?.rank,2);
  assert.equal(old.get(3)?.rank,2);
  assert.equal(old.get(3)?.perSP,null);
  assert.equal(old.get(1)?.perSP,1);
  assert.equal(old.get(1)?.priced,3);
  assert.equal(old.get(2)?.rank,4);
  assert.equal(old.get(2)?.edge,'other');
  assert.match(fieldSummary(old.get(2)!),/saved skill scores/);
  assert.equal(savedFieldRanks(pilot,offers,{...source,1:{...avg,fieldRank:rating}}).size,0);
  assert.equal(savedFieldRanks(pilot,offers,{...source,2:{...avg,forms:{22:{...avg,fieldRank:rating}}}}).size,0);
  assert.equal(savedFieldRanks(undefined,offers,source).size,0);
  assert.equal(source[1].fieldRank,undefined);
  const picks=[{ids:[1,2],evolved:[22]},{ids:[2],evolved:[]},{ids:[1],evolved:[]}];
  assert.deepEqual(buildUsage(picks,offers[1],22),{hits:1,total:3});
  assert.deepEqual(buildUsage(picks,offers[1],2),{hits:1,total:3});
  assert.deepEqual(buildUsage(picks,offers[0],1),{hits:2,total:3});
  assert.equal(buildUsage([],offers[0],1),undefined);
  const split={...avg,forms:{1:{...avg,score:-.015,activated:0},2:{...avg,score:.012,activated:120}}};
  assert.equal(formScore(split,1,3),undefined);
  assert.equal(formScore({...avg,evolvedPairs:34},1,1),undefined);
  assert.equal(formScore({...avg,evolvedPairs:34},1,101),undefined);
  assert.equal(formScore(avg,1,101),undefined);
  assert.equal(formScore(split,1,1)?.score,-.015);
  assert.equal(buildAverages({1:split},{ids:[1],evolved:[2]},[{id:2,gold:1}])?.[1].score,.012);
  assert.equal(hasImpact(avg,true,0),true);
  assert.equal(hasImpact({...avg,score:0},true,0),false);
  assert.equal(hasImpact({...avg,score:0},true,1),true);
  assert.equal(hasImpact({...avg,score:0},false,0),true);
  assert.equal(perHundred(split.forms[1],'ms',150),-10);
  assert.equal(perHundred(avg,'pp',0),undefined);
  const heal={...avg,activated:0,traffic:true,opportunity:.5};
  assert.deepEqual(activeRate(heal,true),{rate:.5,estimated:true});
  assert.deepEqual(activeRate(heal,false),{rate:0,estimated:false});
  const panel={short:4,n:20,amounts:[{hp:5.5,covered:3,useful:.6},{hp:1.5,covered:2,useful:.25}]};
  assert.equal(recoveryValue(panel,5.5,.5)?.pp,7.5);
  assert.equal(recoveryValue(panel,1.5,.5)?.usefulHP,.125);
  assert.equal(recoveryValue(panel,3,.5),undefined);
  const gold=recoveryValue(panel,5.5,.5)!,white=recoveryValue(panel,1.5,.5)!;
  assert.match(recoveryUpgrade(white,gold,153,'White')!,/153 SP.*1 more gap.*2.50 pp/);
  assert.equal(recoveryUpgrade(white,{...gold,n:12},153,'White'),undefined);
  assert.equal(recoveryValue(undefined,5.5,.5),undefined);
  const positive={...avg,score:1.4};
  const checked={score:0.045,se:0.1,pairs:2222};
  assert.equal(impactLabel(avg,'pp'),'≈ -1.4 pp');
  assert.equal(impactLabel(checked,'pp'),'≈ +0.04 pp');
  assert.equal(impactLabel({...checked,score:-0.0007},'ms'),'≈ -0.7 ms');
  assert.equal(uncertain({...avg,bounds:[-3,0]}),true);
  assert.equal(uncertain({...avg,bounds:[-3,-0.1]}),false);
  assert.equal(otherForm({...avg,evolvedPairs:0},true),true);
  assert.equal(otherForm({...avg,evolvedPairs:142},false),true);
  assert.equal(otherForm({...avg,evolvedPairs:93},true),false);
  assert.equal(otherForm(undefined,true),false);
  const inventory={1:{...avg,evolvedPairs:142},2:{...avg,evolvedPairs:0},3:avg};
  const options=[{gold:1,id:100},{gold:1,id:101},{gold:2,id:201}];
  const build={ids:[1,2,3,4],evolved:[101,201]};
  assert.deepEqual(buildAverages(inventory,build,options),{1:inventory[1],3:avg});
  assert.deepEqual(buildAverages(inventory,{...build,evolved:[]},options),{2:inventory[2],3:avg});
  assert.equal(buildAverages(undefined,build,options),undefined);
  assert.deepEqual(impactQuestions([4],{1:avg,4:positive}),[]);
  const questions=impactQuestions([3,1,2,4],{1:avg,2:positive,4:positive},
    {1:checked,2:{...checked,score:-0.2},3:{...checked,score:-0.9},4:checked});
  assert.deepEqual(questions.map(q=>q.id),[1,3,2]);
  assert.equal(questions[0].average,avg);
  assert.equal(questions[0].checked,checked);
  assert.equal(questions[1].average,undefined);
}
