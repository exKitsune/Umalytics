export type Estimate = {
  pairs:number; score:number; se:number; bounds?:[number,number]; gained?:number; lost?:number
};
export type RecoveryPanel={n:number;short:number;amounts:{hp:number;covered:number;useful:number}[]};
export type FieldRank={
  rank:number;total:number;perSP:number|null;priced:number;
  edge:'here'|'close'|'other';mix?:[number,number]
} & ({saved?:false;builds:number;better:number;worse:number}|{saved:true});
export const isFieldOrder=(mode:string)=>mode==='field'||mode==='fieldValue';

// Inclusive percentile, so tied options share a score and the top bar is full.
// Use the same rounded value for the label and the fill in every view.
export function impactPercent(r:FieldRank,perSP=false){
  const position=perSP?r.perSP:r.rank;
  const count=perSP?r.priced:r.total;
  if(position==null||position<1||position>count)return null;
  return Math.round(1000*(count-position+1)/count)/10;
}

export const impactHelp='Impact shows the share of tested skill options this purchase matches or beats for your field. Per SP compares impact at the full purchase price.';

export function impactText(r:FieldRank,perSP=false){
  const percent=impactPercent(r,perSP);
  return percent==null?(perSP?'No SP cost':'—'):(perSP?'Per SP ':'Impact ')+percent+'%';
}

export function fieldSummary(r:FieldRank){
  if(r.saved)return 'Estimated from the saved skill scores for this field. Optimize again for comparisons with and without this purchase.';
  const n=r.builds;
  if(n===1)return 'Only one build tested. '+(r.edge==='here'?'The model favored buying.':
    r.edge==='other'?'The model favored skipping.':'Removing this skill made little difference.');
  if(r.better===n)return 'The model favored buying in all '+n+' builds tested with and without this purchase.';
  if(r.worse===n)return 'The model favored skipping in all '+n+' builds tested with and without this purchase.';
  if(!r.better&&!r.worse)return 'Removing this purchase made little difference in all '+n+' tested builds.';
  const votes=[r.better?r.better+' favored buying':'',r.worse?r.worse+' favored skipping':'',
    n>r.better+r.worse?(n-r.better-r.worse)+' too close to call':''];
  return n+' builds compared with and without this purchase. '+votes.filter(Boolean).join(', ')+'.';
}

export function fieldOrder(mode:string,ratings:Record<number,FieldRank|undefined>){
  const position=(id:number)=>mode==='fieldValue'?ratings[id]?.perSP:ratings[id]?.rank;
  return (a:{id:number},b:{id:number})=>(position(a.id)??Infinity)-(position(b.id)??Infinity)||0;
}

type FormScore=Estimate & {
  fieldRank?:FieldRank;
  activated:number;pairedBuilds:number;earlyHeal?:number;traffic?:boolean;opportunity?:number;
  rate?:number;seconds?:number;net?:number;expected?:number
};
export type SearchScore = Estimate & {
  forms?:Record<number,FormScore>;earlyHeal?:number;fieldRank?:FieldRank;
  traffic?:boolean; opportunity?:number;
  evolvedPairs?:number; seconds?:number; builds:number; contexts:number; pairedBuilds:number;
  tournamentBuilds:number; net?:number; expected?:number; rate?:number; activated:number
};

// Older Custom results store the model's per-skill estimates for rechecking
// My Build, but no matched build ranks. The first element is field utility,
// not seconds or a probability. Never mix the two ranking populations.
export type SavedPilot=[number,number,number[],[number,number[]][]][];
type Offer={id:number;evo:number|null;price:number};
export function savedFieldRanks(pilot:SavedPilot|undefined,offers:Offer[],scores?:Record<number,SearchScore>){
  const result=new Map<number,FieldRank>();
  if(!pilot?.length||!scores||Object.values(scores).some(s=>s.fieldRank||Object.values(s.forms??{}).some(f=>f.fieldRank)))return result;
  const shop=new Map(offers.map(o=>[o.id,o]));
  const values=new Map<number,number>(),prices=new Map<number,number>();
  for(const [id,form,avg,forms] of pilot){
    const item=shop.get(id);
    if(!item||!scores[id]?.pairs)continue;
    const parts:[number,number[]][]=forms.length?forms:[[form,avg]];
    for(const [key,estimate] of parts){
      if((key!==id&&key!==item.evo)||estimate.length!==7||!Number.isFinite(estimate[0]))continue;
      values.set(key,estimate[0]);
      if(item.price>0)prices.set(key,estimate[0]*100/item.price);
    }
  }
  function ranks(entries:Map<number,number>){
    const ordered=[...entries].sort((a,b)=>b[1]-a[1]);
    const rank=new Map<number,number>();
    let last:number|undefined,position=0;
    ordered.forEach(([key,value],i)=>{
      const rounded=Math.round(value*1e6);
      if(rounded!==last)position=i+1;
      rank.set(key,position);
      last=rounded;
    });
    return rank;
  }
  const perSP=ranks(prices);
  for(const [form,rank] of ranks(values)){
    const value=values.get(form)!;
    result.set(form,{saved:true,rank,total:values.size,perSP:perSP.get(form)??null,priced:prices.size,
      edge:value>0?'here':value<0?'other':'close'});
  }
  return result;
}

