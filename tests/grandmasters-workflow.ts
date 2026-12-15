import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {skillCandidates,reviewSkillCandidates} from '../src/ocr/recognition';
import {skillCost,totalSkillCost} from '../src/data/skill-cost';
import {equipSkill,withOwnUnique} from '../src/sandbox/editor';
import {effectValue} from '../src/data/effect-value';
import {canUseSavedTeams,needsOpponentUpdate} from '../src/data/advisor-download';
import {catalogFamilies,skillFamilies,shopView,type ShopStatus,selectTier,selectForm,evolutionAction,buildForms,tierAction,shopBudget,raceFitFirst,type Choice} from '../src/data/advisor-shop';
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
// Higher tiers often precede their prerequisites in the game's display order.
const offer=(id:number,price:number,display:number):Choice=>({
  id,group:Math.floor(id/10),display,base:price,price,hint:1,gold:[200014,200371].includes(id),
  native:false,recorded:false,evo:null,conflict:null
});
const single=offer(200012,81,2),double=offer(200011,180,1),gold=offer(200014,310,9);
const white=offer(200372,170,7),gale=offer(200371,289,3);
const shop=[gale,gold,double,single,white];
assert.deepEqual(catalogFamilies(shop,[gale,single,double]),[[gale,white],[gold,double,single]]);
const families=skillFamilies([110041],shop);
const steps=(family:typeof families[number])=>family.steps.map(s=>s.id);
const displayOrder=(a:Choice,b:Choice)=>a.display-b.display;
const fullBudget=shopBudget(shop,[],500,[],[]);
const visible=(q:string,status:ShopStatus='affordable',budget=fullBudget)=>
  shopView(families,ref,q,'all',status,budget,displayOrder).visible.map(steps);
assert.deepEqual(visible(''),[[200014,200011,200012],[200371,200372]]);
assert.deepEqual(visible('Rushing Gale'),[[200371,200372]]);
assert.deepEqual(visible('Straightaway Acceleration'),[[200371,200372]]);
assert.deepEqual(visible('','selected',shopBudget(shop,[double],320,[],[])),[[200014,200011,200012]]);
assert.deepEqual(visible('','learned'),[[110041]]);
assert.deepEqual(skillFamilies([single.id],[gold,double]).map(steps),[[200014,200011,200012]]);
assert.equal(skillFamilies([single.id],[double])[0].steps[1].offer,undefined);
assert.deepEqual(selectTier(shop,[white.id,single.id],gold),[white.id,gold.id]);
assert.deepEqual(selectTier(shop,[white.id,gold.id],single),[white.id,single.id]);
assert.deepEqual(selectTier(shop,[white.id,single.id],single),[white.id]);
assert.deepEqual(tierAction(gale,white),{label:'Upgrade',cost:119});
assert.deepEqual(tierAction(single,gold),{label:'Downgrade',cost:-229});
assert.deepEqual([gold,double,single].map(c=>tierAction(c,gold).label),['Remove','Downgrade','Downgrade']);
assert.deepEqual([gold,double,single].map(c=>tierAction(c,double).label),['Upgrade','Remove','Downgrade']);
assert.deepEqual(tierAction(single,undefined),{label:'Buy',cost:81});
// Compare each choice with the remaining SP after crediting the selected
// tier. Neither a refund nor removing the current tier counts as a purchase.
const tight=shopBudget(shop,[white,single],119,[],[]);
assert.deepEqual([...tight.affordable],[gale.id,double.id]);
assert.equal(tight.actions.get(gale.id)?.shortfall,0);
assert.equal(tight.actions.get(gold.id)?.shortfall,110);
assert.equal(tight.actions.get(gold.id)?.canPick,false);
assert.equal(tight.actions.get(single.id)?.canPick,true);
assert.deepEqual(visible('','affordable',tight),[[200014,200011,200012],[200371,200372]]);
const spent=shopBudget(shop,[gold,gale],0,[],[]);
assert.equal(spent.affordable.size,0);
assert.equal(spent.actions.get(double.id)?.canPick,true);
assert.equal(spent.actions.get(white.id)?.shortfall,0);
const restricted=shopBudget(shop,[white,single],500,[single.id],[gale.id]);
assert.equal(restricted.affordable.size,0);
assert.equal(restricted.actions.get(single.id)?.canPick,false);
assert.equal(restricted.actions.get(gold.id)?.canPick,false);
assert.equal(restricted.actions.get(gale.id)?.canPick,false);
const mixedShop=[{...gale,conflict:'Unsupported'},{...white,conflict:'Distance'},single];
const limited=shopBudget(mixedShop,[],300,[],[]);
assert.deepEqual([...limited.affordable],[white.id,single.id]);
assert.equal(limited.fitsRace,1);
assert.equal(limited.actions.get(gale.id)?.canPick,false);
// The 119 SP gold upgrade costs less than a new 180 SP double circle.
const upgradeBudget=shopBudget(shop,[white],180,[],[]);
assert.deepEqual([double,gale,single].sort(raceFitFirst((a,b)=>a.price-b.price,upgradeBudget)),[single,gale,double]);
const mixed=skillFamilies([],mixedShop);
assert.deepEqual(shopView(mixed,ref,'','all','affordable',limited,
  raceFitFirst((a,b)=>b.price-a.price)).visible.map(steps),[[single.id],[gale.id,white.id]]);
