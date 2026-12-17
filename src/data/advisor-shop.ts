import {evolutionFor} from './installed-master';
import {tier} from './advisor-custom';
import type {SearchScore} from './advisor-impact';
import {skillName,type ReferenceData} from './reference';

export type Choice={
  extra?:boolean;coverage?:number;fixed?:boolean;award?:number;display:number;native:boolean;
  id:number;group:number;base:number;price:number;hint:number;gold:boolean;
  evo:number|null;recorded:boolean;conflict:string|null;via?:number
};
export type Requirement={description:string;total_count:number;current_count:number;projected_count?:number};
export type Evolution={
  id:number;gold:number;active:boolean;owned:boolean;met:boolean|null;afterPurchase:boolean|null;
  rank:number|null;requiredRank:number;requirements:Requirement[][]
};
export type ShopStep={id:number;offer?:Choice};
export type SkillFamily={key:string;steps:ShopStep[];evolution?:Evolution};

// Shop prices already include every unlearned prerequisite. Keep a single
// endpoint per family, even when going directly from tier three to tier one.
export function selectTier(offers:Choice[],ids:number[],choice:Choice){
  const family=new Set(offers.filter(c=>c.group===choice.group).map(c=>c.id));
  const rest=ids.filter(id=>!family.has(id));
  return ids.includes(choice.id)?rest:[...rest,choice.id];
}

export type SameBoost=[number,number];

// Match the build being viewed, including the tier already owned. Each edit
// preserves a whole checkout. Never overwrite a different purchase in the
// cheaper skill's family, or offer a move that breaks the current rules.
export function cheaperBoost(pairs:SameBoost[]|undefined,offers:Choice[],ids:number[],locked:number[],excluded:number[],remaining:number){
  if(!pairs?.length||!ids.length)return;
  const selected=new Set(ids);
  if(locked.some(id=>!selected.has(id))||excluded.some(id=>selected.has(id)))return;
  const byId=new Map(offers.map(c=>[c.id,c]));
  if(ids.some(id=>!byId.has(id)))return;
  const used=new Set(ids.map(id=>byId.get(id)?.group));
  const picked=ids.map(id=>byId.get(id)!);
  const before=shopBudget(offers,picked,remaining,locked,excluded);
  let best:{from:Choice;to:Choice;saved:number;ids:number[];unlocks:Choice[]}|undefined;
  for(const [a,b] of pairs){
    if(!selected.has(a)||locked.includes(a)||excluded.includes(b))continue;
    const from=byId.get(a),to=byId.get(b);
    if(!from||!to||from.conflict||to.conflict||used.has(to.group)||from.price<=to.price)continue;
    const saved=from.price-to.price;
    if(best&&saved<=best.saved)continue;
    const next=ids.map(id=>id===a?b:id);
    const after=shopBudget(offers,next.map(id=>byId.get(id)!),remaining+saved,locked,excluded);
    // Only count a purchase that was out of reach before this swap.
    // Exclude the traded families and unresolved conditional offers.
    const unlocks=offers.filter(c=>c.group!==from.group&&c.group!==to.group&&!c.conflict&&!c.via&&
      after.affordable.has(c.id)&&!before.affordable.has(c.id));
    if(unlocks.length)best={from,to,saved,ids:next,unlocks};
  }
  return best;
}

// An experiment for My Build, never an additive prediction. Restrict this to
// directly measured speed skills. Leave trigger chains and evolutions to the
// full optimizer. Require an extra purchase the original list could not fund.
export function fundedSwap(offers:Choice[],ids:number[],locked:number[],excluded:number[],remaining:number,
    scores:Record<number,SearchScore>,speed:(id:number)=>boolean){
  if(remaining<0||!ids.length||locked.some(id=>!ids.includes(id))||excluded.some(id=>ids.includes(id)))return;
  const selected=offers.filter(c=>ids.includes(c.id));
  if(selected.length!==ids.length)return;
  const used=new Set(selected.map(c=>c.group));
  const allowed=offers.filter(c=>{
    const s=scores[c.id];
    return !c.conflict&&!c.via&&!c.evo&&!excluded.includes(c.id)&&!locked.includes(c.id)&&
      s?.activated>0&&s.pairs>=30&&!s.traffic&&s.score>1.96*s.se&&speed(c.id);
  });
  const candidates=allowed.filter(c=>!used.has(c.group));
  const additions=candidates.filter(c=>c.price>remaining).sort((a,b)=>scores[b.id].score-scores[a.id].score);
  if(!additions.length)return;
  let best:{from:Choice;to:Choice;extra:Choice;ids:number[];priority:number}|undefined;
  for(const from of allowed){
    if(!ids.includes(from.id))continue;
    const base=scores[from.id].score;
    for(const to of allowed){
      if(to.price>=from.price||used.has(to.group)&&from.group!==to.group)continue;
      const gap=base-scores[to.id].score;
      // Similar average effect is a reason to compare, not proof of equivalence.
      if(Math.abs(gap)>Math.max(.002,.08*base))continue;
      const budget=remaining+from.price-to.price;
      const extra=additions.find(c=>c.group!==to.group&&c.price<=budget);
      if(!extra)continue;
      const priority=scores[extra.id].score-Math.max(0,gap);
      if(priority<=0||best&&best.priority>=priority)continue;
      best={from,to,extra,priority,ids:[...ids.map(i=>i===from.id?to.id:i),extra.id]};
    }
  }
  return best;
}

