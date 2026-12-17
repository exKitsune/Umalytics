import type {SkillReference} from './reference';
import {skillExchanges,type PairedRow,type ComparisonStats} from './advisor-changes';
import type {Advice,Pack,Risk,SoloMatch} from './advisor-solo';
import {scenarioRows,fieldVerdict} from './advisor-solo';

type Row=PairedRow&{
  ids:number[];cost:number;finishTime?:number;fastDecile?:number;slowDecile?:number;
  advice?:Advice;soloAgainst?:Record<string,SoloMatch>
};
export type Settings={goal:string;risk?:Risk;pack?:Pack;debuffers?:number};
type Summary={title:string;note:string;source:'Field estimate'|'Matched races'|'Timing runs'};
const signs=(n:number)=>Math.abs(n)<.05?'0.0':(n>0?'+':'')+n.toFixed(1);
const percent=(n:number)=>(n*100).toFixed(0)+'%';
const ms=(n:number)=>Math.round(Math.abs(n)*1000)+' ms';
const fields={
  several:'2+ rival debuffers',none:'No rival debuffers',
  late:'4+ Late / End rivals',front:'4+ Front / Pace rivals'
};

/** Fixed pre-race splits from matched fields. Each racing lineup counts once.
 * Show both sides of a split, including neutral or unfavorable results.
 * Differences are descriptive. Don't choose a favorable slice of a few races. */
export function fieldContrasts(data:ComparisonStats|undefined,total:number){
  return (Object.keys(fields) as (keyof typeof fields)[]).flatMap(key=>{
    const group=data?.fields?.[key];
    if(!group)return [];
    const [n,up,down,a,b]=group;
    if(!group.every(x=>Number.isInteger(x)&&x>=0)||Math.min(n,total-n)<100||up+down>n||a+b>total-n)return [];
    const delta=100*(up-down)/n,rest=100*(a-b)/(total-n);
    const error=(u:number,d:number,k:number)=>Math.max(0,(u+d)-(u-d)**2/k)/(k*(k-1));
    const se=100*Math.sqrt(error(up,down,n)+error(a,b,total-n));
    const clear=up+down>=12&&a+b>=12&&Math.abs(delta-rest)>Math.max(1,3.5*se);
    return [{key,label:fields[key],n,delta,rest,clear}];
  });
}

/** Summarize the selected pair only. A win-rate slice is not a debuff experiment. */
/** A shift in the center and both tails can contradict the field estimate.
 * Require a clear paired mean and consistent landmarks before calling it out. */
function reserveChoice(a:Row,b:Row,other:string){
  const picked=a.advice?.reserveTie?.against===b.label?a:b.advice?.reserveTie?.against===a.label?b:undefined;
  const tie=picked?.advice?.reserveTie;
  if(!tie)return;
  const assumed=tie.checks>1?'with both zero and one rival debuffer':
    (tie.count??0)===0?'without rival debuffers':'with '+tie.count+' rival debuffer'+(tie.count===1?'':'s');
  return (picked===a?'This build':other)+' averaged '+tie.gain+' ms faster '+(picked?.advice?.original?'in the original search':'on matched runs')+
    ' and was no slower at the median or in the fastest and slowest 10%. Estimated exhaustion was '+(tie.checks>1?'at least ':'')+tie.reduction+' percentage points lower '+assumed+'.';
}

function timingChoice(a:Row,b:Row,name?:Name){
  const picked=a.advice?.paceTie?.against===b.label?a:b.advice?.paceTie?.against===a.label?b:undefined;
  const tie=picked?.advice?.paceTie;
  if(!tie||!name)return;
  const gain=tie.final<0?'a '+(-tie.final)+' ms loss':tie.final+' ms';
  return (picked?.advice?.original?'In the original search, the':'The')+' field estimates were close. Testing '+name(tie.skill)+
    ' in a complete build cut its estimated time saving from '+tie.start+' ms to '+gain+
    '. Faster runs across the curve broke the tie.';
}

