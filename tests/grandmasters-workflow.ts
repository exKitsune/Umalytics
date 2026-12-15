import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {skillCandidates,reviewSkillCandidates} from '../src/ocr/recognition';
import {skillCost,totalSkillCost} from '../src/data/skill-cost';
import {equipSkill,withOwnUnique} from '../src/sandbox/editor';
import {effectValue} from '../src/data/effect-value';
import {canUseSavedTeams,needsOpponentUpdate} from '../src/data/advisor-download';
import {parseRoute,routeHash} from '../src/sandbox/navigation';
import type {ReferenceData} from '../src/data/reference';
import type {UmaBuild} from '../src/sandbox/model';
import type {Runner} from '../src/data/types';
import gm from '../src/data/grandmasters.json';

const metadata=JSON.parse(readFileSync('public/data/metadata.json','utf8'));
Object.assign(metadata.skills,gm.skills);
const icons=JSON.parse(readFileSync('src/data/ui-icons.json','utf8'));
for(const skill of Object.values(gm.skills)){
  assert.ok(icons['skill-'+skill.iconId]?.startsWith('data:image/png;base64,'), 'Missing skill icon '+skill.iconId);
}
Object.assign(metadata.skillNames,gm.skillNames);
const ref={metadata} as ReferenceData;
const evolution=Object.entries(gm.career.evolutions);
assert.equal(evolution.length,236);
for(const [key,{gold,card}] of evolution){
  const id=Number(key);
  const wrong=card===100101?100201:100101;
  const draft={cardId:card,skills:[{id:gold,level:1}]} as UmaBuild;
  const equipped=equipSkill(draft,id,ref);
  assert.ok(equipped.skills.some(s=>s.id===id));
  assert.ok(!equipped.skills.some(s=>s.id===gold));
  assert.ok(!equipSkill({...draft,cardId:wrong},id,ref).skills.some(s=>s.id===id));
  assert.ok(!withOwnUnique({...equipped,cardId:wrong},ref).skills.some(s=>s.id===id));
  assert.ok(equipSkill(equipped,gold,ref).skills.some(s=>s.id===gold));
  assert.notEqual(skillCost(id).cost,null);
  assert.deepEqual(skillCost(id),skillCost(gold));
  assert.equal(totalSkillCost([{id,level:1},{id:gold,level:1}]).total,skillCost(id).cost);
  for(const candidate of [skillCandidates,reviewSkillCandidates]){
    assert.ok(candidate(metadata.skills[key].name,ref,card).some(s=>s.id===id));
    assert.ok(!candidate(metadata.skills[key].name,ref,wrong).some(s=>s.id===id));
  }
}
const runner=(id:number,other=0)=>({skills:[{id,level:1},...Array.from({length:other},(_,i)=>({id:200000+i,level:1}))]}) as Runner;
for(const id of [210261,210262,210271,210272,210281,210282]){
  const e=metadata.skills[id].branches[0].effects[0];
  for(const n of [0,1,19,20,21,40])assert.equal(effectValue(runner(id,n),id,e),e.rawValue/10000*(1+Math.min(n,20)/100));
  assert.equal(effectValue(runner(200012),id,e),null);
}
for(const id of [100571,900571]){
  const e=metadata.skills[id].branches[0].effects[0];
  assert.equal(effectValue(runner(id),id,e),null);
  assert.equal(effectValue(runner(id),id,e,{leaderGap:19.999}),e.rawValue/10000);
  assert.equal(effectValue(runner(id),id,e,{leaderGap:20}),e.rawValue/10000+.1);
}
assert.equal(routeHash(parseRoute('#advisor')),'#advisor');
const checkedAt='2026-12-12T16:30:00.000000+00:00';
const yesterday=Date.parse(checkedAt);
const today=yesterday+24*60*60*1000;
const downloaded={complete:true,retrieved:checkedAt};
assert.ok(needsOpponentUpdate(undefined,today));
assert.ok(canUseSavedTeams({...downloaded,event:'cm22'},'cm22'));
assert.ok(!canUseSavedTeams({...downloaded,event:'cm22'},'cm23'));
assert.ok(!canUseSavedTeams({...downloaded,event:'cm22',local:true},'cm22'));
assert.ok(!canUseSavedTeams(undefined,'cm22'));
assert.ok(!needsOpponentUpdate(downloaded,today-1));
assert.ok(needsOpponentUpdate(downloaded,today));
assert.ok(needsOpponentUpdate({...downloaded,complete:false},yesterday));
assert.ok(!needsOpponentUpdate({...downloaded,checkedAt:new Date(today).toISOString()},today));
assert.ok(needsOpponentUpdate({...downloaded,checkedAt:'bad date'},today));
assert.ok(needsOpponentUpdate(downloaded,yesterday-1));
assert.ok(!needsOpponentUpdate({complete:false,local:true},today));
console.log('236 evolution families, OCR, SP, scaling boundaries, Advisor route and download policy passed.');
