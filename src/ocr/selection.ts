import type {ReferenceData} from '../data/reference';
import {catalog} from '../data/catalog';
import {skillCost} from '../data/skill-cost';
import {addOffer,available,hintDiscount,manualOffer,offerPrice,priceSteps,tier,type SandboxRunner} from '../data/advisor-custom';
import {normalizeText,similarity,skillCandidates,reviewSkillCandidates,type SkillChoice} from './recognition';

export interface OfferReading {
  text:string;price?:number;level?:number;discount?:number;badge:boolean;
}
export interface SelectionReading {
  image:number;points?:number;obtained:string[];rows:OfferReading[];
}
export interface ReviewOffer {
  id?:number;text:string;hint?:number;price?:number;sources:number[];include:boolean;
  choices:SkillChoice[];hintConflict?:boolean;query?:string;
}
export interface ShopReview {
  points?:number;totals:number[];rows:ReviewOffer[];outfit?:number;
}

function purchase(id:number,ref:ReferenceData){
  return (ref.metadata.skills[id]?.rarity??9)<=2&&available(id,ref);
}
export function alternatives(query:string,ref:ReferenceData){
  return reviewSkillCandidates(query,ref,null).filter(c=>purchase(c.id,ref));
}

// An upgrade can show either the final step only or a combined price.
// Only infer a missing hint when all possible interpretations agree.
function possiblePrices(id:number,hint:number,fast:boolean){
  const steps=skillCost(id).steps.sort((a,b)=>tier(b).order-tier(a).order);
  const values=new Set<number>();
  for(let white=0;white<6;white++){
    let sum=0;
    for(const k of steps){
      sum+=offerPrice(k,tier(id).rarity===2&&tier(k).rarity===1?white:hint,fast);
      values.add(sum);
    }
  }
  return values;
}

function interpret(raw:OfferReading,image:number,ref:ReferenceData,fast:boolean):ReviewOffer{
  const {price,level,text,badge,discount}=raw;
  const percent=hintDiscount.indexOf(discount??-1);
  const fromBadge=level!=null&&Number.isInteger(level)&&level>0&&level<=5?level:undefined;
  let hint=badge?fromBadge??(percent>0?percent:undefined):0;
  const query=text.replace(/\s+[OoQ0©◯○◎®=]+$/u,'').trim();
  // OCR sees the ring markers as O, Q, copyright signs, or nothing.
  const candidates=skillCandidates(query,ref,null).filter(c=>purchase(c.id,ref));
  const choices=candidates.map(c=>{
    const name=c.name.replace(/\s*[◎○]$/u,'');
    const score=similarity(normalizeText(query),normalizeText(name));
    return {...c,score:Math.max(c.score,score)};
  }).sort((a,b)=>b.score-a.score);
  const close=choices.filter(c=>c.score>=.81&&c.score>choices[0].score-.085);
  const priced=price&&hint!=null?close.filter(c=>possiblePrices(c.id,hint!,fast).has(price)):[];
  const best=priced.length===1?priced[0]:close.length===1?close[0]:undefined;
  if(badge){
    const matches=best&&price?hintDiscount.flatMap((_,i)=>possiblePrices(best.id,i,fast).has(price)?[i]:[]):[];
    if(fromBadge&&percent>0&&fromBadge!==percent){
      const supported=matches.filter(h=>h===fromBadge||h===percent);
      hint=supported.length===1?supported[0]:undefined;
    }else if(hint==null&&matches.length===1&&matches[0]>0)hint=matches[0];
  }
  return {id:best?.id,text,hint,price,sources:[image],include:true,choices};
}

function uniqueOwner(name:string,ref:ReferenceData){
  const matches=new Set<number>();
  const label=normalizeText(name);
  if(label.length<5)return;
  for(const [skill,owners] of Object.entries(catalog.skillOwners)){
    const s=ref.metadata.skills[+skill];
    if(!s||![3,4,5].includes(s.rarity)||!s.name)continue;
    if(similarity(label,normalizeText(s.name))>=.94)for(const card of owners)matches.add(card);
  }
  return matches.size===1?[...matches][0]:undefined;
}

export function mergeSelection(readings:SelectionReading[],ref:ReferenceData,fast:boolean):ShopReview{
  const totals=[...new Set(readings.flatMap(r=>r.points==null?[]:[r.points]))];
  const outfits=new Set(readings.flatMap(r=>r.obtained.map(name=>uniqueOwner(name,ref))).filter(Boolean));
  const rows:ReviewOffer[]=[];
  for(const page of readings)for(const raw of page.rows){
    const offer=interpret(raw,page.image,ref,fast);
    const old=offer.id&&rows.find(r=>r.id===offer.id);
    if(!old){rows.push(offer);continue;}
    old.sources=[...new Set([...old.sources,page.image])];
    if(old.hint!=null&&offer.hint!=null&&old.hint!==offer.hint)old.hintConflict=true;
    old.hint=old.hintConflict?undefined:old.hint??offer.hint;
    old.price??=offer.price;
  }
  return {rows,points:totals.length===1?totals[0]:undefined,totals,outfit:outfits.size===1?[...outfits][0]:undefined};
}

export function selectionReady(review:ShopReview){
  const ids=new Set<number>();
  const hints=new Map<string,number>();
  for(const row of review.rows.filter(r=>r.include)){
    if(!row.id||ids.has(row.id)||row.hint==null||hintDiscount[row.hint]==null)return false;
    const key=tier(row.id).group+'/'+tier(row.id).rarity;
    if(hints.has(key)&&hints.get(key)!==row.hint)return false;
    ids.add(row.id);hints.set(key,row.hint);
  }
  return (ids.size>0||review.points!=null)&&(review.points==null?review.totals.length<=1:
    Number.isInteger(review.points)&&review.points>=0&&review.points<=99999);
}

/** Merge every tier by identity, never by row order. The simulator expects
 * one endpoint per group and a separate hint for each rarity. */
export function applySelection(d:SandboxRunner,review:ShopReview){
  if(review.points!=null)d.budget=review.points;
  const rows=review.rows.filter(r=>r.include&&r.id&&r.hint!=null);
  for(const row of [...rows].reverse())addOffer(d,row.id!);
  const byGroup=new Map(d.offers.map(o=>[tier(o.id).group,o]));
  for(const r of rows){
    const t=tier(r.id!),o=byGroup.get(t.group);
    if(!o)continue;
    manualOffer(o,r.id!);
    if(t.rarity===1&&tier(o.id).rarity===2)o.white=r.hint!;
    else o.hint=r.hint!;
  }
  const issues=new Map<ReviewOffer,string>();
  for(const r of rows){
    const o=byGroup.get(tier(r.id!).group);
    const chain=o?priceSteps(d,o):[];
    const end=chain.findIndex(s=>s.id===r.id);
    if(end<0)issues.set(r,'Already learned');
    else if(r.price!=null){
      const expected=chain.slice(0,end+1).reduce((n,s)=>n+s.price,0);
      if(expected!==r.price)issues.set(r,`Read ${r.price} SP · calculated ${expected} SP`);
    }
  }
  return issues;
}