function timingConflict(a:Row,b:Row,other:string,name?:Name){
  const v=a.advice?.fieldAgainst?.[b.label],pair=a.soloAgainst?.[b.label];
  if(!v||v.edge==='missing'||!pair||a.samples<100||Math.abs(pair.delta)<=pair.margin)return;
  const left=pair.delta<0;
  if((left&&v.edge==='here')||(!left&&v.edge==='other'))return;
  const [quick,field]=left?[a,b]:[b,a];
  const points=['fastDecile','p10','medianTime','p90','slowDecile'] as const;
  const gains=points.map(k=>Math.round(((field[k]??NaN)-(quick[k]??NaN))*1000));
  const fraction=(left?pair.faster:pair.slower)/a.samples;
  if(!gains.every(x=>x>=10)||fraction<.55)return;
  const speed=left?'This build':other;
  const favored=left?other:'This build';
  const detail=speed+' was faster in '+percent(fraction)+' of matched timing tests. Its lead averaged '+gains[0]+' ms in the fastest 10% and '+gains[4]+' ms in the slowest 10%.';
  const drivers=left?v.other:v.here;
  const condition=drivers?.includes('traffic')&&Object.values(field.advice?.skills??{})
    .filter(s=>s.purchase!=null&&!quick.ids.includes(s.purchase)&&s.opportunity!=null&&s.tags.includes('traffic'))
    // Lead with an unobserved opportunity, not an upgrade that already
    // triggered during the timing runs.
    .sort((x,y)=>Number(!!field.activations?.[x.form])-Number(!!field.activations?.[y.form])||
      (y.price??0)-(x.price??0))[0];
  const why=condition&&name?favored+' relies on traffic for '+name(condition.form)+' (estimated '+percent(condition.opportunity!)+' activation). Pick '+(left?'this build':other)+' if you expect fewer chances.':'The field model expects positioning and traffic to offset that time advantage.';
  return {detail,why,left};
}

export function comparisonNote(a:Row,b:Row,other:string,settings:Settings,name?:Name){
  if(!a.samples||a.samples!==b.samples)return;
  if(settings.goal==='time'){
    const v=a.advice?.fieldAgainst?.[b.label];
    if(!v||v.edge==='missing')return;
    const reserve=reserveChoice(a,b,other);
    if(reserve)return {title:'How stamina broke the tie',body:reserve,condition:''};
    const current=fieldVerdict(v,'this build',other);
    const conflict=timingConflict(a,b,other,name);
    const choice=timingChoice(a,b,name);
    if(choice)return {title:'Why the timing curve mattered',body:conflict?.detail??current.note,condition:choice};
    if(conflict)return {title:'Field estimate · '+current.title,body:conflict.detail,condition:conflict.why};
    const tests=v.scenarios&&scenarioRows(v.scenarios,settings.risk??'balanced',settings.debuffers,'this build',other,settings.pack);
    const change=tests?.hint??(v.edge!=='close'&&tests?.shape.concat(tests.pressure).find(t=>t.edge==='close'&&!t.current));
    const note=change?change.label+' · '+(change.edge==='close'?'too close to call':(change.slight?'slight edge for ':'favors ')+change.choice):'';
    return {title:current.title,body:current.note,condition:note};
  }
  const pair=a.against?.[b.label];
  if(!pair||!['solo','team'].includes(settings.goal))return;
  const team=settings.goal==='team';
  const interval=team?pair.team:pair.personal;
  const undecided=interval[0]<=0&&interval[1]>=0;
  const m=pair.changes;
  const personal=m.won-m.lost+m.fromAlly-m.toAlly;
  const allies=m.allyWon-m.allyLost+m.toAlly-m.fromAlly;
  const lead=personal+allies;
  const count=(x:number)=>Math.abs(x).toLocaleString()+(x>0?' more':' fewer');
  const gained=m.won+(team?m.allyWon:m.fromAlly),lost=m.lost+(team?m.allyLost:m.toAlly);
  const body=personal*allies<0?
    'You won '+count(personal)+' races and your teammates won '+count(allies)+'.':
    (team?'Your team':'Your runner')+' gained '+gained.toLocaleString()+' wins and lost '+lost.toLocaleString()+'.';
  const choice=winChoice(a,b,other,team);
  if(choice)return {title:choice.title,body:choice.note,condition:body};
  const splits=fieldContrasts(pair,a.samples);
  let condition=splits.length&&!splits.some(x=>x.clear)?'No clear change by field mix':'';
  if(pair.pace){
    const [quicker,slower,qChanges,sChanges]=pair.pace;
    const faster=quicker>=slower;
    const runs=faster?quicker:slower;
    if(runs>.5*a.samples){
      const flips=faster?qChanges:sChanges;
      condition=(faster?'This build':other)+' finished at least 10 ms sooner in '+runs.toLocaleString()+' races. The '+(team?'team':'runner')+' win result changed in '+flips.toLocaleString()+' of those.';
    }
  }
  return {title:(team?'Team':'Personal')+' WR '+(undecided?'too close to call':(team?lead:personal)>0?'higher':'lower'),body,condition};
}

type Name=(i:number)=>string;
function timing(a:Row,b:Row,other:string){
  const median=a.medianTime!=null&&b.medianTime!=null;
  const diff=median?a.medianTime!-b.medianTime!:(a.finishTime??0)-(b.finishTime??0);
  const peak=(a.fastDecile??0)-(b.fastDecile??0);
  const spread=(r:Row)=>r.p90!=null&&r.p10!=null?r.p90-r.p10:undefined;
  const range=spread(a)!=null&&spread(b)!=null?spread(a)!-spread(b)!:undefined;
  const main=median?'The typical finish':'The average finish';
  const pace=Math.abs(diff)<.005?main+' was within 5 ms of '+other+'.':
    main+' was '+ms(diff)+(diff<0?' faster':' slower')+' than '+other+'.';
  return {diff,peak,range,pace};
}

