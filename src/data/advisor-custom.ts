import type {ReferenceData} from './reference';
import {baseSkill,installedCareer,nativeOffers} from './installed-master';
import {skillCost} from './skill-cost';
import {blankUma,type UmaBuild} from '../sandbox/model';
import {buildAptitudes,type UmaAptitudes} from '../sandbox/aptitudes';
import {nativeUnique,ownInherited,withOwnUnique} from '../sandbox/editor';
import {descriptions} from './advisor-reference.json';
export {nativeOffers};

// Only untouched defaults follow a change of outfit or potential. A manual
// prerequisite under a default gold is restored with its own discount.
export type Offer={id:number;hint:number;white:number;automatic?:boolean;prior?:number};
export type SandboxRunner={
  uma:UmaBuild&{aptitudes:UmaAptitudes};
  strategy:number;budget:number;fast:boolean;rank:number;offers:Offer[];completed:number[];
};
type Tier={group:number;order:number;cost:number|null;rarity:number};
const prices=installedCareer.skills as Record<number,Tier>;
export const tier=(id:number)=>prices[baseSkill(id)];
export const milestone=(id:number)=>(descriptions as Record<number,string>)[id]??'';
export const isManual=(id:number)=>!!milestone(id)&&!/^(Attain at least |Obtain at least |Obtain the skill )/.test(milestone(id));
export function customRunner(ref:ReferenceData,imported?:UmaBuild):SandboxRunner{
  const build=withOwnUnique(imported??blankUma(),ref);
  const aptitudes=buildAptitudes(build);
  const grades=[aptitudes.front,aptitudes.pace,aptitudes.late,aptitudes.end];
  const strategy=grades.indexOf(grades.reduce((a,b)=>'SABCDEFG'.indexOf(a)<='SABCDEFG'.indexOf(b)?a:b))+1;
  const uma={...build,aptitudes};
  if(!imported&&uma.skills.length)uma.skills[0].level=5;
  const d:SandboxRunner={uma,strategy,budget:imported?0:3200,fast:false,rank:5,offers:[],completed:[]};
  if(!imported)offerOutfit(d,ref);
  return d;
}
export function available(id:number,ref:ReferenceData){
  const row=prices[id];
  return !!row&&row.order>0&&!!row.cost&&[1,2].includes(row.rarity)
    &&!!ref.metadata.skills[id]&&(!ref.engineSkillIds||ref.engineSkillIds.has(String(id)))
    &&skillCost(id).cost!==null;
}
export function addOffer(d:SandboxRunner,id:number,automatic=false){
  const row=tier(id);
  if(!row||d.uma.skills.some(s=>tier(s.id)?.group===row.group&&tier(s.id).order>=row.order))return;
  const old=d.offers.find(o=>tier(o.id).group===row.group);
  if(old&&tier(old.id).order>=row.order)return;
  const gold=row.rarity===2;
  const offer:Offer={id,hint:gold?0:old?.hint??0,white:gold?old?.hint??0:0};
  if(automatic){
    offer.automatic=true;
    if(old&&!old.automatic)offer.prior=old.id;
  }
  d.offers=[offer,...d.offers.filter(o=>o!==old)];
}
export function offerOutfit(d:SandboxRunner,ref:ReferenceData){
  for(const id of nativeOffers(d.uma.cardId,d.rank))if(available(id,ref))addOffer(d,id,true);
}
export function manualOffer(o:Offer,id:number){
  if(o.id===id){
    delete o.automatic;delete o.prior;
  }else if(o.automatic)o.prior=id;
}
function clearDefaults(d:SandboxRunner){
  d.offers=d.offers.flatMap(o=>{
    if(!o.automatic)return [o];
    if(!o.prior||d.uma.skills.some(s=>tier(s.id)?.group===tier(o.id).group&&tier(s.id).order>=tier(o.prior!).order))return [];
    return [{id:o.prior,hint:tier(o.id).rarity===2?o.white:o.hint,white:0}];
  });
}
export function changePotential(d:SandboxRunner,rank:number,ref:ReferenceData){
  if(d.rank===rank)return;
  clearDefaults(d);
  d.rank=rank;
  offerOutfit(d,ref);
}
export function learn(d:SandboxRunner,id:number){
  const row=tier(id);
  d.uma.skills=[...d.uma.skills.filter(s=>tier(s.id)?.group!==row.group),{id,level:1}];
  d.offers=d.offers.filter(o=>tier(o.id).group!==row.group||tier(o.id).order>row.order);
}
export const hintDiscount=[0,10,20,30,35,40];
export function offerPrice(id:number,hint:number,fast:boolean){
  return Math.floor((tier(id).cost??0)*(100-hintDiscount[hint]-(fast?10:0))/100);
}
export function priceSteps(d:SandboxRunner,o:Offer){
  const group=tier(o.id).group;
  const learned=d.uma.skills.find(s=>tier(s.id)?.group===group);
  const floor=learned?tier(learned.id).order:0;
  return skillCost(o.id).steps.filter(i=>tier(i).order>floor).sort((a,b)=>tier(a).order-tier(b).order).map(id=>{
    const row=tier(id);
    const white=row.rarity===1&&tier(o.id).rarity===2;
    return {id,white,price:offerPrice(id,white?o.white:o.hint,d.fast)};
  });
}
/** Removing the top upgrade preserves its available prerequisites and their discount. */
export function removeOffer(d:SandboxRunner,id:number){
  const offer=d.offers.find(o=>o.id===id);
  if(!offer)return;
  const prior=priceSteps(d,offer).at(-2);
  if(prior){
    manualOffer(offer,id);
    offer.id=prior.id;
    if(prior.white)offer.hint=offer.white;
    offer.white=0;
  }else d.offers=d.offers.filter(o=>o!==offer);
}
export function rebuild(d:SandboxRunner,ref:ReferenceData){
  const paid=d.uma.skills.map(s=>baseSkill(s.id)).filter(i=>available(i,ref));
  d.uma.skills=d.uma.skills.filter(s=>!paid.includes(baseSkill(s.id)));
  for(const id of paid){
    addOffer(d,id);
    const offer=d.offers.find(o=>tier(o.id).group===tier(id).group)!;
    manualOffer(offer,id);
    d.budget+=priceSteps(d,{...offer,id,hint:tier(id).rarity===1&&tier(offer.id).rarity===2?offer.white:offer.hint})
      .reduce((n,s)=>n+s.price,0);
  }
}
export function changeOutfit(d:SandboxRunner,cardId:number,ref:ReferenceData,seed=true){
  if(cardId===d.uma.cardId)return;
  clearDefaults(d);
  const base=customRunner(ref,{...d.uma,cardId,charaId:Math.floor(cardId/100),aptitudes:undefined});
  const own=ownInherited(cardId);
  const old=d.uma.skills.find(s=>nativeUnique(ref.metadata.skills[s.id]));
  const unique=base.uma.skills.find(s=>nativeUnique(ref.metadata.skills[s.id]));
  if(old&&unique)unique.level=old.level;
  d.uma=base.uma;
  d.strategy=base.strategy;
  d.completed=[];
  d.offers=d.offers.filter(o=>!own.includes(o.id));
  if(seed)offerOutfit(d,ref);
}
export function learned(d:SandboxRunner,ref:ReferenceData){
  return d.uma.skills.filter(s=>!nativeUnique(ref.metadata.skills[s.id]));
}

// Keep manual work when the workspace changes or a new career takes focus.
// No screenshots or runner drafts are written to storage.
export const advisorSession:{
  source?:'custom'|'career';revision?:string;draft?:SandboxRunner;runner?:SandboxRunner;
  career?:{key:string;ids:number[];locked:number[];excluded:number[];keepGold:number[];allies:string[];
    acePreferences:(number|null|undefined)[];edits:{stats?:Record<string,number>;budget?:number;fast?:boolean;
      fans?:number;strategy?:number;aptitudes?:Record<string,string>}};
}={};
