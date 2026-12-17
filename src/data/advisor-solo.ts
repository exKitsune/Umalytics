import type {Estimate,RecoveryPanel} from './advisor-impact';
import type {Choice} from './advisor-shop';

export const packChoices=[
  ['mixed','Mixed','Balance the strategies suited to this surface and distance.'],
  ['front','Front-heavy','Expect more Front Runners and Pace Chasers.'],
  ['late','Closer-heavy','Expect more Late Surgers and End Closers.']
] as const;
export const strengthChoices=[
  ['weaker','Weaker','Other runners have lower stats and fewer skills than yours.'],
  ['typical','Typical','Use the usual range of opponents for this course and strategy mix.'],
  ['stronger','Stronger','Other runners have higher stats and more skills than yours.']
] as const;
export type Strength=typeof strengthChoices[number][0];
export function strengthChoice(value:unknown):Strength {
  return strengthChoices.find(([key])=>key===value)?.[0]??'typical';
}
export const riskChoices=[
  ['balanced','Balanced','Weigh average performance and the skills that work together.'],
  ['reliable','Consistent','Favor fewer slow finishes and less exhaustion, even at the cost of peak speed.'],
  ['upside','High roll','Favor the fastest 10% of finishes, accepting more risk of running out of stamina.']
] as const;
export type Pack=typeof packChoices[number][0]|'alone';
export type Risk=typeof riskChoices[number][0];

/** Keep the displayed shares consistent with one another after rounding. */
export function strategyShares(mix:number[],known=0,size=9){
  if(known===size-1)return mix.map(v=>String(Math.round(v*known)));
  const total=mix.reduce((a,b)=>a+b,0);
  if(!total)return mix.map(()=> '0%');
  const shares=mix.map(v=>100*v/total);
  const rounded=shares.map(Math.floor);
  const order=shares.map((v,i)=>({i,rest:v-rounded[i]})).sort((a,b)=>b.rest-a.rest);
  const remainder=100-rounded.reduce((a,b)=>a+b,0);
  for(const {i} of order.slice(0,remainder))rounded[i]++;
  return rounded.map(n=>n+'%');
}

export type FieldPreview={outfits:number;profiles:Record<Exclude<Pack,'alone'>,number[]>};

/** Same assignment as Pack in the desktop service. Other runners only. */
export function fieldMix(preview:FieldPreview,pack:Pack,slots:number[]){
  const prior=preview.profiles[pack==='alone'?'mixed':pack];
  const fixed=[0,0,0,0];
  let auto=0;
  for(const code of slots){
    if(code)fixed[code===5?0:code-1]++;
    else auto++;
  }
  return fixed.map((n,i)=>(n+auto*prior[i])/slots.length);
}

export const minField=2,maxField=18;
export const defaultAllies=(size:number)=>Math.min(size-2,2);

export function packSlots(values?:number[]|null,size=9){
  const others=Number.isInteger(size)&&size>=minField&&size<=maxField?size-1:8;
  return values?.length===others&&values.every(n=>Number.isInteger(n)&&n>=0&&n<=5)
    ?values.slice():Array<number>(others).fill(0);
}

/** Teammates keep their seats when resizing. Rivals never become teammates by accident. */
export function resizeSlots(slots:number[],allies:number,size:number,nextAllies:number){
  const result=packSlots(null,size);
  for(let i=0;i<result.length;i++){
    if(i<nextAllies)result[i]=i<allies?slots[i]??0:0;
    else result[i]=slots[i-nextAllies+allies]??0;
  }
  return result;
}

export function packSetup(saved:{fieldSize?:number;allyCount?:number|null;lineup?:number[];pack?:Pack}){
  const slots=packSlots(saved.lineup,saved.fieldSize);
  const max=defaultAllies(slots.length+1);
  const n=saved.allyCount;
  const allyCount=n!=null&&Number.isInteger(n)&&n>=0&&n<=max?n:max;
  const pack:Pack=saved.pack==='front'||saved.pack==='late'?saved.pack:'mixed';
  return {slots,allyCount,pack};
}

export const maxDebuffers=(size:number,allies:number)=>Math.min(4,Math.max(0,size-1-allies));