type Definitions=(id:number)=>SkillReference['branches']|undefined;

// Only describe a timing gate if every branch needs it. Avoid inferring
// a precise position from a percentile cutoff or an optional condition.
export function opportunity(branches:SkillReference['branches']|undefined){
  if(!branches?.length)return;
  const all=(pattern:RegExp)=>branches.every(b=>!!b.condition&&!b.condition.includes('@')&&pattern.test(b.condition));
  if(all(/\bis_lastspurt==1\b/)){
    if(all(/\bcorner==0\b/))return 'a straight in the last spurt';
    return 'the last spurt';
  }
  if(all(/\bnear_count>=?[1-9]/))return 'running in a crowd';
  if(all(/\b(?:all_corner_random|corner_random)==1/))return 'cornering';
  if(all(/\bstraight_random==1/))return 'a straight';
  if(all(/\bactivate_count_middle>=/))return 'chaining mid-race skills';
}

export function spurtBand(branches:SkillReference['branches']|undefined,size:number){
  if(branches?.length!==1||branches[0].precondition)return;
  const match=/^distance_type==\d+&is_lastspurt==1&corner==0&order_rate>=(\d+)&order_rate<=(\d+)$/.exec(branches[0].condition);
  if(!match)return;
  const first=Math.max(1,Math.round(size*(Number(match[1])/100))),last=Math.round(size*(Number(match[2])/100));
  if(first<=last&&last<=size)return {first,last};
}

function chase(first:number,last:number){
  const band=first===last?'position '+first:'positions '+first+'–'+last;
  return 'Needs '+band+' on a straight during the last spurt. '+(first>1?
    'Leading throughout also prevents activation. ':'');
}

// A lower observed win rate is a cost, even when the interval overlaps
// zero. Lead with the relevant objective and distinguish a real alternative
// from a timing or activation change that did not translate to wins.
function winChoice(a:Row,b:Row,other:string,team:boolean,added?:number,name?:Name,definitions?:Definitions):Summary|undefined{
  const pair=a.against?.[b.label];
  if(!pair||!a.samples||a.samples!==b.samples)return;
  const goal=team?'Team':'Personal',alt=team?'Personal':'Team';
  const primary=team?'team':'solo',secondary=team?'solo':'team';
  const delta=100*(a[primary]-b[primary])/a.samples,side=100*(a[secondary]-b[secondary])/a.samples;
  const source='Matched races';
  const gap=(n:number)=>Math.abs(n)<.005?'under 0.01':Math.abs(n).toFixed(2);
  const clear=(bounds:[number,number])=>bounds[0]>0||bounds[1]<0;
  const uncertain=!clear(team?pair.team:pair.personal);
  const otherClear=clear(team?pair.personal:pair.team);
  if(delta>=0){
    if(side>=0||delta===0)return;
    return {title:'Favor '+(team?'team wins':'this runner'),source,
      note:goal+' WR was '+gap(delta)+' pp higher than '+other+' while '+alt.toLowerCase()+' WR fell '+gap(side)+' pp. '+
        (uncertain?'The lead is too close to call. ':'')+(otherClear?'Choose '+other+' if '+alt.toLowerCase()+' wins matter more.':'The '+alt.toLowerCase()+' difference is uncertain.')};
  }
  const loss=goal+' WR was '+gap(delta)+' pp below '+other+(uncertain?', too close to call. ':'. ');
  const stick=uncertain?'No clear reason to switch from '+other+'.':'Favor '+other+' for '+goal.toLowerCase()+' wins.';
  const split=fieldContrasts(pair,a.samples).find(g=>g.clear&&g.delta>0&&g.rest<0);
  if(split){
    // Interpolate only between the two actually observed strata. The
    // crossover is a sensitivity check, never a forecast of the next field.
    const cut=Math.round(-100*split.rest/(split.delta-split.rest));
    return {title:split.label,source,note:loss+'It gained '+gap(split.delta)+' pp in that matchup and lost '+gap(split.rest)+
      ' pp elsewhere. If those rates hold, it pulls ahead when that matchup exceeds about '+cut+'% of races.'};
  }
  if(side>0)return {title:team?'More personal wins':'More team wins',source,
    note:loss+alt+' WR rose '+gap(side)+' pp. '+(otherClear?'Choose this if '+alt.toLowerCase()+' wins matter more.':
      (uncertain?'That gain is uncertain too. ':'That gain is uncertain. ')+stick)};
  if(a.empty!=null&&b.empty!=null&&a.empty<b.empty&&(pair.exhaustion?.[1]??1)<0)
    return {title:'Lower exhaustion risk',source,note:loss+'Pick this if running out of HP worries you. It happened in '+
      (100*a.empty/a.samples).toFixed(1)+'% of races versus '+(100*b.empty/b.samples).toFixed(1)+'% for '+other+'.'};
  if(!team&&Math.abs(side)<.05&&delta<=-.1&&pair.changes.allyWon>pair.changes.allyLost){
    const allies=pair.changes.allyWon-pair.changes.allyLost+pair.changes.toAlly-pair.changes.fromAlly;
    if(allies>0)return {title:'Teammates covered the gap',source,
      note:loss+'Teammates won '+allies.toLocaleString()+' more races, leaving team WR within 0.05 pp. '+stick};
  }
  const {peak,range}=timing(a,b,other);
  if(added&&name&&spurtBand(definitions?.(added),9)){
    const w=a.spurtWindows?.find(w=>w.id===added&&w.samples===a.samples);
    if(w)return {title:'A chance to catch the leader',source,
      note:loss+name(added)+' needs positions '+w.first+'–'+w.last+' on a last-spurt straight. The runner stayed too far back in '+
        percent(w.behind/w.samples)+' of races. '+stick};
  }
  if(uncertain&&a.fastDecile!=null&&b.fastDecile!=null&&peak<=-.008)
    return {title:'Faster peak, fewer wins',source,note:loss+'Pick this for peak speed. Its fastest 10% averaged '+ms(peak)+' quicker, but that did not translate to more wins.'};
  if(uncertain&&range!=null&&range<=-.05)
    return {title:'More predictable finishes',source,note:loss+'The middle 80% of finishes spanned '+ms(range)+' less time. Choose this for consistency. '+stick};
  if(pair.pace&&pair.pace[1]>a.samples/2)
    return {title:'Slower in most races',source,
      note:loss+other+' finished at least 10 ms sooner in '+percent(pair.pace[1]/a.samples)+' of races. '+stick};
  const flips=pair.changes,won=flips.won+(team?flips.allyWon:flips.fromAlly),lost=flips.lost+(team?flips.allyLost:flips.toAlly);
  return {title:uncertain?'No clear advantage':'Prefer '+other,source,
    note:loss+'On the same draws it gained '+won.toLocaleString()+' wins and gave up '+lost.toLocaleString()+'. '+stick};
}