// An evolution is a choice of form. Only its gold endpoint costs SP.
export function selectForm(offers:Choice[],ids:number[],keepGold:number[],evo:Evolution,evolved:boolean){
  const gold=offers.find(c=>c.id===evo.gold);
  const forms=keepGold.filter(id=>id!==evo.id);
  if(!evolved)forms.push(evo.id);
  return {selection:gold&&!ids.includes(gold.id)?selectTier(offers,ids,gold):ids,
    forms:forms.sort((a,b)=>a-b)};
}

export function evolutionAction(evo:Evolution,gold:Choice|undefined,budget:ShopBudget,excluded:number[]=[]){
  const purchase=gold?budget.actions.get(gold.id):undefined;
  const held=!gold||budget.selected.get(gold.group)?.id===gold.id;
  const active=held&&evo.active;
  const eligible=held?evo.met:evo.afterPurchase;
  const cost=active?gold?.price??0:held?0:purchase?.cost??0;
  const shortfall=held?0:purchase?.shortfall??0;
  const canPick=eligible===true&&((held&&!active)||!!purchase?.canPick);
  const label=active?(canPick?'Remove':'Selected')
    :eligible===null?'Unknown eligibility'
    :shortfall?shortfall+' SP short'
    :gold&&excluded.includes(gold.id)?'Excluded'
    :!eligible?'Requirements unmet'
    :!canPick?'Unavailable'
    :held||purchase?.label==='Upgrade'?'Upgrade':'Buy';
  return {active,canPick,cost,label};
}

// The game lists upgrades above their prerequisites. Prefer the actual
// tier over display order or discounted price, including for learned rows.
function highestFirst(a:{id:number},b:{id:number}){
  const left=tier(a.id),right=tier(b.id);
  return left&&right?right.order-left.order||Number(!!evolutionFor(b.id))-Number(!!evolutionFor(a.id)):0;
}

export function tierAction(c:Choice,selected:Choice|undefined){
  if(!selected)return {label:'Buy',cost:c.price};
  if(selected.id===c.id)return {label:'Remove',cost:-selected.price};
  const lower=(highestFirst(c,selected)||selected.price-c.price)>0;
  return {label:lower?'Downgrade':'Upgrade',cost:c.price-selected.price};
}

// The shop, the SP meter and the click handlers must agree on the cost of
// each action. A downgrade or removal is never a new spending opportunity.
export function shopBudget(offers:Choice[],picked:Choice[],remaining:number,locked:number[],excluded:number[]){
  const selected=new Map(picked.map(c=>[c.group,c]));
  const fixedGroups=new Set(picked.filter(c=>locked.includes(c.id)).map(c=>c.group));
  const banned=new Set(excluded);
  const affordable=new Set<number>();
  const actions=new Map<number,ReturnType<typeof tierAction>&{shortfall:number;canPick:boolean}>();
  let fitsRace=0,otherEvolutions=0;
  for(const c of offers){
    const action=tierAction(c,selected.get(c.group));
    const purchase=action.label==='Buy'||action.label==='Upgrade';
    const shortfall=purchase?Math.max(0,action.cost-remaining):0;
    const canPick=!shortfall&&!fixedGroups.has(c.group)&&!banned.has(c.id)&&c.conflict!=='Unsupported';
    actions.set(c.id,{...action,shortfall,canPick});
    if(canPick&&purchase){
      affordable.add(c.id);
      if(!c.conflict)fitsRace++;
      else if(c.evo)otherEvolutions++;
    }
  }
  return {selected,fixedGroups,banned,actions,affordable,fitsRace,otherEvolutions};
}

