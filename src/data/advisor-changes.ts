export type WinChanges = {
  won:number; lost:number; allyWon:number; allyLost:number; fromAlly:number; toAlly:number
};
export type ComparisonStats = {
  changes:WinChanges; personal:[number,number]; team:[number,number];
  exhaustion?:[number,number]; pace?:[number,number,number,number];
  fields?:Partial<Record<'late'|'front'|'several'|'none',[number,number,number,number,number]>>
};

export type FinishProfile = {
  samples:number; medianTime?:number; fastDecile?:number; slowDecile?:number;
  hpBins?:{width:number;counts:number[];median:number;p10:number;p90:number;lowCount:number};
  empty?:number|null;
  health?:{critical:number;late:number;full:number;margin:number};
  p10?:number; p90?:number; finishBins?:{start:number;width:number;counts:number[]}
};
export type PairedRow = FinishProfile & {
  spurtWindows?:SpurtWindow[];
  label:string; solo:number; team:number;
  against?:Record<string,ComparisonStats>; activations?:Record<number,number>|null
};
type SplitCounts = [number,number,number,number];
type FieldGroup = {
  samples:number;personal:SplitCounts;team:SplitCounts;exhaustion?:SplitCounts
};
type PressureGroup = FieldGroup & {debuffers:number};
export type SpurtWindow={
  label:string;id:number;first:number;last:number;samples:number;active:number;
  ahead:number;aheadWins:number;behind:number;behindWins:number;wit:number;
  noStraight:number;other:number;gained:number;lost:number
};

export function windowBreakdown(data:SpurtWindow){
  const w=data;
  const reasons=[
    {label:'Activated',count:w.active,color:'var(--accent-text)'},
    {label:w.first===2?'Already leading':'Too far ahead',count:w.ahead,wins:w.aheadWins,color:'#4db399'},
    {label:'Too far back',count:w.behind,wins:w.behindWins,color:'#e29b57'},
    {label:'Failed Wit check',count:w.wit,color:'#b398e5'},
    {label:'No straight in spurt',count:w.noStraight,color:'var(--muted)'},
    {label:'Other misses',count:w.other,color:'var(--muted)'}
  ];
  if(w.samples<1||reasons.reduce((n,b)=>n+b.count,0)!==w.samples)return [];
  return reasons.filter(b=>b.count>0).map(b=>({...b,percent:b.count*100/w.samples}));
}

export type Rematch = {
  spurtWindows?:SpurtWindow[];
  rows:[PairedRow,PairedRow]; teams:number; matchedRolls:boolean; byDebuffers?:PressureGroup[];
  strategy?:number; byStrategy?:(FieldGroup & {shared:boolean})[];
  byLineup?:(PressureGroup & {shared:boolean})[];
  conditions?:{rushed?:SplitCounts;spurt?:SplitCounts}; otherPlaces?:[number[],number[]];
  sharedActivations?:Record<number,SplitCounts>
};

export function activationRate(row:PairedRow|undefined,id:number){
  if(!row?.activations||row.samples<=0)return;
  const n=row.activations[id]??0;
  if(n<0||n>row.samples)return;
  return {n,rate:(100*n/row.samples).toFixed(1)+'%'};
}

function difference(stat:SplitCounts|undefined,n:number,reverse:boolean){
  if(!stat||!n)return;
  const [a,b,lo,hi]=stat;
  const [first,second,lower,upper]=reverse?[b,a,-hi,-lo]:[a,b,lo,hi];
  return {first:100*first/n,second:100*second/n,delta:100*(first-second)/n,
    lower:100*lower,upper:100*upper,clear:lower>0||upper<0};
}

/** In each race won by just one build, where did the other finish? */
export function changedFinishes(test:Rematch|undefined,label:string){
  if(!test?.otherPlaces)return;
  const index=test.rows.findIndex(r=>r.label===label);
  if(index<0)return;
  const selected=test.rows[index],other=test.rows[1-index];
  const changes=selected.against?.[other.label]?.changes;
  const gained=test.otherPlaces[index],lost=test.otherPlaces[1-index];
  const counts=(v:number[],n:number)=>v?.length===8&&v.every(x=>Number.isInteger(x)&&x>=0)
    &&v.reduce((a,b)=>a+b,0)===n;
  if(!changes||!counts(gained,changes.won+changes.fromAlly)||!counts(lost,changes.lost+changes.toAlly))return;
  const rows=['2nd','3rd','4th','5th','6th','7th','8th','9th'].map((place,j)=>({
    place,gained:gained[j],lost:lost[j],net:gained[j]-lost[j]
  })).filter(r=>r.gained+r.lost);
  if(!rows.length)return;
  return {rows,second:gained[0]-lost[0],max:Math.max(...gained,...lost)};
}