function measured(a:Row,b:Row,other:string,team:boolean,name:Name,added?:number,removed?:number,definitions?:Definitions):Summary{
  const choice=winChoice(a,b,other,team,added,name,definitions);
  if(choice)return choice;
  const pair=a.against![b.label],n=a.samples;
  const primary=team?'team':'solo';
  const delta=100*(a[primary]-b[primary])/n;
  const interval=team?pair.team:pair.personal;
  const uncertain=interval[0]<=0&&interval[1]>=0;
  const source='Matched races';
  const goal=team?'team wins':'personal wins';
  const result=uncertain?'No clear winner on '+goal+'.':
    'Compared with '+other+', this build '+(delta>0?'gained ':'lost ')+Math.abs(delta).toFixed(1)+' pp in '+(team?'team':'personal')+' win rate.';
  // A subgroup can suggest a matchup. It cannot isolate the effect of a single skill.
  const pressure=fieldContrasts(pair,n).find(g=>g.clear&&g.delta>0&&g.delta>g.rest);
  if(pressure)return {title:pressure.label,source,
    note:'Consider this if you expect that lineup. It gained '+signs(pressure.delta)+' pp over '+other+' in '+pressure.n.toLocaleString()+' races, versus '+signs(pressure.rest)+' pp in the rest.'};
  const {pace,range,peak,diff}=timing(a,b,other);
  if(a.empty!=null&&b.empty!=null&&a.empty<b.empty&&(pair.exhaustion?.[1]??1)<0)
    return {title:'More stamina in reserve',source,note:'Pick this to reduce exhaustion. It ran out of HP in '+(100*a.empty/n).toFixed(1)+'% of races, down from '+(100*b.empty/n).toFixed(1)+'% for '+other+'. '+result};
  if(range!=null&&range<=-.05&&Math.abs(diff)<.03)
    return {title:'More consistent finishes',source,note:'The middle 80% of finishes covered '+ms(range)+' less time than '+other+'. '+result};
  // The comparison is between complete purchases, even if one swap is highlighted.
  const hits=(r:Row,k?:number)=>k!=null&&r.activations?.[k]!=null?r.activations[k]/n:undefined;
  const gain=hits(a,added),loss=hits(b,removed);
  const when=added&&definitions?opportunity(definitions(added)):undefined;
  const instead=removed&&definitions?opportunity(definitions(removed)):undefined;
  const band=added?spurtBand(definitions?.(added),9):undefined;
  if(band&&band.first>1&&added&&gain!=null&&gain<=1){
    const sample=a.spurtWindows?.find(w=>w.id===added&&w.samples===n);
    const misses=sample&&sample.behind+sample.ahead>0
      ?' It stayed too far back in '+percent(sample.behind/n)+' of races and too far ahead in '+percent(sample.ahead/n)+'. '
      :' Leading throughout also prevents activation. ';
    return {title:'A chance to catch the leader',source,
      note:name(added)+' activated in '+percent(gain)+' of races. It needs positions '+band.first+'–'+band.last+' on a straight during the last spurt.'+misses+result};
  }
  if(when&&instead&&when!==instead&&added&&removed&&gain!=null&&loss!=null&&gain<=1&&loss<=1&&Math.abs(gain-loss)>.025){
    const title=when==='running in a crowd'?'A bet on traffic':'Plan for '+when;
    return {title,source,note:name(added)+' activated in '+percent(gain)+' of races. '+other+' relies on '+instead+' for '+name(removed)+' ('+percent(loss)+'). '+result};
  }
  if(gain!=null&&loss!=null&&added&&removed&&gain<=1&&loss<=1&&gain-loss>=.045)
    return {title:'More chances to activate',source,
      note:name(added)+' triggered in '+percent(gain)+' of races, compared with '+percent(loss)+' for '+name(removed)+' in '+other+'. '+result};
  if(a.fastDecile!=null&&b.fastDecile!=null&&peak<=-.008&&diff>=-.005)
    return {title:'Aim for a stronger peak',source,note:'The best 10% of finishes were '+ms(peak)+' faster than '+other+'. '+pace+' '+result};
  if(a.activations&&b.activations&&n>=500){
    const changes=Object.entries(a.activations).flatMap(([key,hits])=>{
      const base=b.activations?.[+key];
      if(base==null||hits>n||base>n)return [];
      const diff=(hits-base)/n;
      return Math.abs(diff)>=.025?[{id:+key,diff}]:[];
    }).sort((l,r)=>r.diff-l.diff);
    const change=changes[0];
    if(change)return {title:change.diff>0?'More chances for '+name(change.id):'A tradeoff in activation',source,
      note:name(change.id)+' triggered '+(change.diff>0?'more':'less')+' often ('+signs(change.diff*100)+' pp) than in '+other+'. '+result};
  }
  return {title:uncertain?'Another close contender':delta>0?'Stronger for '+goal:'Fewer '+goal,note:pace+' '+result,source};
}