export function pressureChoice(value:string,cap:number):{stress:number;debuffers?:number}{
  if(/^r[0-4]$/.test(value)&&+value.slice(1)<=cap)return {stress:0,debuffers:+value.slice(1)};
  if(/^([1-9]|[12][0-9]|30)$/.test(value))return {stress:+value};
  return {stress:0};
}

export type ExhaustionChange={count:number;before:number;after:number};
export function pressureImpact(diff:ExhaustionChange,action:string){
  return 'With '+debufferLabel(diff.count).toLowerCase()+', '+action+' '+(diff.after>diff.before?'raises':'lowers')+
    ' estimated exhaustion in traffic from '+fieldRisk(diff.before)+' to '+fieldRisk(diff.after)+'.';
}

export type Endurance={estimates:number[];count:number|null;typicalError:number;errors?:number[]};
export function staminaError(field:Endurance){
  const {errors,count,typicalError}=field;
  const selected=count==null?errors:errors?.slice(count,count+1);
  const values=(selected?.length?selected:[typicalError]).map(e=>Math.round(e*100));
  const low=Math.min(...values),high=Math.max(...values);
  return low===high?String(low):low+'–'+high;
}
export const debufferLabel=(n:number)=>n===0?'No debuffers':n+' debuffer'+(n===1?'':'s');
export const fieldRisk=(rate:number)=>rate<.005?'<1%':rate>=.995?'>99%':Math.round(rate*100)+'%';
export function fieldRiskRange({estimates,count}:Endurance){
  if(count!=null)return fieldRisk(estimates[count]);
  const low=fieldRisk(estimates[0]),high=fieldRisk(estimates[estimates.length-1]);
  if(low===high)return low;
  return low.startsWith('<')||high.startsWith('>')?low+' to '+high:low.slice(0,-1)+'–'+high;
}
export const rivalRange=({estimates,count}:Endurance)=>count!=null?debufferLabel(count):
  estimates.length===2?'0 or 1 debuffer':'0–'+(estimates.length-1)+' debuffers';