// Count recommended builds only, distinguishing gold from evolved purchases.
export function buildUsage(rows:{ids:number[];evolved:number[]}[],offer:Offer,form:number){
  if(!rows.length)return;
  const hits=rows.filter(r=>r.ids.includes(offer.id)&&
    (offer.evo!=null&&r.evolved.includes(offer.evo)?offer.evo:offer.id)===form).length;
  return {hits,total:rows.length};
}

export const uncertain = (s:Estimate) => s.pairs<30 || (s.bounds
  ? s.bounds[0]<=0 && s.bounds[1]>=0
  : Math.abs(s.score)<=1.96*s.se);

export function impactLabel(s:Estimate,unit:string) {
  const value = s.score*(unit==='ms'?1000:1);
  const amount = value!==0 && Math.abs(value)<0.05 ? value.toPrecision(1) : value.toFixed(1);
  return (uncertain(s)?'≈ ':'')+(value>0?'+':'')+amount+' '+unit;
}

// Use the same visibility rules for the list, its sort order and its explanation.
export function otherForm(s:SearchScore|undefined,evolved:boolean) {
  return s?.evolvedPairs!=null && (evolved ? s.evolvedPairs===0 : s.evolvedPairs===s.pairs);
}

export function formScore(s:SearchScore|undefined,id:number,form:number){
  if(!s)return;
  if(s.forms){
    const part=s.forms[form];
    return part?{...s,...part,evolvedPairs:id===form?0:part.pairs}:undefined;
  }
  // Older caches can have one pooled score for a mix of two forms.
  if(s.evolvedPairs!=null&&s.evolvedPairs>0&&s.evolvedPairs<s.pairs)return;
  if(id!==form&&s.evolvedPairs==null)return;
  return otherForm(s,id!==form)?undefined:s;
}

// No trigger supplies no timing evidence. Keep real zeros and indirect losses.
export const hasImpact=(s:Estimate,ms:boolean,hits?:number)=>!ms||hits!==0||s.score!==0;
export const perHundred=(s:Estimate,unit:string,price:number)=>
  price>0?s.score*(unit==='ms'?1000:1)*100/price:undefined;
export const activeRate=(s:SearchScore,field:boolean)=>
  field&&s.traffic&&s.opportunity!=null?{rate:s.opportunity,estimated:true}:
    {rate:s.rate??(s.pairs?s.activated/s.pairs:undefined),estimated:false};

// Only use a baseline without the heal. A projection of full-spurt eligibility,
// independent of timing impact, assuming an on-time heal independent of deficit.
export function recoveryValue(panel:RecoveryPanel|undefined,hp:number|undefined,rate:number|undefined){
  const heal=panel?.amounts.find(a=>a.hp===hp);
  if(!heal||!panel?.n||rate==null)return;
  return {...heal,short:panel.short,n:panel.n,pp:100*rate*heal.covered/panel.n,usefulHP:rate*heal.useful};
}
export type RecoveryValue=NonNullable<ReturnType<typeof recoveryValue>>;

export function recoveryUpgrade(low:RecoveryValue,high:RecoveryValue,extra:number,lowerName:string){
  if(extra<=0||low.hp>=high.hp||low.n!==high.n||low.short!==high.short)return;
  const gaps=high.covered-low.covered;
  const delta=high.pp-low.pp;
  const price='Upgrading from '+lowerName+' costs '+extra+' SP. ';
  return price+(gaps?'A timely heal could cover '+gaps+' more '+(gaps===1?'gap':'gaps')+
    ' ('+(delta>0?'+':'')+delta.toFixed(2)+' pp accounting for activation).':'The upgrade covers no additional full-spurt gaps here.');
}

export function recoveryNote(r:RecoveryValue,build:string,rate:number){
  return build+' · '+r.short+' of '+r.n.toLocaleString()+' runs lacked HP for a full spurt. '+
    (r.short?'A '+r.hp+'% heal could cover '+r.covered+' of those gaps. At '+(100*rate).toFixed(1)+
    '% activation, that’s about +'+r.pp.toFixed(2)+' percentage points for a full spurt and '+r.usefulHP.toFixed(2)+
    '% max HP toward shortfalls per run. Assumes a timely heal and the same activation chance when HP is low.':
    'Extra HP had no shortfall to cover in these runs. Heavier drains or less stamina could change that.');
}

export function buildAverages(scores:Record<number,SearchScore>|undefined,
    row:{ids:number[];evolved:number[]},options:{id:number;gold:number}[]){
  if(!scores)return;
  const evolved=new Map(options.filter(e=>row.evolved.includes(e.id)).map(e=>[e.gold,e.id]));
  const result:Record<number,SearchScore>={};
  for(const id of row.ids){
    const score=formScore(scores[id],id,evolved.get(id)??id);
    if(score)result[id]=score;
  }
  return result;
}
export type ImpactRow = {
  id:number; average?:SearchScore; checked?:Estimate
};

/** Keep the original negatives visible after a check, even when the sign flips. */
export function impactQuestions(ids:number[],averages?:Record<number,SearchScore>,checks?:Record<number,Estimate>):ImpactRow[] {
  return ids.map(id=>({id,average:averages?.[id],checked:checks?.[id]}))
    .filter(row=>(row.average?.score??0)<0 || (row.checked?.score??0)<0)
    .sort((a,b)=>(a.average?.score??0)-(b.average?.score??0)||a.id-b.id);
}