function trafficRequirement(branches:SkillReference['branches']|undefined){
  if(!branches?.length)return;
  const all=(pattern:RegExp)=>branches.every(b=>{
    const rule=[b.precondition,b.condition].join('&');
    return !rule.includes('@')&&pattern.test(rule);
  });
  if(all(/\border_rate_out50_continue==1\b/)){
    const calm=all(/\btemptation_count==0\b/)?' without rushing':'';
    return 'staying toward the back'+calm;
  }
  if(all(/\bnear_count>=?[1-9]/))return 'running in a crowd';
  if(all(/\border==1\b/))return 'being in the lead';
}

function custom(a:Row,b:Row,other:string,settings:Settings,name:Name,definitions?:Definitions):Summary{
  const field=a.advice?.fieldAgainst?.[b.label],scenario=field?.scenarios;
  const {diff,peak,range,pace}=timing(a,b,other);
  const source='Field estimate';
  const verdict=field&&field.edge!=='missing'?fieldVerdict(field,'this build',other):undefined;
  const reserve=reserveChoice(a,b,other);
  if(reserve&&a.advice?.reserveTie?.against===b.label)return {title:'Faster with less risk',note:reserve,source};
  const fieldNote=verdict?.title?verdict.title+'.':'';
  const conflict=timingConflict(a,b,other,name);
  const choice=timingChoice(a,b,name);
  if(choice&&a.advice?.paceTie?.against===b.label)
    return {title:'Faster across the curve',note:choice,source};
  if(conflict?.left)return {title:'Faster baseline pace',note:conflict.detail+' '+conflict.why,source};
  if(scenario&&field.edge!=='here'){
    const check=scenarioRows(scenario,settings.risk??'balanced',settings.debuffers,'This build',other,settings.pack);
    const change=[...check.shape,...check.pressure,...check.priority].find(s=>!s.current&&s.edge==='here');
    if(change)return {title:change.label,note:'With this setting the model gives this build '+(change.slight?'a slight edge':'the edge')+' over '+other+(change.reason?' because of '+change.reason:'')+'. '+pace,source};
    const tie=[...check.shape,...check.pressure].find(s=>!s.current&&s.edge==='close');
    if(field.edge==='other'&&tie&&diff<-.005)
      return {title:'Speed if the field changes',note:pace+' '+other+' has '+(field.slight?'a slight':'an')+' edge in the expected field, but the model sees a tie with “'+tie.label+'”.',source};
  }
  const x=a.advice?.endurance,y=b.advice?.endurance;
  if(x&&y){
    const k=settings.debuffers??Math.min(2,x.estimates.length-1);
    const saved=y.estimates[k]-x.estimates[k];
    if(Number.isFinite(saved)&&saved>=Math.max(.05,x.errors?.[k]??x.typicalError)){
      const title=k===0?'No debuffers':k+' debuffer'+(k===1?'':'s');
      return {title:'Stamina cover · '+title,source,note:'If you expect this pressure, estimated exhaustion falls from '+percent(y.estimates[k])+' with '+other+' to '+percent(x.estimates[k])+'. '+pace};
    }
  }
  const skills=Object.values(a.advice?.skills??{});
  const conditional=skills.filter(s=>s.purchase!=null&&!b.ids.includes(s.purchase)&&s.opportunity!=null&&s.tags.includes('traffic'))
    .sort((l,r)=>(r.price??0)-(l.price??0))[0];
  if(conditional&&field?.here?.includes('traffic')){
    const rate=conditional.opportunity!;
    const front=conditional.front,late=conditional.late;
    const split=front!=null&&late!=null&&Math.abs(front-late)>=Math.max(.1,conditional.typicalError??0);
    const mix=split
      ?' Estimated activation is '+percent(late)+' in closer-heavy fields and '+percent(front)+' in front-heavy fields.'
      :' Estimated activation is '+percent(rate)+' in this field.';
    const requirement=trafficRequirement(definitions?.(conditional.form));
    const label=name(conditional.form);
    const band=spurtBand(definitions?.(conditional.form),conditional.fieldSize??9);
    if(band&&band.first>1)return {title:'A chance to catch the leader',source,
      note:label+' needs positions '+band.first+'–'+band.last+' on a straight during the last spurt. Leading or trailing outside that range the whole time prevents activation.'+mix};
    const depends=requirement?label+' depends on '+requirement+'.':label+' depends on race position.';
    const title=split?(front>late?'More chances in a front-heavy field':'More chances in a closer-heavy field'):'A bet on traffic';
    return {title,note:depends+mix+' '+pace,source};
  }
  if(diff<-.005&&a.fastDecile!=null&&b.fastDecile!=null&&peak<=-.025)
    return {title:'Faster typical and peak finishes',note:pace+' The best 10% were '+ms(peak)+' faster too. '+fieldNote,source:'Timing runs'};
  const links=skills.flatMap(s=>{
    const opp=b.advice?.skills?.[s.form];
    if(!s.chain||s.opportunity==null||opp?.opportunity==null)return [];
    return [{s,before:opp.opportunity,gain:s.opportunity-opp.opportunity}];
  }).sort((l,r)=>r.gain-l.gain);
  const chain=links[0];
  if(chain&&chain.gain>=Math.max(.05,chain.s.typicalError??0))
    return {title:'More reliable skill chain',note:'These purchases raise the estimated chance of triggering '+name(chain.s.form)+' from '+percent(chain.before)+' with '+other+' to '+percent(chain.s.opportunity!)+'. '+pace,source};
  if(range!=null&&range<=-.02)return {title:'More consistent finishes',note:'The middle 80% of finishes span '+ms(range)+' less than '+other+'. '+pace,source:'Timing runs'};
  if(a.fastDecile!=null&&b.fastDecile!=null&&peak<=-.006)
    return {title:'Higher upside',note:'The best 10% averaged '+ms(peak)+' faster than '+other+'. '+pace,source:'Timing runs'};
  if(a.slowDecile!=null&&b.slowDecile!=null&&b.slowDecile-a.slowDecile>=.006)
    return {title:'Better on difficult runs',note:'Even the slowest 10% averaged '+ms(b.slowDecile-a.slowDecile)+' faster than '+other+'. '+pace,source:'Timing runs'};
  return {title:fieldNote?verdict!.title:diff<-.005?'Faster typical finish':'Comparable pace',note:pace+' '+(verdict?.note??''),source};
}

