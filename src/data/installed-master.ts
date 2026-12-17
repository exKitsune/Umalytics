import original from './career-reference.json';
import {offers} from './advisor-reference.json';
import updates from './grandmasters.json';
const bundled=structuredClone(original);
for (const [key,rows] of Object.entries(updates.career)){
  if(key in bundled)Object.assign(bundled[key as keyof typeof bundled] as object,rows);
}
export interface Evolution {card:number;rank:number;gold:number;groups:number[][]}
const rules:Record<string,Evolution>={...updates.career.evolutions};
export const evolutionFor=(id:number):Evolution|undefined=>rules[id];
export const baseSkill=(id:number)=>rules[id]?.gold??id;
export const fitsOutfit=(id:number,card:number|null)=>!rules[id]||card===null||rules[id].card===card;

/** Shared live career maps; readers retaining a map keep seeing fresh entries. */
export const installedCareer=structuredClone(bundled);
export let installedMasterRevision='';
type Unlocks=Record<number,number[][]>;
let installedUnlocks:Unlocks={};
let availability:Record<number,number>=updates.career.outfitAvailability;
export const outfitAvailableFrom=(card:number)=>availability[card];
export function nativeOffers(card:number,rank=5){
  return (installedUnlocks[card]??(offers as Unlocks)[card]??[])
    .filter(([,level])=>level<=rank).map(([id])=>id);
}
export function installMasterCareer(value:unknown):void {
  const incoming=value as typeof bundled|undefined;
  const valid=incoming?.schema===2&&!!incoming.source?.sha256;
  const revision=valid?incoming!.source.sha256:'';
  if(revision===installedMasterRevision)return;
  availability={...updates.career.outfitAvailability,...(valid?(value as {outfitAvailability?:Record<number,number>}).outfitAvailability:{})};
  installedUnlocks=valid?(value as {outfitSkills?:Unlocks}).outfitSkills??{}:{};
  for(const key of Object.keys(rules))delete rules[key];
  Object.assign(rules,updates.career.evolutions,valid?(value as {evolutions?:Record<string,Evolution>}).evolutions:{});
  const data=structuredClone(bundled);
  if(valid)for(const key of Object.keys(data) as (keyof typeof bundled)[]){
    const extra=incoming![key];if(!extra)continue;
    if(Array.isArray(extra))Object.assign(data,{[key]:extra});
    else if(typeof extra==='object'&&typeof data[key]==='object')Object.assign(data[key]!,extra);
  }
  for(const key of Object.keys(installedCareer) as (keyof typeof bundled)[]){
    const incoming=data[key],target=installedCareer[key];
    if(Array.isArray(target)&&Array.isArray(incoming))target.splice(0,target.length,...incoming as never[]);
    else if(target&&incoming&&typeof target==='object'&&typeof incoming==='object'){
      for(const name of Object.keys(target))delete (target as Record<string,unknown>)[name];
      Object.assign(target,incoming);
    }
  }
  installedMasterRevision=revision;
}