export function selectedSlots(pack:Pack,slots:number[]){
  return pack==='alone'||!slots.some(Boolean)?undefined:slots;
}
export type TriggerTiming={together?:number;seconds?:number;shift?:number};
export function timingShift(r:TriggerTiming,change:string){
  if(!r.together||r.seconds==null||r.shift==null)return '';
  return 'In '+r.together.toLocaleString()+' runs where both versions activated it, '+change+' moved its first activation '+
    Math.abs(r.shift).toFixed(2)+' s '+(r.shift<0?'earlier':'later')+' on average.';
}
export type PositionLink={target:number;kind:'lead'|'draft'|'pass'|'position';change:number};
export const activationHelp='A skill can activate more often without winning more races. Timing, position and the other purchases matter too.';
export const positionHelp='Estimated from the selected pack, early skills and matched split times.';
export function positionReason(link:PositionLink,skill:string,action:string){
  const condition={
    lead:'being in the lead',draft:'following another runner',
    pass:'having someone to pass',position:'being in the required position',
  }[link.kind];
  return `${action} may make ${skill} ${link.change>0?'more':'less'} likely to activate. Its late trigger depends on ${condition}.`;
}
export type PackLink={target:number;opportunities:number[]};
export type Split={value:number;se:number};
type CountChange={targets:number[];before:number;after:number};
export function countEffect({targets,before,after}:CountChange,name:(i:number)=>string){
  const labels=targets.map(name).join(', ');
  return 'The learned skill bonus for '+labels+' '+(after>before?'rises':'falls')+' from +'+before+'% to +'+after+'%.';
}
export type SoloCheck={
  recovery?:RecoveryPanel;
  field?:FieldVerdict;
  checkpoints?:Split[];exhaustion?:ExhaustionChange;countChange?:CountChange;
  id:number;form:number;active:number;changed:number[];restored?:number[];
  value:number;se:number;without:number;empty?:number;faster?:number;slower?:number;
  fullSpurt?:number;withoutSpurt?:number;earlyEmpty?:number;withoutEarly?:number;
  drivers?:string[];favored?:boolean;requiredBy?:number[];packLinks?:PackLink[];positionLinks?:PositionLink[];
  links?:({target:number;withSkill:number;without:number;clear?:boolean}&TriggerTiming)[]
};
export type Reason={
  fieldSize?:number;posts?:number[];countBonus?:number;
  sameStyle?:{minimum:number;maximum:number;op:string;need:number};
  rivalTargets?:{style:number;known:number;open:number;chance:number};
  form:number;purchase?:number;price?:number;locked?:boolean;targetsRivals?:boolean;tags:string[];opportunity?:number;chain?:boolean;typicalError?:number|null;first?:number;last?:number;
  paceShift?:number;byStrength?:[number,number,number];front?:number;late?:number;window?:number;recovery?:number;hpCost?:number;costRolls?:[number,number][];windows?:[number,number][];lateStart?:number;distance?:number
};
export type Link={target:number;need:number;boost?:boolean;phase:'start'|'middle'|'heal'|'end_after'|'later_half'|'all'|'randomGold'|'coincident';sources:number[]};
type Scenario={edge:'here'|'other'|'close';slight?:boolean;driver?:string};
export type Sensitivity={priority:Record<Risk,Scenario>;debuffers?:Record<string,Scenario>;pack?:Partial<Record<Pack,Scenario>>};
export type FieldVerdict={scenarios?:Sensitivity;edge:'here'|'other'|'close'|'missing';here?:string[];other?:string[];slight?:boolean};
export type Advice={
  recovery?:RecoveryPanel;
  fieldAgainst?:Record<string,FieldVerdict>;
  endurance?:Endurance;
  links:Link[];skills:Record<number,Reason>;checks?:Record<number,SoloCheck>;checked?:number;empty?:number;
  paceTie?:{against:string;skill:number;start:number;final:number};
  reserveTie?:{against:string;gain:number;reduction:number;checks:number;count:number|null};
  reasons?:string[];alternative?:string;original?:boolean;comparisons?:Record<string,string[]>
};
export type SoloMatch={
  faster:number;slower:number;delta:number;margin:number;
  pace?:{ms:number;n:number;only:number;other:number;both:number};
};
export function splitTimes(match:SoloMatch,n:number){
  // Compute all three shares in integer tenths so the labels add to 100%.
  const a=Math.round(1000*match.faster/n),b=Math.round(1000*(n-match.slower)/n);
  return [a,b-a,1000-b].map(v=>v/10);
}
export type Stamina={full:number;margin:number;critical:number;late:number};
export type SoloResult={
  health?:Stamina;normalHealth?:Stamina;
  soloAgainst?:Record<string,SoloMatch>;gap?:{leader:string};
  ids:number[];label:string;advice?:Advice;finishTime?:number;medianTime?:number;fastDecile?:number;slowDecile?:number;
  samples:number;empty:number|null;activations:Record<number,number>|null;triggerTime?:Record<number,number>;
};
export type Interaction={pair:[number,number];withOthers?:number[];boost:boolean;driver:string};
export type Combination={
  interactions?:Interaction[];
  field?:FieldVerdict;
  checkpoints?:Split[];exhaustion?:ExhaustionChange;countChange?:CountChange;
  n:number;ids:number[];forms:number[];changed:number[];packLinks?:PackLink[];positionLinks?:PositionLink[];
  links:{target:number;counts:number[]}[];variants:{time:number;empty:number;fast:number;slow:number}[];
  credits:{value:number;se:number;last:number;lastSE:number;field?:FieldVerdict}[];
  joint:number;jointSE:number;synergy:number;se:number;
};
export type Swap={
  field?:FieldVerdict;
  checkpoints?:Split[];exhaustion?:ExhaustionChange;countChange?:CountChange;
  n:number;forms:number[];value:number;se:number;remaining:number;lost:number[];gained:number[];packLinks?:PackLink[];positionLinks?:PositionLink[];
  links:({target:number;before:number;after:number}&TriggerTiming)[];
  outcomes:{fast:number;slow:number;empty:number;active:number;opportunity?:number}[];
};

/** Shortcuts for testing powers supplied by actual purchases. The target
 * stays equipped so we can measure its activation with every subset. */