type Purchase=Row&{evolved:number[]};
type Exchange=ReturnType<typeof skillExchanges>;
type Card={rival:number;reference:string;added?:number;removed?:number;extra?:number;lower?:number;changes:number;reason?:Summary};

type ExchangeArgs=Parameters<typeof skillExchanges>;

/** Default references minimize the number of changed skill families, unless
 * the player needs a reason to pass over the higher win rate. */
export function buildCards(rows:Purchase[],settings:Settings,name:Name,definitions:Definitions,
                           options:ExchangeArgs[2],owned:number[],families:ExchangeArgs[4]):Card[]{
  if(rows.length<2)return [];
  const explained=new Set<string>(),notes=new Set<string>(),featured=new Set<number>();
  const primary=settings.goal==='team'?'team':'solo';
  const leading=settings.goal==='time'?0:rows.reduce((best,r,k)=>r[primary]>rows[best][primary]?k:best,0);
  return rows.map((row,i)=>{
    const choices=settings.goal!=='time'&&row[primary]<rows[leading][primary]?[leading]:
      i===0?[1]:rows.slice(0,i).map((_,k)=>k);
    const candidates=choices.filter(k=>{
      const label=rows[k].label;
      const edge=row.advice?.fieldAgainst?.[label]?.edge;
      return settings.goal==='time'?!!edge&&edge!=='missing':!!row.against?.[label];
    });
    const peers=(candidates.length?candidates:choices).map(rival=>({rival,swap:skillExchanges(rows[rival],row,options,owned,families)}));
    const novel=(s:Exchange)=>Number(s.lines.some(l=>l.first!=null&&(l.delta??1)>0&&!featured.has(l.first)));
    const {rival,swap}=peers.sort((a,b)=>a.swap.lines.length-b.swap.lines.length||
      novel(b.swap)-novel(a.swap)||a.swap.changes-b.swap.changes||a.rival-b.rival)[0];
    return describeExchange(row,rows[rival],rival,swap,settings,name,definitions,i,featured,explained,notes);
  });
}

