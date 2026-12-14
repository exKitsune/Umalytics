export type WinChanges = {
  won:number; lost:number; allyWon:number; allyLost:number; fromAlly:number; toAlly:number
};
export type ComparisonStats = {changes:WinChanges; personal:[number,number]; team:[number,number]};

/** Effective skill changes between two already priced, legal checkouts. */
type Checkout = {ids: number[]; evolved: number[]; cost: number};
type Evolution = {id: number; gold: number};

function forms(row: Checkout, prior: Map<number, number>, owned: Set<number>) {
  const ids = new Set(row.ids);
  // Include an owned gold only if an evolutionary alternative changed.
  for (const gold of prior.values()) if (owned.has(gold)) ids.add(gold);
  for (const skill of row.evolved) {
    const gold = prior.get(skill);
    if (gold !== undefined) ids.delete(gold);
    ids.add(skill);
  }
  return ids;
}

export function changedSkills(before: Checkout, after: Checkout, options: Evolution[], owned: number[]) {
  const ids = new Set([...before.evolved, ...after.evolved]);
  const prior = new Map(options.filter(o=>ids.has(o.id)).map(o=>[o.id, o.gold]));
  const known = new Set(owned);
  const original = forms(before, prior, known);
  const current = forms(after, prior, known);
  return {
    added: [...current].filter(id=>!original.has(id)),
    removed: [...original].filter(id=>!current.has(id)),
    cost: after.cost-before.cost
  };
}

type Contender = {solo:number; team:number; samples:number; cost:number; label:string};

/** A secondary pick for the Team view. Never replace the measured leader. */
export function balancedAce(rows: Contender[]):number {
  const first=rows[0];
  if(!first || rows.length<2 || !first.samples ||
      rows.some(r=>r.samples!==first.samples || r.team>first.team))return -1;
  let best=0;
  for(let i=1;i<rows.length;i++){
    const candidate=rows[i],prior=rows[best];
    const difference=2*(candidate.team-prior.team)+candidate.solo-prior.solo;
    if(difference>0 || (difference===0 && (candidate.cost<prior.cost ||
       (candidate.cost===prior.cost && candidate.label<prior.label))))best=i;
  }
  return rows[best].solo>first.solo?best:-1;
}