export function relatedGroups(skills:Reason[],links:Link[]){
  const byId=new Map(skills.filter(s=>s.purchase!=null).map(s=>[s.form,s]));
  const choices=new Map<number,number[]>();
  for(const link of links){
    if(link.phase==='randomGold'||link.boost)continue;
    const sources=Array.from(new Set(link.sources.filter(i=>i!==link.target&&byId.has(i))));
    if(sources.length<2||sources.length>6)continue;
    const old=choices.get(link.target);
    if(!old||sources.length>old.length)choices.set(link.target,sources);
  }
  return [...choices].map(([target,ids])=>({target,ids})).sort((a,b)=>b.ids.length-a.ids.length);
}
export function combinationLabel(labels:string[],mask:number){
  if(mask===0)return labels.length===2?'Neither':'None';
  if(mask===(1<<labels.length)-1)return labels.length===2?'Both':'All '+labels.length;
  return labels.filter((_,i)=>mask&(1<<i)).join(' + ');
}

/** Filter optional one-for-one exchanges. The service rechecks the exact inventory. */
export function swapChoices(offers:Choice[],owned:number[],ids:number[],drop:number,budget:number,
                            excluded:number[],locked:number[]){
  if(!ids.includes(drop)||locked.includes(drop))return [];
  const kept=offers.filter(c=>c.id!==drop&&ids.includes(c.id));
  const groups=new Set(kept.map(c=>c.group));
  const spare=budget-kept.reduce((sum,c)=>sum+c.price,0);
  const have=new Set([...owned,...kept.map(c=>c.id)]);
  return offers.filter(c=>c.id!==drop&&!c.conflict&&!excluded.includes(c.id)&&!groups.has(c.group)
    &&c.price<=spare&&(!c.via||have.has(c.via))&&kept.every(o=>!o.via||o.via===c.id||have.has(o.via)));
}

export type Evidence={n:number;empty?:number;items:SoloCheck[]};
export const phases:Record<Link['phase'],string>={
  coincident:'another skill in the same stretch',randomGold:'random gold activation',all:'skill activations',heal:'recoveries',start:'early-race activations',middle:'mid-race activations',
  end_after:'late-race activations',later_half:'activations in the second half'
};

export const asEstimate=(item:SoloCheck,n:number):Estimate=>({score:item.value,se:item.se,pairs:n});
export const chance=(x:number)=>{
  const value=Math.max(0,Math.min(1,x));
  return value>0&&value<.01?'<1%':value>.99&&value<1?'>99%':Math.round(100*value)+'%';
};
export function frequency(rate:number){
  return rate>0&&rate<.001?'<0.1%':rate<1&&rate>.999?'>99.9%':(rate*100).toFixed(1)+'%';
}
export function trialEvidence(row:SoloResult,manual?:Evidence):Evidence|undefined {
  if(manual)return manual;
  const info=row.advice;
  return info?.checked&&info.checks?{n:info.checked,empty:info.empty,items:Object.values(info.checks)}:undefined;
}

const drivers:Record<string,string>={
  traffic:'how often its skills can trigger in traffic',
  position:'getting into position early',
  stamina:'a better match between recovery and the stamina this course needs',
  timing:'where its speed and acceleration line up with this course',
  triggers:'skills that help each other activate',
  stats:'stat bonuses that apply on this course',
  fast:'faster finishes in its best 10% of runs',
  progress:'when it gains time along the course',
  spread:'the range of times it runs at each checkpoint',
  slow:'its slow finishes and exhaustion risk',
  mean:'a faster average finish',
  solo:'the time saved by individual purchases',
  kit:'the estimated value of its purchases in this pack'
};
const advantages:Record<string,string>={
  traffic:'skills that can activate in traffic',position:'early positioning',stamina:'the balance of recovery and speed',
  timing:'skill timing on this course',triggers:'skills that help each other activate',
  stats:'stat bonuses',fast:'the fastest finishes',progress:'pace through the course',
  spread:'variation in pace',slow:'slow finishes and exhaustion',mean:'average finish time',
  solo:'time saved by individual skills',kit:'the overall mix of skills'
};