/** Compare only the chosen pair, independently of the surrounding options. */
export function comparisonCard(rows:Purchase[],index:number,target:Purchase,settings:Settings,name:Name,
                               definitions:Definitions,options:ExchangeArgs[2],owned:number[],families:ExchangeArgs[4]){
  const row=rows[index];
  if(!row||row.label===target.label)return;
  return describeExchange(row,target,rows.indexOf(target),skillExchanges(target,row,options,owned,families),
    settings,name,definitions,index);
}

function describeExchange(row:Purchase,other:Purchase,rival:number,swap:Exchange,settings:Settings,
                          name:Name,definitions:Definitions,i:number,featured=new Set<number>(),
                          explained=new Set<string>(),notes=new Set<string>()):Card{
  const label=rival<0?'My Build':'Build '+(rival+1);
  const gains=swap.lines.filter(l=>l.first!=null&&(l.delta??1)>0);
  const losses=swap.lines.filter(l=>l.second!=null&&(l.delta??-1)<0);
  const incoming=i<2?gains[0]:gains.find(l=>l.second==null&&!featured.has(l.first!))??
    gains.find(l=>!featured.has(l.first!))??gains.find(l=>l.second==null)??gains[0];
  const outgoing=i<2?losses[0]:losses.find(l=>l.first==null)??losses[0];
  const added=incoming?.first??(outgoing?undefined:swap.lines[0]?.first);
  const extra=swap.lines.length===3&&gains.length===2&&gains.every(l=>!l.second)&&outgoing&&!outgoing.first
    ?gains.find(l=>l!==incoming)?.first:undefined;
  if(added)featured.add(added);
  if(extra)featured.add(extra);
  const lower=outgoing?.first;
  const removed=outgoing?.second??incoming?.second??swap.lines[0]?.second;
  const reason=tradeoff(row,other,label,settings,name,added,removed,definitions);
  const detail=i>1&&reason&&settings.goal==='time'&&added&&row.advice?.fieldAgainst?.[other.label]?.edge!=='missing'
    ?checkoutDetail(row,other,swap,added,name,reason,definitions):undefined;
  let summary=detail??reason;
  if(summary&&settings.goal==='time'){
    // If the same explanation still fits multiple rows, surface the
    // actual difference between the checkouts, even when it is small.
    const key=summary.title;
    if(i>1&&(notes.has(summary.note)||!detail&&explained.has(key))&&row.advice?.fieldAgainst?.[other.label]?.edge==='close'){
      const pair=row.soloAgainst?.[other.label];
      const title=added&&removed?name(added)+' instead of '+name(removed):added?'Add '+name(added):removed?'Drop '+name(removed):'Similar pace';
      const matched=pair&&Math.abs(pair.delta)>pair.margin
        ?' It finished faster in '+percent(pair.faster/row.samples)+' of matched timing runs.':'';
      summary={title,note:timing(row,other,label).pace+matched,source:'Timing runs'};
    }
    explained.add(key);
    notes.add(summary.note);
  }
  return {rival,reference:label,added,removed,extra,lower,changes:swap.lines.length,reason:summary};
}