/** Activation changes use paired counts, with one joint range across all common skills. */
export function sharedSkillChanges(test:Rematch|undefined,label:string){
  if(!test?.sharedActivations||!test.rows.some(r=>r.label===label))return [];
  const n=test.rows[0].samples,reverse=test.rows[0].label!==label;
  if(!n||test.rows[1].samples!==n)return [];
  const rows=[];
  for(const [key,counts] of Object.entries(test.sharedActivations)){
    const id=Number(key);
    if(!Number.isSafeInteger(id)||id<=0||!Array.isArray(counts)||counts.length!==4||
      !counts.every(Number.isFinite)||!counts.slice(0,2).every(v=>Number.isInteger(v)&&v>=0&&v<=n)||
      counts[2]>counts[3]||counts[2]<-1||counts[3]>1)continue;
    const value=difference(counts,n,reverse);
    if(value?.clear&&value.delta>=value.lower-1e-8&&value.delta<=value.upper+1e-8)rows.push({id,...value});
  }
  return rows.sort((a,b)=>Math.abs(b.delta)-Math.abs(a.delta)||a.id-b.id);
}

/** Give one relevant gate only when it applies to every activation path. */
export function sharedSkillGate(branches?:{condition:string;precondition?:string}[]){
  if(!branches?.length)return '';
  const gates:[RegExp,string][]=[
    [/^temptation_count==0$/,'Requires no prior Rushed status'],
    [/^is_lastspurt==1$/,'Requires a last spurt'],
    [/^activate_count_heal(?:>|>=|==)\d+$/,'Checks recovery activations'],
    [/^activate_count_\w+(?:>|>=|==)\d+$/,'Checks earlier activations'],
    [/^(?:near_count|surrounded|blocked_front|blocked_side)[=<>]/,'Checks nearby runners'],
    [/^order(?:_rate)?(?:_\w+)?[=<>]/,'Checks race position']
  ];
  for(const [pattern,label] of gates){
    if(branches.every(b=>[b.precondition,b.condition].some(text=>text&&
        text.split('@').every(path=>path.split('&').some(atom=>pattern.test(atom))))))return label;
  }
  return '';
}

export function raceConditions(test:Rematch|undefined,label:string){
  if(!test?.conditions||!test.rows.some(r=>r.label===label))return [];
  const reverse=test.rows[0].label!==label;
  const n=test.rows[0].samples;
  const result=[];
  for(const key of ['rushed','spurt'] as const){
    const stat=difference(test.conditions[key],n,reverse);
    if(!stat)continue;
    result.push({...stat,name:key==='rushed'?'Rushed':'Full spurt',
      description:key==='rushed'?'The runner got Rushed at least once.':'Enough stamina for maximum speed at the first spurt decision.',
      favorable:stat.clear&&(key==='rushed'?stat.delta<0:stat.delta>0)});
  }
  return result;
}

/** Compare only pre-race lineups. Flipping builds reuses the same sample. */
export function lineupTables(test:Rematch|undefined,label:string){
  if(!test||!test.rows.some(r=>r.label===label))return [];
  const reverse=test.rows[0].label!==label;
  const style=['','Front Runners','Pace Chasers','Late Surgers','End Closers'][test.strategy??0];
  const debuffers=(n:number)=>n===2?'2+':String(n);
  const tables=[];
  function rows<T extends FieldGroup>(groups:T[],name:(r:T)=>string){
    return groups.map(g=>({count:name(g),samples:g.samples,
      cells:[g.personal,g.team,g.exhaustion].map(s=>difference(s,g.samples,reverse))}));
  }
  const note='Includes teammates'+(test.strategy===1?'. Runaways count as Front Runners.':'.');
  if(test.byDebuffers?.length){
    tables.push({id:'roles',name:'Debuffers',header:'Rival debuffers',note:'Uses the six rivals’ recorded roles.',
      rows:rows(test.byDebuffers,g=>debuffers(g.debuffers))});
  }
  if(style&&test.byStrategy?.length){
    tables.push({id:'style',name:'Strategy',header:'Other '+style,note,
      rows:rows(test.byStrategy,g=>g.shared?'1+':'0')});
  }
  if(style&&test.byLineup?.length&&tables.length===2){
    tables.push({id:'both',name:'Both',header:'Rival debuffers · Other '+style,
      note:'The strategy count includes teammates.'+(test.strategy===1?' Runaways count as Front Runners.':''),
      rows:rows(test.byLineup,g=>debuffers(g.debuffers)+' · '+(g.shared?'1+':'0'))});
  }
  return tables;
}