export function scenarioRows(source:Sensitivity,risk:Risk,count:number|undefined|null,here:string,other:string,pack:Pack='mixed'){
  function row(label:string,item:Scenario,current:boolean){
    const choice=item.edge==='here'?here:item.edge==='other'?other:'Too close';
    return {label,choice,edge:item.edge,current,slight:item.slight,
      reason:item.driver?advantages[item.driver]??'':''};
  }
  const priority=riskChoices.map(([value,label])=>row(label,source.priority[value],risk===value));
  const d=source.debuffers;
  const pressure=d?['auto',...Object.keys(d).filter(key=>key!=='auto'&&/^\d+$/.test(key)).sort((a,b)=>+a-+b)]
    .filter(key=>d[key]).map(key=>row(key==='auto'?'Auto':debufferLabel(+key),d[key],key===(count==null?'auto':String(count)))):[];
  const shape=packChoices.flatMap(([value,label])=>{
    const estimate=source.pack?.[value];
    return estimate?[row(label,estimate,pack===value)]:[];
  });
  const current=priority.find(x=>x.current)!;
  const changed=[...shape,...priority,...pressure].filter(x=>!x.current&&x.edge!=='close'&&x.edge!==current.edge);
  const hint=changed.find(x=>!x.slight)??changed[0];
  return {priority,pressure,shape,hint};
}

export function fieldVerdict(v:FieldVerdict,here:string,other:string){
  if(v.edge==='missing')return {title:'Field comparison unavailable',note:'A purchase, skill tier or lock differs from what the search tested.'};
  const winner=v.edge==='here'?here:other;
  const best=(group?:string[])=>group?.map(k=>advantages[k]).find(Boolean);
  const title=v.edge==='close'?'No clear favorite in this field':v.slight?'Slight edge for '+winner:'Field model favors '+winner;
  const own=best(v.here),theirs=best(v.other);
  if(v.edge==='close'){
    const factors=[own,theirs].filter(Boolean);
    return {title,note:factors.length>1?'The main tradeoff is between '+factors.join(' and ')+'.':''};
  }
  const primary=v.edge==='here'?own:theirs;
  return {title,note:primary?'The biggest advantage came from '+primary+'.':''};
}

function namedList(labels:string[]){
  return labels.length>2?labels.slice(0,-1).join(', ')+', and '+labels.at(-1):labels.join(' and ');
}

export function fieldInteraction(r:Interaction,labels:string[],links:Link[]=[],forms:number[]=[],name:(id:number)=>string=String){
  const [i,j]=r.pair;
  const pair=labels[i]+' and '+labels[j];
  const source=advantages[r.driver];
  const support=r.withOthers?.map(k=>labels[k])??[];
  const base='The model expects '+pair+(r.boost?' to work better together':' to overlap in value')
    +(support.length?' with '+namedList(support)+' equipped':'');
  const contributors=[i,j,...(r.withOthers??[])].map(k=>forms[k]);
  const matches=r.driver==='triggers'?links.filter(l=>!l.boost&&l.need>=2&&
    contributors.every(id=>l.sources.includes(id))):[];
  if(matches.length===1){
    const link=matches[0];
    const others=link.sources.filter(id=>!contributors.includes(id)).map(id=>name(id));
    return base+'. They can help '+name(link.target)+' reach '+link.need+' '+phases[link.phase]+'.'
      +(others.length?' '+namedList(others)+' can also contribute.':'');
  }
  return base+(source?', mainly because of '+source:'')+'.';
}

export function fieldContribution(v:FieldVerdict){
  if(v.edge==='missing')return 'Not measured';
  if(v.edge==='close')return 'Too close';
  return (v.slight?'Leans toward ':'Favors ')+(v.edge==='here'?'keeping':'skipping');
}