function checkoutDetail(a:Row,b:Row,swap:Exchange,added:number,name:Name,fallback:Summary,definitions:Definitions):Summary|undefined{
  const skill=a.advice?.skills[added];
  if(!skill||!a.advice||skill.tags.includes('unavailable'))return;
  const {diff,peak}=timing(a,b,'');
  const median=a.medianTime!=null&&b.medianTime!=null;
  const pace=Math.abs(diff)<.005?(median?'Typical':'Average')+' finishes were within 5 ms.':
    (median?'The typical':'The average')+' finish was '+ms(diff)+(diff<0?' faster.':' slower.');
  const tags=skill.tags;
  const subject=name(added);
  const tier=swap.lines.find(l=>l.first&&l.second&&l.delta!=null&&l.delta<0);
  const refund=swap.priced&&tier?.first&&tier.second&&tier.first!==added?-(tier.delta??0):0;
  const chain=Object.values(a.advice.skills).flatMap(s=>{
    const before=b.advice?.skills[s.form]?.opportunity;
    if(!s.chain||before==null||s.opportunity==null||Math.abs(s.opportunity-before)<Math.max(.05,s.typicalError??0))return [];
    return [{form:s.form,before,after:s.opportunity}];
  }).sort((x,y)=>Math.abs(y.after-y.before)-Math.abs(x.after-x.before))[0];
  const source='Field estimate';
  const field=a.advice.fieldAgainst?.[b.label];
  // Preserve meaningful reversals and stamina warnings. A different shopping
  // list alone is not evidence that an individual skill caused a timing gap.
  if(!field||field.edge==='other'||field.edge==='missing'||fallback.title.startsWith('Stamina cover'))return;
  const split=skill.front!=null&&skill.late!=null&&Math.abs(skill.front-skill.late)>=Math.max(.1,skill.typicalError??0);
  const mix=split?' Estimated activation is '+percent(skill.late!)+' in closer-heavy fields and '+percent(skill.front!)+' in front-heavy fields. ':'';
  if(skill.opportunity!=null&&skill.first!=null&&skill.last!=null&&tags.includes('rank')){
    const band=spurtBand(definitions(added),skill.fieldSize??9);
    if(band&&band.first>1)return {title:'A chance to catch the leader',source,
      note:subject+' has an estimated '+percent(skill.opportunity)+' activation rate. '+chase(band.first,band.last)+pace};
    const rank=skill.first===skill.last?'position '+skill.first:skill.first===1?'a place in the top '+skill.last:'positions '+skill.first+'–'+skill.last;
    const mid=skill.windows?.length&&skill.windows.every(([,end])=>end<=(skill.lateStart??0));
    return {title:split?(skill.late!>skill.front!?'More chances against closers':'More chances against leaders'):'A bet on race position',
      source,note:subject+' needs '+rank+(mid?' before late race':'')+' (estimated '+percent(skill.opportunity)+' activation).'+(mix||' ')+pace};
  }
  if(swap.lines.length===3&&swap.lines.filter(l=>l.first!=null&&!l.second&&a.advice?.skills[l.first]?.tags.includes('corner')).length===2){
    const drop=swap.lines.find(l=>l.first==null&&l.second!=null)?.second;
    const giveUp=drop&&b.advice?.skills[drop]?.tags.includes('finish')?'Trade late speed for two corner boosts. ':'';
    return {title:'Stack corner boosts',source:'Timing runs',note:giveUp+pace};
  }
  if(chain){
    const change=chain.after>chain.before?'rises':'falls';
    const odds='Estimated activation for '+name(chain.form)+' '+change+' from '+percent(chain.before)+' to '+percent(chain.after)+'. ';
    if(refund>0&&tier?.first&&tier.second&&swap.lines.length===2)return {
      title:'Trade a tier for '+subject,source,note:'Take '+name(tier.first)+' over '+name(tier.second)+'. '+odds+pace};
    const title=tags.includes('corner')&&tags.includes('velocity')?'More speed on corners':tags.includes('straight')&&tags.includes('velocity')?'More speed on straights':
      change==='rises'?'A stronger skill chain':'A less reliable skill chain';
    return {title,source,note:odds+pace};
  }
  const peakNote=a.fastDecile!=null&&b.fastDecile!=null&&Math.abs(peak)>=.01
    ?' The fastest 10% averaged '+ms(peak)+(peak<0?' faster.':' slower.'):'';
  if(refund>0&&tier?.first&&tier.second&&swap.lines.length===2){
    const trade='Take '+name(tier.first)+' instead of '+name(tier.second)+' to fit '+subject+'.';
    if(split)return {title:skill.late!>skill.front!?'More chances against closers':'More chances against leaders',
      source,note:trade+mix+pace};
    const ability=tags.includes('velocity')?tags.includes('corner')?'Speed on corners':tags.includes('straight')?'Speed on straights':'A different speed boost':
      tags.includes('accel')?'Acceleration':subject;
    return {title:ability,source:'Timing runs',note:trade+' '+pace+peakNote};
  }
  if(peakNote&&Math.abs(diff)<.005)return {title:peak<0?'More upside at similar pace':'Similar pace, lower peak',source:'Timing runs',note:pace+peakNote};
  return;
}

export function tradeoff(a:Row,b:Row|undefined,other:string,settings:Settings,name:Name,added?:number,removed?:number,definitions?:Definitions):Summary|undefined{
  if(!b||a.label===b.label||!a.samples||a.samples!==b.samples)return;
  if(settings.goal==='time'&&a.advice&&a.finishTime!=null&&b.finishTime!=null)
    return custom(a,b,other,settings,name,definitions);
  if((settings.goal==='team'||settings.goal==='solo')&&a.against?.[b.label])
    return measured(a,b,other,settings.goal==='team',name,added,removed,definitions);
  return;
}
