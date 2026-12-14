export type Estimate = {
  pairs:number; score:number; se:number; bounds?:[number,number]; gained?:number; lost?:number
};
export type SearchScore = Estimate & {
  evolvedPairs?:number; seconds?:number; builds:number; contexts:number; pairedBuilds:number;
  tournamentBuilds:number; net?:number; expected?:number; rate?:number; activated:number
};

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

export function buildAverages(scores:Record<number,SearchScore>|undefined,
    row:{ids:number[];evolved:number[]},options:{id:number;gold:number}[]){
  if(!scores)return;
  const evolved=new Set(options.filter(e=>row.evolved.includes(e.id)).map(e=>e.gold));
  const result:Record<number,SearchScore>={};
  for(const id of row.ids){
    const score=scores[id];
    if(score&&!otherForm(score,evolved.has(id)))result[id]=score;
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