assert.deepEqual(shopView(mixed,ref,'','fits','affordable',limited,displayOrder).visible.map(steps),[[single.id]]);
const rulesView=shopView(families,ref,'','all','locked',restricted,displayOrder);
assert.deepEqual(rulesView.visible.map(steps),[[gold.id,double.id,single.id]]);
assert.deepEqual(rulesView.counts,{any:6,affordable:0,selected:2,learned:1,locked:1,excluded:1});
assert.deepEqual(visible('','excluded',restricted),[[gale.id,white.id]]);
const purchases=skillFamilies([110041],[{...gale,recorded:true},white,single]);
const original=shopView(purchases,ref,'Straightaway Acceleration','recorded','affordable',tight,displayOrder);
assert.deepEqual(original.visible.map(steps),[[gale.id,white.id]]);
assert.equal(original.counts.any,1);
assert.equal(original.counts.selected,0);
assert.equal(shopView(purchases,ref,'','recorded','selected',tight,displayOrder).visible.length,0);
assert.equal(shopBudget([gale,white],[white],118,[],[]).actions.get(gale.id)?.shortfall,1);
assert.equal(shopBudget([white],[],0,[],[]).affordable.size,0);
const queen={id:100402211,gold:200681,requiredRank:5,rank:5,requirements:[],
  met:false,afterPurchase:true,active:false,owned:false};
const maven={...offer(queen.gold,320,1),gold:true,evo:queen.id},plan=offer(200682,160,2);
const mile=[plan,maven];
const chain=skillFamilies([],mile,[queen]);
assert.equal(chain[0].evolution,queen);
// Show evolution paths even for the wrong distance, without claiming they fit.
const mismatched=[single,{...maven,conflict:'Distance'}];
const room=shopBudget(mismatched,[],400,[],[]);
assert.equal(room.fitsRace,1);
assert.equal(room.otherEvolutions,1);
assert.equal(shopView(skillFamilies([],mismatched,[queen]),ref,'','fits','affordable',room,displayOrder).counts.affordable,2);
assert.equal(shopView(chain,ref,'queen of the stage','fits','any',shopBudget(mile,[],0,[],[]),displayOrder).visible.length,1);
assert.equal(skillFamilies([queen.gold],[],[queen])[0].evolution,queen);
assert.equal(skillFamilies([queen.id],[],[queen])[0].evolution,undefined);
const wallet=shopBudget(mile,[plan],160,[],[]);
assert.equal(evolutionAction(queen,maven,wallet).cost,160);
assert.equal(evolutionAction(queen,maven,wallet).canPick,true);
for(const afterPurchase of [false,null]){
  assert.equal(evolutionAction({...queen,afterPurchase},maven,wallet).canPick,false);
}
assert.equal(evolutionAction(queen,maven,shopBudget(mile,[],319,[],[])).canPick,false);
assert.equal(evolutionAction(queen,maven,shopBudget(mile,[],500,[],[maven.id])).canPick,false);
assert.deepEqual(selectForm(mile,[plan.id],[queen.id],queen,true),{selection:[maven.id],forms:[]});
assert.deepEqual(selectForm(mile,[maven.id],[],queen,false),{selection:[maven.id],forms:[queen.id]});
const heldQueen={...queen,owned:true,met:true};
const fullySpent=shopBudget(mile,[maven],0,[],[]);
assert.equal(evolutionAction(heldQueen,maven,fullySpent).cost,0);
assert.equal(evolutionAction(heldQueen,maven,fullySpent).canPick,true);
assert.equal(evolutionAction(heldQueen,undefined,fullySpent).canPick,true);
assert.equal(evolutionAction({...heldQueen,active:true},undefined,fullySpent).canPick,false);
assert.deepEqual(selectForm([],[],[queen.id],heldQueen,true),{selection:[],forms:[]});
assert.equal(evolutionAction({...heldQueen,active:true},maven,fullySpent).cost,320);
assert.deepEqual(buildForms([queen],[],[maven.id],[queen.id],[queen.id]),[]);
assert.deepEqual(buildForms([queen],[maven.id],[],[],[]),[queen.id]);
assert.deepEqual(buildForms([queen],[],[plan.id],[],[]),[]);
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
console.log('Shop upgrades, 236 evolution families, OCR, SP, scaling boundaries, Advisor route and download policy passed.');