export type ShopBudget=ReturnType<typeof shopBudget>;

// Copy forms for the purchased or learned golds in a saved build. Leave
// preferences on unrelated offers alone.
export function buildForms(options:Evolution[],owned:number[],ids:number[],evolved:number[],keepGold:number[]){
  const forms=new Set(keepGold);
  for(const e of options){
    if(!owned.includes(e.gold)&&!ids.includes(e.gold))continue;
    if(evolved.includes(e.id))forms.delete(e.id);
    else forms.add(e.id);
  }
  return [...forms].sort((a,b)=>a-b);
}

/** Preserve search relevance while keeping a catalog family on one page. */
export function catalogFamilies<T extends {id:number}>(catalog:T[],matches:{id:number}[]){
  const groups=new Map<number,T[]>();
  for(const {id} of matches){
    const row=tier(id);
    if(row&&!groups.has(row.group))groups.set(row.group,[]);
  }
  for(const skill of catalog)groups.get(tier(skill.id)?.group)?.push(skill);
  return [...groups.values()].map(steps=>steps.sort(highestFirst));
}

export function skillFamilies(owned:number[],offers:Choice[],options:Evolution[]=[]):SkillFamily[]{
  const groups=new Map<string,SkillFamily>();
  function add(key:string,step:ShopStep){
    const family=groups.get(key)??{key,steps:[]};
    family.steps.push(step);
    groups.set(key,family);
  }
  for(const id of new Set(owned)){
    const group=tier(id)?.group;
    add(group?'group-'+group:'skill-'+id,{id});
  }
  for(const offer of offers)add('group-'+offer.group,{id:offer.id,offer});
  for(const family of groups.values()){
    family.evolution=options.find(e=>family.steps.some(s=>s.id===e.gold));
    family.steps.sort((a,b)=>highestFirst(a,b)||
      (b.offer?.price??0)-(a.offer?.price??0)||a.id-b.id);
  }
  return [...groups.values()];
}

// In the budget view, put usable skills first, then honor the selected sort
// within each section. Mismatches are still purchasable in the game.
export function raceFitFirst(compare:(a:Choice,b:Choice)=>number,byCost?:ShopBudget){
  const price=(c:Choice)=>byCost?.actions.get(c.id)?.cost??c.price;
  return (a:Choice,b:Choice)=>Number(!!a.conflict)-Number(!!b.conflict)||
    (byCost?price(a)-price(b):0)||compare(a,b);
}

export type ShopScope='all'|'fits'|'recorded';
export type ShopStatus='any'|'affordable'|'selected'|'learned'|'locked'|'excluded';

// Search by any name in the family, but apply both filters to the same
// purchase. Buying a white doesn't mean its gold upgrade is selected.
export function shopView(families:SkillFamily[],reference:ReferenceData,query:string,
  scope:ShopScope,status:ShopStatus,budget:ShopBudget,
  compare:(a:Choice,b:Choice)=>number){
  const counts:Record<ShopStatus,number>={any:0,affordable:0,selected:0,learned:0,locked:0,excluded:0};
  const text=query.trim().toLowerCase();
  const rows:{family:SkillFamily;first?:Choice}[]=[];
  for(const family of families){
    if(text&&!family.steps.some(s=>skillName(reference,s.id).toLowerCase().includes(text))&&
      !(family.evolution&&skillName(reference,family.evolution.id).toLowerCase().includes(text)))continue;
    let first:Choice|undefined,learned=false;
    for(const {id,offer} of family.steps){
      if(scope==='recorded'&&!offer?.recorded)continue;
      if(scope==='fits'&&offer?.conflict&&!offer.evo)continue;
      counts.any++;
      if(!offer){
        counts.learned++;
        learned=status==='any'||status==='learned';
        continue;
      }
      const selected=budget.selected.get(offer.group)?.id===id;
      const states={
        any:true,learned:false,selected,affordable:budget.affordable.has(id),
        locked:selected&&budget.fixedGroups.has(offer.group),excluded:budget.banned.has(id)
      };
      if(states.affordable)counts.affordable++;
      if(states.selected)counts.selected++;
      if(states.locked)counts.locked++;
      if(states.excluded)counts.excluded++;
      if(states[status]&&(!first||compare(offer,first)<0))first=offer;
    }
    if(first||learned)rows.push({family,first});
  }
  rows.sort((a,b)=>a.first&&b.first?compare(a.first,b.first):Number(!!a.first)-Number(!!b.first));
  return {counts,visible:rows.map(r=>r.family)};
}