export function matchKey(a:string,b:string){
  return JSON.stringify([a,b].sort());
}

export function resultPair(a:PairedRow,b:PairedRow,test?:Rematch){
  const first=test?.rows.find(r=>r.label===a.label),second=test?.rows.find(r=>r.label===b.label);
  if(first&&second&&first!==second&&first.samples===second.samples&&first.against?.[b.label]){
    return {first,second,result:first.against[b.label],test};
  }
  return {first:a,second:b,result:a.against?.[b.label],test:undefined};
}

/** A personal win can replace either a rival's win or a teammate's. */
export function winSources(changes: WinChanges) {
  return {rivals:changes.won-changes.lost, allies:changes.fromAlly-changes.toAlly};
}

type StaminaResult={empty?:number|null;samples:number};

export function staminaChange(selected:StaminaResult,reference:StaminaResult,bounds?:[number,number]){
  if(selected.empty==null||reference.empty==null||selected.samples!==reference.samples||
      !selected.samples||(!selected.empty&&!reference.empty))return;
  const delta=selected.empty-reference.empty;
  const rate=(hits:number)=>(100*hits/selected.samples).toFixed(2)+'%';
  return {rate:rate(selected.empty),other:rate(reference.empty),delta,
    verdict:bounds?(bounds[1]<0?'Lower risk':bounds[0]>0?'Higher risk':'Too close to call'):''};
}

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

type Family = {key:string;steps:{id:number;offer?:{price:number}}[]};
type Exchange = {first?:number;second?:number;delta?:number};

/** Match tiers by shop group and price the change from the other build.
 * The offer price already includes any missing prerequisite. An upgrade
 * leaves the old tier equipped on the side that did not pay for it.
 */
export function skillExchanges(other:Checkout,selected:Checkout,options:Evolution[],owned:number[],families:Family[]){
  const {added,removed,cost}=changedSkills(other,selected,options,owned);
  const catalog=new Map<number,{key:string;price?:number;owned?:number}>();
  const known=new Set(owned);
  for(const family of families){
    const held=family.steps.find(s=>known.has(s.id))?.id;
    for(const s of family.steps){
      catalog.set(s.id,{key:family.key,price:known.has(s.id)?0:s.offer?.price,owned:held});
    }
  }
  for(const {id,gold} of options){
    // Evolving does not cost additional SP, even if gold was learned earlier.
    catalog.set(id,catalog.get(gold)??{key:'skill-'+gold,price:known.has(gold)?0:undefined});
  }
  const key=(id:number)=>catalog.get(id)?.key??'skill-'+id;
  const price=(id:number|undefined)=>id===undefined?0:catalog.get(id)?.price;
  const available=new Map(removed.map(id=>[key(id),id]));
  const lines:Exchange[]=[];
  function add(a?:number,b?:number){
    const first=a??(b!==undefined?catalog.get(b)?.owned:undefined);
    const second=b??(a!==undefined?catalog.get(a)?.owned:undefined);
    if(first===second)return;
    const x=price(first),y=price(second);
    lines.push({first,second,delta:x===undefined||y===undefined?undefined:x-y});
  }
  for(const id of added){
    add(id,available.get(key(id)));
    available.delete(key(id));
  }
  for(const id of available.values())add(undefined,id);
  // A stale or partial catalog must never imply a refund we cannot verify.
  const priced=lines.every(l=>l.delta!==undefined)&&lines.reduce((s,l)=>s+(l.delta??0),0)===cost;
  const both=(l:Exchange)=>l.first!==undefined&&l.second!==undefined;
  lines.sort((a,b)=>Number(both(b))-Number(both(a))||Math.abs(b.delta??0)-Math.abs(a.delta??0));
  return {lines,priced,cost,changes:lines.filter(both).length,
    incoming:lines.filter(l=>l.second===undefined).length,outgoing:lines.filter(l=>l.first===undefined).length};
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