export function purchaseDecision(r:SoloCheck){
  if(r.favored===false)return 'This list ranked well as a whole. This check favors leaving the purchase out.';
  const effect=r.favored&&r.drivers?.[0];
  const reasons:Record<string,string>={
    progress:'It helps the runner gain time at a useful point on this course.',
    kit:'The search favors its value alongside the other purchases in this field.',
    mean:'It improved the average finish time.',
    solo:'The timing checks in other builds helped this purchase rank well.',
    spread:'The estimate favors how this purchase changes the spread of times across runs.',
    traffic:'The estimate favors this purchase for its effect in traffic.',
    position:'The estimate favors how this purchase sets up position later in the race.',
    stamina:'The estimate favors its contribution to the build’s stamina reserve.',
    timing:'The estimate favors how this purchase lines up with the course.',
    triggers:'The estimate favors the way it supports other triggers.',
    stats:'Its stat bonuses help on this course.',
    fast:'It helped the fastest 10% of finishes.',
    slow:'It helped the slowest finishes or reduced exhaustion.'
  };
  return effect?reasons[effect]??'':'';
}

export function decision(reasons?:string[]){
  if(reasons?.[0]==='cost')return 'The scores tied, so the cheaper build came first.';
  const factors=(reasons??[]).map(key=>drivers[key]).filter(Boolean);
  return factors.length?'The biggest '+(factors.length===1?'advantage was ':'advantages were ')+factors.join(' and ')+'.':'';
}

/** Explain a change only for purchases unique to this comparison.
 * A missing activation in a small trial is weak evidence. Use the rate
 * in the actual finalist. The shop pilot covered other inventories. */
export function fieldChanges(row:SoloResult,other?:SoloResult){
  const compare=other?.advice;
  if(!compare||!row.advice||!row.activations||row.samples<64)return [];
  return Object.values(row.advice.skills).flatMap(skill=>{
    if(skill.purchase==null||skill.locked||compare.skills[skill.form]||skill.opportunity==null||
       skill.targetsRivals||skill.tags.includes('randomGold'))return [];
    const measured=(row.activations?.[skill.form]??0)/row.samples;
    const gain=skill.opportunity-measured;
    if(Math.abs(gain)<Math.max(.15,skill.typicalError??0))return [];
    return [{form:skill.form,measured,estimated:skill.opportunity,gain}];
  }).sort((a,b)=>Math.abs(b.gain)-Math.abs(a.gain)||a.form-b.form).slice(0,2);
}

export function soloComparison(selection:SoloResult,other:SoloResult,otherName:string){
  if(selection.finishTime==null||other.finishTime==null)return '';
  const match=selection.soloAgainst?.[other.label];
  const diff=selection.finishTime-other.finishTime;
  if(match&&(Math.abs(diff)<=match.margin||selection.samples<30)){
    return 'Average finishes were too close to call against '+otherName+'.';
  }
  if(Math.abs(diff)<.0005)return 'Average finishes were within 1 ms of '+otherName+'.';
  return 'This build averaged '+trialGap(selection.finishTime,other.finishTime)+' than '+otherName+'.';
}

export function trialGap(value:number,baseline:number){
  const diff=(baseline-value)*1000;
  if(Math.abs(diff)<.5)return 'less than 1 ms apart';
  return Math.abs(diff).toFixed(0)+' ms '+(diff>0?'faster':'slower');
}
export function packCondition(r:Reason):string {
  const tags=r.tags;
  if(tags.includes('randomGold'))return 'Its usual conditions do not match this race.';
  if(tags.includes('drawGold'))return 'Can trigger an unused gold or evolved skill even when its normal conditions fail.';
  if(tags.includes('unavailable'))return 'The course or running style blocks this skill.';
  if(tags.includes('post')&&r.posts&&r.fieldSize){
    const [count,total]=r.posts;
    return count?count+' of '+total+' starting gates meet the post requirement.':'No gate in a field of '+total+' meets the post requirement.';
  }
  if(tags.includes('post'))return 'Activation depends on the starting gate.';
  if(tags.includes('unique'))return 'Only works if nobody else has this skill. The estimate uses historical ownership.';
  if(tags.includes('shared'))return 'At least four other runners must also have it. The estimate uses historical ownership.';
  if(tags.includes('styleFavorite'))return 'The race favorite needs to run the same strategy.';
  if(r.sameStyle){
    const {minimum,maximum,op,need}=r.sameStyle;
    const count=minimum===maximum?String(minimum):minimum+'–'+maximum;
    if(op==='<='&&need===1)return minimum>1?'Another runner shares your strategy, so this cannot trigger.':
      maximum===1?'Nobody else shares your strategy.':'Only works if none of the Auto slots share your strategy.';
    if(op==='>=')return 'Needs at least '+need+' runners with your strategy, including you. This lineup has '+count+'.';
  }
  if(r.rivalTargets){
    const {known,open,style,chance:odds}=r.rivalTargets;
    const role=['','Front Runner','Pace Chaser','Late Surger','End Closer'][style];
    if(!known&&!open)return 'No rival is a '+role+'. A teammate cannot be hit, even if the skill activates.';
    if(!known)return 'Estimated chance of at least one '+role+' rival is '+chance(odds)+'. Teammates cannot be hit.';
    return (open?'At least ':'')+known+' rival'+(known===1?' uses':'s use')+' this strategy. Teammates cannot be hit.';
  }
  if(tags.includes('roster'))return 'Its condition depends on who else is in the race.';
  if(tags.includes('popularityOnly'))return 'The estimate gives each popularity rank equal weight.';
  if(tags.includes('favorite'))return 'It depends on the favorite or popularity rank.';
  if(tags.includes('multiple'))return 'Position requirements vary by effect. See the skill details for each condition.';
  const parts:string[]=[];
  if(tags.includes('lead'))parts.push('the lead');
  else if(tags.includes('rank')&&r.first&&r.last){
    const band=r.first===r.last?'position '+r.first:r.first===1?'the top '+r.last:r.last===(r.fieldSize??9)?'position '+r.first+' or farther back':'positions '+r.first+'–'+r.last;
    parts.push(band);
  }
  if(tags.includes('blocked')&&tags.includes('pass'))parts.push('traffic or a change of position');
  else if(tags.includes('blocked'))parts.push('a blocked path');
  else if(tags.includes('behind'))parts.push('a runner close ahead');
  else if(tags.includes('chased'))parts.push('a runner close behind');
  else if(tags.includes('pass'))parts.push('movement in the pack');
  if(parts.length)return 'Key conditions include '+parts.join(' and ')+'.';
  return tags.includes('traffic')?'The trigger depends on nearby runners.':'';
}
export function locations(windows:[number,number][]){
  return windows.map(([a,b])=>b-a<=1?a+' m':a+'–'+b+' m').join(', ');
}
export function timingReason(r:Reason){
  const t=r.tags;
  if(t.includes('unavailable'))return '';
  if(r.costRolls&&r.hpCost){
    const odds=r.costRolls.map(([p,x])=>p+'% chance of '+(x?'losing '+x+'% of max HP':'no HP loss'));
    const speed=['velocity','finish','position'].some(s=>t.includes(s));
    return (speed?'Adds speed. ':'')+'GlobalSim uses a '+odds.slice(0,-1).join(', ')+', and a '+odds.at(-1)+'. Average cost per activation is '+Number(r.hpCost.toFixed(2))+'% of max HP.';
  }
  if(t.includes('spendsHp')&&r.hpCost)return (t.includes('finish')||t.includes('position')||t.includes('velocity')?'Adds speed but can cost ':'Can cost ')+
    Number(r.hpCost.toFixed(2))+'% of max HP when it activates.';
  if(t.includes('delay'))return 'Cuts the start delay, giving this runner a better chance to get into position.';
  if(t.includes('launch'))return 'Helps this runner accelerate away from the start.';
  if(t.includes('kick')&&r.window!=null)return r.window>=.6?
    'Its acceleration window can overlap the start of late race on this course.':
    'The course limits how much of the acceleration window lines up with late race.';
  if(t.includes('recover')&&r.recovery)return 'Can restore '+Number(r.recovery.toFixed(2))+'% of max HP'+(t.includes('velocity')||t.includes('finish')||t.includes('position')?' while also adding speed.':'.');
  if(t.includes('finish'))return 'Adds speed in the closing stages.';
  if(t.includes('position'))return 'Adds speed before the finish to help secure position.';
  if(t.includes('velocity'))return 'Adds speed when its activation conditions are met.';
  if(t.includes('passive'))return 'Boosts stats when its conditions match.';
  if(t.includes('rivals'))return 'Targets other runners. Its value depends on which rivals it can affect.';
  if(t.includes('lane'))return 'Helps with lane changes in traffic.';
  return '';
}
