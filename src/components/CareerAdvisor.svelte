<script lang="ts">
  import {onMount,tick} from 'svelte';
  import {api} from '../api';
  import {canUseSavedTeams,needsOpponentUpdate,opponentProvider,availabilityLabel,skippedSkills,type SkillAvailability,type OpponentCache} from '../data/advisor-download';
  import {getSkillReference,skillName,skillSummary,type ReferenceData} from '../data/reference';
  import {skillIconKey} from '../data/game-icons';
  import AdvisorCustom from './AdvisorCustom.svelte';
  import UmaScreenshotImport from './UmaScreenshotImport.svelte';
  import type {UmaBuild} from '../sandbox/model';
  import {tier,customRunner,advisorSession,type SandboxRunner} from '../data/advisor-custom';
  import Portrait from './SimulatorPortrait.svelte';
  import AdvisorOpponents, {type FieldReport,type OpponentSample} from './AdvisorOpponents.svelte';
  import GameIcon from './GameIcon.svelte';
  import SimSymbol from './SimSymbol.svelte';
  import {skillFamilies,shopView,type ShopScope,type ShopStatus,selectTier,selectForm,buildForms,shopBudget,raceFitFirst,cheaperBoost,fundedSwap,type SameBoost,type Choice,type Evolution,type SkillFamily} from '../data/advisor-shop';
  import AdvisorSkills from './AdvisorSkills.svelte';
  import AdvisorSkillMeters from './AdvisorSkillMeters.svelte';
  import SkillDefinitionPopover from './SkillDefinitionPopover.svelte';
  import AdvisorChanges from './AdvisorChanges.svelte';
  import AdvisorImpact from './AdvisorImpact.svelte';
  import AdvisorSoloOptions from './AdvisorSoloOptions.svelte';
  import AdvisorFieldPreview from './AdvisorFieldPreview.svelte';
  import AdvisorSoloReview from './AdvisorSoloReview.svelte';
  import {fieldContribution,fieldVerdict,frequency,trialEvidence,strengthChoice,type Strength,pressureChoice,debufferLabel,fieldRiskRange,rivalRange,maxDebuffers,packSlots,packSetup,selectedSlots,type FieldPreview,type Advice,type Combination,type Pack,type Risk,type SoloCheck,type SoloMatch,type Swap} from '../data/advisor-solo';
  import {impactHelp,impactText,savedFieldRanks,type SavedPilot,buildUsage,fieldSummary,fieldOrder,isFieldOrder,type FieldRank,buildAverages,impactLabel,impactQuestions,uncertain,activeRate,formScore,hasImpact,recoveryValue,recoveryNote,recoveryUpgrade,type Estimate,type SearchScore as Score} from '../data/advisor-impact';

  export let reference:ReferenceData;
  export let token:string;
  export let revision:string;
  export let captureEnabled=true;
  export let openCollection:()=>void;
  let mounted=false,loadedRevision='';
  type Edits={stats?:Record<string,number>;budget?:number;fast?:boolean;fans?:number;strategy?:number;aptitudes?:Record<string,string>};
  type Uma={fans:number;aptitudes?:Record<string,string>;cardId:number;charaId:number;stats:Record<string,number>;skills:{id:number}[]};
  type Shop={sameBoosts?:SameBoost[];career?:string;initialGold?:number[];sandbox?:boolean;modified?:boolean;owned:number[];evolving?:boolean;options:Evolution[];pending?:boolean;progress:{id:number;gold:number;met:boolean|null}[];key:string;at:string;budget:number;fast:boolean;choices:Choice[];focal:{uma:Uma;distance:string;surface:string;strategy:number;strategyAptitude:string}};
  import AdvisorDownload, {type Transfer} from './AdvisorDownload.svelte';
  import AdvisorAces,{type Ace} from './AdvisorAces.svelte';
  import AdvisorRole,{roleOrder,roleColors} from './AdvisorRole.svelte';
  type Field=OpponentCache&{skillIds:number[];hasRecords:boolean;roles?:boolean;teamStyles:number[][];source:string;count:number;available:number;sample:number;snapshot:string;styles:Record<number,number>;observed:Record<number,number>;digest:string;rejected:Record<string,number>;missing:Record<number,number>;skillStatus?:Record<number,SkillAvailability>};
  type Matchup={styles:number[];team:number;solo:number;points:number;n:number};
  type Bounds=[number,number];
  import {typicalHelp,peakHelp} from '../data/advisor-finishes';
  import {buildCards,comparisonCard} from '../data/advisor-tradeoffs';
  import {balancedAce, type ComparisonStats, type WinChanges, type Rematch} from '../data/advisor-changes';
  type Gap={changes?:WinChanges;gained?:number;lost?:number;leader:string;delta:number;margin:number;bounds?:Bounds};
  type Row=import('../data/advisor-changes').FinishProfile & {screenRaces?:number;soloAgainst?:Record<string,SoloMatch>;advice?:Advice;slowDecile?:number;against?:Record<string,ComparisonStats>;fastDecile?:number;normalTime?:number;normalEmpty?:number;triggerTime?:Record<number,number>;gap?:Gap;personal?:{gained:number;lost:number;interval:Bounds};finishTime?:number;fullSpurt?:number;lineup:number[];matchups:Matchup[];breakdown?:Record<string,number>;expectedActivations?:number;maximum?:number;rates?:Record<number,number>;value:number;se:number;delta:number;samples:number;evolved:number[];panels:{delta:number;interval:[number,number]|null}[];label:string;team:number;solo:number;cost:number;ids:number[];interval:[number,number]|null;gained:number;lost:number;mean:number;activations:Record<number,number>|null;empty:number|null};
  type SavedSelection=Pick<Options,'shop'|'ids'|'allies'|'edits'|'locked'|'excluded'|'keepGold'|'style'|'acePreferences'|'n'|'fullField'|'optimize'|'fieldMode'|'role'|'goal'|'kind'|'stress'|'debuffers'|'pack'|'risk'|'strength'|'lineup'|'fieldSize'|'allyCount'|'mood'|'randomMood'|'searchMode'|'budget'>;
  type State={packPreview?:FieldPreview|null;selection?:SavedSelection|null;incomplete?:boolean;event:string;evolutionUsage:Record<number,{total:number;gold:number;evolved:number}>;events:{cached:boolean;key:string;name:string;courseId:number}[];compatible:{total:number;new:number;changed:number;eventOnly?:number[];unsupported:number[];status?:Record<number,SkillAvailability>;bundled:boolean};shop:Shop|null;roster:Ace[];rosterAt?:string|null;guests:Ace[];trials:Record<string,number[]>;pool:Field|null;engine:string;status:Job};
  import presets from '../sandbox/event-presets.json';
  type Course={courseId:number;weather:number;ground:number;season:number;time:number;grade:number};
  type Check={opponents?:FieldReport;full:number;n:number;teams?:number;empty?:number;items:(SoloCheck & {bounds?:Bounds;gained?:number;lost?:number})[]};
  let checks:Record<string,Check>={},openCheck='',impactBudget=20000;
  function checkKey(row:Row,budget:number,identity?:string){return identity+'-'+row.label+'-'+budget}
  type RematchProgress={id:string;done?:number;total?:number;stopping?:boolean};
  let rematchProgress:RematchProgress|undefined;
  async function pollRematch(id:string,stop=false){
    if(rematchProgress?.id!==id)return;
    if(stop)rematchProgress.stopping=true;
    try{
      const p=await api<RematchProgress>('advisor/rematch-progress',{id,stop},token);
      if(p.id===id&&rematchProgress?.id===id)
        rematchProgress={...p,done:Math.max(rematchProgress.done??0,p.done??0),stopping:rematchProgress.stopping};
    }catch{
      if(stop&&rematchProgress?.id===id)rematchProgress.stopping=false;
    }
    if(!stop&&alive&&rematchProgress?.id===id)window.setTimeout(()=>pollRematch(id),350);
  }
  async function rematch(labels:string[]){
    const id=crypto.randomUUID();
    busy='Rematching builds…';
    rematchProgress={id};
    window.setTimeout(()=>pollRematch(id),300);
    try{
      return await api<Rematch>('advisor/rematch',{labels,id,identity:finished?.identity},token);
    }finally{rematchProgress=undefined;busy=''}
  }
  async function checkPair(row:Row,pair:number[],budget:number){
    busy='Testing combination…';
    try{
      return await api<Combination>('advisor/impact',{ids:row.ids,label:row.label,identity:finished?.identity,budget,pair},token);
    }finally{busy=''}
  }
  async function checkSwap(row:Row,swap:number[]){
    busy='Testing replacement…';
    try{
      return await api<Swap>('advisor/impact',{ids:row.ids,label:row.label,identity:finished?.identity,budget:4096,swap},token);
    }finally{busy=''}
  }
  async function checkList(row:Row){
    const key=checkKey(row,impactBudget,finished?.identity);
    if(openCheck===key){openCheck='';reportSource='main';return}
    if(checks[key]){openCheck=key;reportSource='check';return}
    busy='Checking purchases…';error='';
    try{
      const result=await api<Check>('advisor/impact',{ids:row.ids,label:row.label,identity:finished?.identity,budget:impactBudget},token);
      checks[key]=result;openCheck=key;reportSource='check';
    }catch(e){error=String(e)}finally{busy=''}
  }
  type SearchField={fieldSize:number;allyCount:number;pack:Pack;lineup?:number[]};
  type Space={blocked?:number[];triggerOnly?:number[];minRaces:number;maxRaces:number;legal:string;atLeast?:boolean;eligible:number;limit:number;rate:number|null;budgets:Record<string,number>};
  type SearchReport=Pick<Space,'legal'|'atLeast'|'eligible'|'limit'>&{retested?:number;recombined?:number;initialDraws?:number;extraDraws?:number;refined?:number;conditioned?:boolean;matchedDraws?:boolean;closeRunner?:{label:string;leader:string;wins:number;seconds:number;places:number};sharedFinalists?:boolean;personalAnchor?:number[];training?:number;validation?:number;explanation?:number;perBuild?:number;screened:number;skills:number;pairs:number;feasiblePairs:number;pilotPairs:number;triples:number;targeted:number;exhaustive:boolean;agreement:'agree'|'split'|'tie'|null;model?:string;gain?:number;predictions?:number;proposed?:number;exchanges?:number};
  type Options={pilot?:SavedPilot;matchedComparison?:boolean;stress?:number;debuffers?:number;pack?:Pack;risk?:Risk;strength?:Strength;fieldSize?:number;allyCount?:number;lineup?:number[];pilotRules?:{locked:number[];excluded:number[]};expectation?:{size?:number;outfits:number;mix:number[];known?:number;blocked?:number[]};opponents?:FieldReport;searchMode?:string;search?:SearchReport;fullField?:boolean;coverage?:{training:number;finalists:number;eligible:number};keepGold?:number[];searchGold?:number[];role?:'ace'|'debuffer';buildOrder?:string[];sandbox?:boolean;acePreferences?:(number|null|'auto')[];category?:string|null;snapshot:string|null;source:string|null;auto?:boolean;kind?:string;preset?:string;style?:number;edits?:Edits;locked?:number[];excluded?:number[];course:Course;event:string;goal:string;budget:number;optimize:boolean;mood:number;fieldMode:string;randomMood:boolean;shop:string;ids:number[];allies:string[];field:string;n:number;engine:string};
  type Job={recovered?:boolean;execution?:{cpu?:number;gpu?:number;reference?:number};preliminary?:Pick<Row,"cost"|"value"|"team"|"solo"|"samples"|"ids"|"evolved">[];seconds?:number;phase:string;stage?:string;scored?:number;count?:number;message?:string;done?:number;total?:number;rows?:Row[];scores?:Record<number,Score>;identity?:string;params?:Options};
  let course:Course={courseId:10504,weather:1,season:1,ground:1,time:2,grade:100};
  const searchModes=[['quick','Quick'],['thorough','Thorough'],['custom','Custom']] as const;
  type SearchMode=typeof searchModes[number][0];
  let searchMode:SearchMode='thorough',customRaces='200,000';
  function raceCountInput(text:string){
    const digits=text.trim();
    return /^([0-9]+|[0-9]{1,3}(,[0-9]{3})+)$/.test(digits)?Number(digits.replaceAll(',','')):NaN;
  }
  function duration(seconds:number){
    if(seconds<60)return seconds.toFixed(1)+' s';
    if(seconds<3600)return Math.ceil(seconds/60)+' min';
    return (seconds/3600).toFixed(1)+' h';
  }
  let space:Space|undefined,spaceTimer:number,spaceRevision=0;
  function countSpace(s:Shop|undefined,edits:Edits,locked:number[],excluded:number[],keepGold:number[],goal:string,pause:boolean,mood:number,field?:SearchField){
    window.clearTimeout(spaceTimer);
    const revision=++spaceRevision;
    if(pause)return;
    space=undefined;
    if(!s||s.evolving||s.sandbox&&!s.choices.length)return;
    spaceTimer=window.setTimeout(async()=>{
      try{
        const info=await api<Space>('advisor/search-space',{shop:s.key,edits,locked,excluded,keepGold,goal,mood,...field},token);
        if(alive&&revision===spaceRevision)space=info;
      }catch{
        // A shop switch can invalidate an outstanding preview. Full
        // validation runs again on the server before the search starts.
      }
    },120);
  }
  function legalCount({legal,atLeast}:Pick<Space,'legal'|'atLeast'>){return atLeast?'1 trillion+':BigInt(legal).toLocaleString()}
  const defaultGoal='solo';
  let event='cm23',kind='cm',goal=defaultGoal,preset='cm-2026-12-05',mood=5;
  let stress=0,pack:Pack='mixed',risk:Risk='balanced',strength:Strength='typical';
  let slots=packSlots(),allyCount=2;
  let debuffers:number|undefined;
  $: timeTrial=goal==='time';
  const drainHint='Auto uses a mix of opponents. A debuffer count changes how the search values stamina. For a fixed hit at halfway, choose HP drain. White debuffs typically drain 1% of max HP and gold debuffs 3%.';
  function changePressure(value:string){
    ({stress,debuffers}=pressureChoice(value,maxDebuffers(slots.length+1,allyCount)));
  }
  $: trialStress=timeTrial&&Number.isInteger(stress)&&stress>=0&&stress<=30?stress:0;
  const timeLabel=(s:number)=>Math.floor(Math.round(s*1000)/60000)+':'+((Math.round(s*1000)%60000)/1000).toFixed(3).padStart(6,'0');
  let role:'ace'|'debuffer'='ace';
  let finished:Job|undefined;
  type FormStats={gold:number;evolved:number;delta:number;se:number;gained:number;lost:number;bounds?:[number,number]};
  type FormTest={opponents?:FieldReport;n:number;teams?:number;stats:Record<string,FormStats>};
  let keepGold:number[]=[],testingForm=0;
  let formPairs=4096;
  let formTests:Record<number,FormTest&{context:string}>={};
  let formError='',failedForm=0;
  function formBounds(s:FormStats):[number,number]{
    return s.bounds??[s.delta-1.96*s.se,s.delta+1.96*s.se];
  }
  function contextKey(options:object,selection:number[],keep:number[],id:number){
    return JSON.stringify([options,[...selection].sort((a,b)=>a-b),keep.filter(i=>i!==id)]);
  }
  async function testForms(id:number){
    if(busy||running)return;
    testingForm=id;busy='Comparing evolution…';formError='';
    const context=contextKey(raceOptions,previewIds,keepGold,id);
    try{
      const test=await api<FormTest>('advisor/evolution',{...raceOptions,ids:previewIds,keepGold,n,evolution:id,pairs:formPairs},token);
      formTests[id]={...test,context};reportSource='evo-'+id;
    }catch(e){formError=String(e);failedForm=id}
    finally{testingForm=0;busy=''}
  }
  function chooseForm(evo:Evolution,evolve:boolean){
    if(disabled||!shop||evolve&&(!previewReady||!(evo.owned?evo.met:evo.afterPurchase)))return;
    const {selection,forms}=selectForm(shop.choices,ids,keepGold,evo,evolve);
    void applySelection(selection,forms);
  }
  function applySelection(selection:number[],forms:number[]){
    if(!same(forms,keepGold))return configure(edits,forms,selection);
    void keepShopPosition();
    ids=selection;
  }
  const crossesZero=([low,high]:Bounds)=>low<=0&&high>=0;
  const closeGap=(g:Gap)=>g.bounds?crossesZero(g.bounds):Math.abs(g.delta)<=g.margin;
  function gapHint(g:Gap,points:boolean){
    if(timeTrial)return 'Gap to the fastest build · '+(g.delta*1000).toFixed(1)+' ± '+(g.margin*1000).toFixed(1)+' ms (approx. 95% range across finalists)';
    const range=g.bounds?`${signed(g.bounds[0]*100)} to ${signed(g.bounds[1]*100)} pp`:
      `${signed(g.delta*(points?1:100))} ± ${(g.margin*(points?1:100)).toFixed(1)} ${points?'pts':'pp'} (approx.)`;
    return `Gap to the leading list · 95% range ${range} · Accounts for comparisons between all finalists`;
  }
  function engineDetail(result?:Job){
    const counts=result?.execution;
    if(!counts)return '';
    const speed=result?.done&&result.seconds?Math.round(result.done/result.seconds).toLocaleString()+' races/s · ':'';
    return speed+[[counts.gpu,'GPU'],[counts.cpu,'CPU'],[counts.reference,'Rust']].filter(([n])=>n)
      .map(([n,path])=>`${n?.toLocaleString()} ${path}`).join(' · ')
      +(result?.recovered?' · Retried a timed-out batch on CPU':'');
  }
  const formMatches=(row:Row,owned:Evolution[],chosen:number[])=>owned.every(e=>
    row.evolved.includes(e.id)===(!!e.met&&e.owned&&!chosen.includes(e.id)));
  let progress:Evolution[]=[],previewVersion=0,previewReady=false,requestId=0;
  const modes=[['cm','Champions Meeting'],['loh','League of Heroes'],['trials','Team Trials'],['custom','Custom race']];
  const groups:Record<string,number>={Sprint:10701,Mile:10903,Medium:10504,Long:10506,Dirt:10611};
  let acePreferences:(number|null|undefined)[]=[];
  function onPick(slot:number,style:number|null|undefined){
    acePreferences[slot]=style;
  }
  let category='Medium',filtersOpen=false;
  // Keep the event lineup and filters separate from local Trials autofill.
  let cmSetup:{preset:string;goal:string;role:'ace'|'debuffer';allies:string[];acePreferences:typeof acePreferences;
    style:number;fieldMode:string;preferSaved:boolean;shop?:string}|undefined;
  let customSetup:{course:Course;mood:number}|undefined;
  function localSettings(){
    if(kind==='cm'){
      if(goal==='time')goal=defaultGoal;
      return;
    }
    role='ace';style=0;fieldMode='mixed';
    goal=kind==='trials'?'trials':'time';
    randomMood=kind==='trials';
    if(randomMood)mood=5;
    if(!n)n=4096;
  }
  const conditions=[
    ['season','Season',['','Spring','Summer','Fall','Winter','Sakura']],
    ['weather','Weather',['','Sunny','Cloudy','Rain','Snow']],
    ['ground','Ground',['','Firm','Good','Soft','Heavy']],
    ['time','Time',['','Morning','Midday','Evening','Night']]
  ] as const;
  const distanceBand=(meters:number)=>meters<=1400?'Sprint':meters<=1800?'Mile':meters<=2400?'Medium':'Long';
  const surfaceLabel=(surface:number)=>surface===1?'Turf':'Dirt';
  const styles=['','Front','Pace','Late','End','Runaway','Debuffer'];
  const statNames=['speed','stamina','power','guts','wisdom'];
  const colors=['#58b6ec','#fa8581','#eab65e','#e78bce','#80ce94','#ab97fa'];
  let state:State|undefined, shop:Shop|undefined,job:Job={phase:'idle'};
  let soloReview:{why:(form:number)=>void}|undefined;
  let style=0,editing=false,sort='display',resultOrder='display';
  let edits:Edits={}, draft:Edits={},locked:number[]=[],excluded:number[]=[];
  const grades=['S','A','B','C','D','E','F','G'];
  const aptitudeLabels:Record<string,string>={turf:'Turf',dirt:'Dirt',short:'Sprint',mile:'Mile',middle:'Medium',long:'Long',front:'Front',pace:'Pace',late:'Late',end:'End'};
  let displayIndex=-1,earlyIndex=0,against='';
  let reportSource='main';
  let definition:number|null=null;
  const inspect=(id:number)=>definition=id;
  let preparingComparison=false;
  let comparisonError='';
  let verdict:HTMLDivElement|undefined;
  const same=(a:unknown,b:unknown)=>JSON.stringify(a)===JSON.stringify(b);
  let fieldMode='mixed',randomMood=false;
  const comparisonSizes=[32,64,128,256,512,1024,2048,4096,8192];
  let scope:ShopScope='fits',filter:ShopStatus='any';
  let ids:number[]=[],allies:string[]=[],n=4096,query='',busy='',error='',timer:number,alive=true;
  const name=(u:Pick<Uma,'charaId'>)=>reference.metadata.characters[u.charaId]??String(u.charaId);
  const when=(at:string)=>new Date(at).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
  const skillCount=(n:number)=>n+(n===1?' skill':' skills');
  const evoCount=(row:Row)=>row.evolved.length+(row.evolved.length===1?' evolution':' evolutions');
  const signed=(x:number)=>`${x>0?'+':''}${x.toFixed(1)}`;
  const percent=(x:number,total:number)=>`${(100*x/total).toFixed(1)}%`;
  let sourceMode:'career'|'custom'='career';
  let customDraft:SandboxRunner|undefined=advisorSession.draft;
  let customRunnerData=advisorSession.runner;
  let scanOpen=false,importDialog:UmaScreenshotImport;
  let reviewImport=false,importVersion=0;
  $: advisorSession.draft=customDraft;
  $: advisorSession.source=sourceMode;
  $: advisorSession.runner=customRunnerData;
  const initialMode=advisorSession.source;
  function editCustom(){
    error='';
    customDraft=customRunnerData?structuredClone(customRunnerData):customRunner(reference);
    if(customRunnerData&&shop?.sandbox)customDraft.strategy=shop.focal.strategy;
  }
  function startCustom(){
    if(!customDraft&&!customRunnerData)editCustom();
    if(!customDraft)void load();
  }
  function importCustom(uma:UmaBuild){reviewCustom(customRunner(reference,uma));}
  function reviewCustom(d:SandboxRunner){
    importVersion++;
    customDraft=d;
    scanOpen=false;reviewImport=true;
    error='';
  }
  function cancelCustom(){
    customDraft=undefined;reviewImport=false;error='';
    if(!shop?.sandbox)void load();
  }
  async function applyCustom(){
    if(!customDraft||busy)return;
    const next=structuredClone(customDraft);
    const previous=customRunnerData;
    customRunnerData=next;
    const ok=await load();
    if(!ok){customRunnerData=previous;return;}
    customDraft=undefined;
    if(reviewImport){importDialog?.clear();reviewImport=false;}
    await tick();
    document.querySelector('.source-bar')?.scrollIntoView({block:'start'});
  }
  // Keep untested changes in this window only. A new career, purchase or
  // hint set changes the key and can never inherit this draft.
  function rememberCareer(){
    if(!shop?.career||sourceMode!=='career')return;
    advisorSession.career={key:shop.key,ids:[...ids],locked:[...locked],excluded:[...excluded],
      keepGold:[...keepGold],edits:structuredClone(edits),allies:[...allies],acePreferences:[...acePreferences]};
  }
  function switchSource(next:'custom'|'career'){
    scanOpen=false;editing=false;error='';
    if(next!==sourceMode){
      rememberCareer();
      sourceMode=next;
      shop=undefined;finished=undefined;ids=[];keepGold=[];locked=[];excluded=[];edits={};allies=[];acePreferences=[];
      job={phase:'idle'};previewVersion++;progress=[];
    }
    if(next==='custom')startCustom();
    else void load();
  }
  function select(s:Shop,restore=true){
    checks={};openCheck='';
    displayIndex=-1;against='';reportSource='main';definition=null;comparisonError='';editing=false;edits={};locked=[];excluded=[];shop=s;resetFilters();error='';progress=s.options;
    acePreferences=[];keepGold=s.initialGold??[];formTests={};formError='';
    const validJob=job.params&&state&&job.params.field===(state.pool?.digest??null)&&job.params.engine.startsWith(state.engine);
    const old=validJob?job.params:state?.selection;
    ids=[];allies=[];
    if(restore&&old?.shop===s.key&&(!old.kind||kind===old.kind)){
      keepGold=old.keepGold??[];locked=old.locked??[];excluded=old.excluded??[];style=old.style??0;edits=old.edits??{};
      // Restored legacy autofills are fixed in the saved results. Empty
      // positions keep their index even with only the second slot pinned.
      acePreferences=old.allies.map((key,i)=>{
        const pref=old.acePreferences?.[i];
        if(!key||pref==='auto'&&kind==='trials')return undefined;
        return key.startsWith('guest-')?(typeof pref==='number'?pref:0):null;
      });
      ids=old.ids;allies=old.allies;n=old.fullField?0:old.optimize?4096:old.n;fieldMode=old.fieldMode;
      role=old.role??'ace';goal=old.goal;stress=old.stress??0;
      if(kind==='custom'){mood=old.mood;debuffers=old.debuffers??undefined;({pack,slots,allyCount}=packSetup(old));risk=old.risk??'balanced';strength=strengthChoice(old.strength)}
      if(old.searchMode==='custom'||old.searchMode==='fixed'){
        searchMode='custom';customRaces=old.budget.toLocaleString('en-US');
      }else searchMode=old.searchMode==='quick'?'quick':'thorough';
    }
    if(s.career){
      const saved=advisorSession.career;
      if(saved?.key===s.key&&job.phase!=='running'){
        ({ids,locked,excluded,keepGold,edits,allies,acePreferences}=saved);
      }
      advisorSession.career=undefined;
    }
    localSettings();
  }
  function fillAces(s:Shop,source:string[]){
    const roster=state?.roster??[],guests=state?.guests??[];
    const list=new Map([...roster,...guests].map(v=>[v.key,v]));
    const result=['',''];
    const used=new Set([s.focal.uma.charaId]);
    const teamIds=new Set<number>();
    function eligible(v:Ace){
      return !used.has(v.charaId)&&(v.team==null||!teamIds.has(v.team));
    }
    function take(i:number,v:Ace|undefined){
      if(!v||!eligible(v))return;
      used.add(v.charaId);result[i]=v.key;
      if(v.team!=null)teamIds.add(v.team);
    }
    // Preserve fixed selections, including a restored search from before
    // rotating teammates. Only Trials still autofills from the roster.
    for(let i=0;i<2;i++){
      const preference=acePreferences[i];
      const current=list.get(source[i]);
      if(preference===null&&current?.team==null||typeof preference==='number'&&current?.team!=null)take(i,current);
    }
    for(let i=0;i<2;i++){
      if(result[i])continue;
      const wanted=acePreferences[i];
      if(typeof wanted==='number'){
        const options=guests.filter(v=>eligible(v)&&(!wanted||wanted===v.style));
        take(i,options[Math.floor(Math.random()*options.length)]);
      }
    }
    if(kind==='trials'){
      for(let i=0;i<2;i++)if(!result[i])take(i,roster.find(eligible));
    }
    return result;
  }
  let fileInput:HTMLInputElement;
  async function importPages(file:File|undefined){
    if(!file)return;
    try{
      if(file.size>24*1024*1024)throw new Error('Choose a snapshot under 24 MiB.');
      await load(false,JSON.parse(await file.text()));
    }catch(e){error=String(e)}finally{fileInput.value=''}
  }
  async function resume(){
    busy='Reading career…';
    try{
      const last=await api<Partial<Options>>('advisor/resume',{sourceMode:initialMode},token);
      if(last.course&&last.event&&last.goal&&last.kind!=='loh'&&last.goal!=='loh'&&reference.courses[last.course.courseId]){
        // select() restores Team wins only for a matching saved or running comparison.
        course=last.course;event=last.event;goal=last.goal==='team'?defaultGoal:last.goal;role=last.role??'ace';stress=last.stress??0;
        debuffers=last.debuffers??undefined;
        ({pack,slots,allyCount}=packSetup(last));risk=last.risk??'balanced';strength=strengthChoice(last.strength);
        const found=presets.events.find(p=>p.courseId===course.courseId&&p.kind==='cm'&&
          (p.season==null||p.season===course.season)&&(p.weather==null||p.weather===course.weather)&&(p.ground==null||p.ground===course.ground));
        kind=last.kind??(goal==='trials'?'trials':found?'cm':'custom');
        // Older offline CM sessions used raw time trials. Restore their
        // course in the competition-aware editor without mixing rankings.
        if(kind==='cm'&&goal==='time'){
          kind='custom';
          mood=last.mood??5;
        }
        localSettings();
        if(kind==='trials'){
          category=last.category??Object.keys(groups).find(k=>groups[k]===course.courseId)??'Medium';
          course={courseId:groups[category],weather:1,season:1,ground:1,time:2,grade:100};
        }
        preset=kind==='trials'||kind==='custom'?'':last.preset||found?.id||'';
      }
    }catch{/* Start with the bundled preset if the previous search is unavailable. */}
    busy='';
    if(initialMode==='custom'&&(!revision||revision===advisorSession.revision)){
      sourceMode='custom';
      startCustom();
    }else{
      advisorSession.revision=revision;
      await load();
    }
  }
  let transfer:Transfer|undefined;
  let refreshFailed=false,preferSaved=false,updateMessage='';
  async function refreshRoster(){
    const initial=state;
    if(!initial?.shop)return;
    const result=await api<{roster?:Ace[];rosterAt?:string|null}>('advisor/roster',{
      shop:initial.shop.key,course,after:initial.rosterAt
    },token);
    if(!alive||state!==initial||!result.roster)return;
    state={...initial,roster:result.roster,rosterAt:result.rosterAt};
    if(shop)allies=fillAces(shop,allies);
  }
  let pollTimer:number;
  function stopTransfer(){
    if(!transfer||transfer.stopping)return;
    transfer.stopping=true;
    window.clearTimeout(pollTimer);
    void downloadProgress(transfer.id,true);
  }
  function useSavedDuringDownload(){
    if(!canSkip||!transfer?.search||transfer.stopping)return;
    transfer.useSaved=true;
    stopTransfer();
  }
  async function downloadProgress(id:string,stop=false){
    try{
      const {done,total}=await api<{done?:number;total?:number}>('advisor/download',{id,stop},token);
      if(transfer?.id!==id||!alive||transfer.stopping!==stop)return;
      if(total&&done!=null){
        const elapsed=(performance.now()-transfer.started)/1000;
        const remaining=done>=3?elapsed*(total-done)/done:undefined;
        transfer={...transfer,done,total,remaining};
      }
    }catch{/* A missed local poll does not interrupt the transfer. */}
    if(alive&&transfer?.id===id&&transfer.stopping===stop){
      pollTimer=window.setTimeout(()=>void downloadProgress(id,stop),900);
    }
  }
  async function load(refresh=false,document?:unknown,changed=false,search=false){
    if((refresh||document)&&(kind!=='cm'||goal==='time'))return;
    const seq=++requestId;
    const previousPool=state?.pool;
    refreshFailed=false;updateMessage='';
    if(refresh||document)preferSaved=false;
    if(refresh){
      transfer={id:crypto.randomUUID(),started:performance.now(),search,stopping:false};
      const id=transfer.id;
      pollTimer=window.setTimeout(()=>void downloadProgress(id),350);
    }
    busy=refresh?'Downloading teams…':changed?'Loading race settings…':sourceMode==='custom'?'Preparing runner…':'Reading career…';error='';
    let received=false;
    try{
      const requestedMood=mood;
      const result=await api<State>(document?'advisor/import':refresh?'advisor/refresh':'advisor/load',{
        sourceMode,mood,sandbox:sourceMode==='custom'?customRunnerData:undefined,course,event:kind==='cm'?event:kind,document,kind,goal,auto:true,manual:refresh&&!search,id:transfer?.id,number:presets.events.find(e=>e.id===preset)?.number,
        allies:kind!=='cm'||goal==='time'?[]:sourceMode==='career'&&!shop&&advisorSession.career?advisorSession.career.allies:allies,category:kind==='trials'?category:null
      },token);
      if(!alive||seq!==requestId)return;
      received=true;state=result;event=result.event;job=state.status;now=Date.now();
      if(refresh&&!search&&result.pool)updateMessage=result.pool.source===previousPool?.source&&result.pool.digest===previousPool?.digest?'Up to date':'Teams updated';
      finished=job.phase==='complete'?job:undefined;
      const target=state.shop;
      if(!target){
        rememberCareer();
        shop=undefined;editing=false;ids=[];locked=[];excluded=[];edits={};keepGold=[];allies=[];acePreferences=[];
        previewVersion++;progress=[];
      }
      else{
        if(target.key!==shop?.key){
          const sameCareer=!!shop?.career&&shop.career===target.career&&!job.params&&!state.selection;
          const prior={allies,acePreferences,keepGold};
          select(target,!changed);
          if(sameCareer){
            allies=prior.allies;acePreferences=prior.acePreferences;
            if(target.evolving)keepGold=prior.keepGold.filter(id=>target.options.some(e=>e.id===id));
          }
        }
        if(goal!=='time')allies=fillAces(target,allies);
        else if(kind==='custom'){allies=[];acePreferences=[];}
        const adjusted=(kind==='custom'&&requestedMood!==mood)||Object.keys(edits).length||keepGold.length||target.initialGold?.length
          ?await api<Shop>('advisor/configure',{shop:target.key,edits,keepGold,mood},token):target;
        if(!alive||seq!==requestId)return;
        shop=adjusted;
      }
      watch();
      if(transfer?.useSaved&&received){
        error='Teams updated before the download stopped. Review your lineup before racing.';
      }
      return !transfer?.stopping&&!error;
    }catch(e){
      if(!alive||seq!==requestId)return;
      refreshFailed=refresh&&!received&&!transfer?.stopping;
      error=transfer?.stopping?'':refreshFailed
        ?'Could not update '+sourceName+' teams. '+(state?.pool?'Your saved teams are still available.':
          'Retry or import matching teams under Filters.')
        :String(e);
      if(transfer?.useSaved&&!received&&state?.pool===previousPool&&canUseSavedTeams(previousPool,event)){
        preferSaved=true;
        return true;
      }
      if(changed)state=undefined;
    }finally{
      if(seq===requestId){window.clearTimeout(pollTimer);transfer=undefined;busy=''}
    }
  }
  async function optimize(useSaved=false,asBuilt=false){
    if(disabled||(!asBuilt&&(invalidBudget||!toScore))||!shop||!state)return;
    const runner=shop.key;
    const before=revision;
    const requestedEvent=event;
    const saved=canUseSavedTeams(field,requestedEvent)&&state.event===requestedEvent;
    const skipUpdate=saved&&(useSaved||preferSaved);
    if(usesOpponents&&!skipUpdate&&needsOpponentUpdate(field,Date.now())){
      const chosen=allies.slice();
      const loaded=await load(true,undefined,false,true);
      // Wait for the refreshed guest slots, filters and request digest before
      // constructing the job. Never run a different career or a cancelled job.
      await tick();
      if(!loaded||!alive||before!==revision||busy||running)return;
      if(shop?.key!==runner||event!==requestedEvent||!field||shop.evolving){
        error='The runner or event changed. Review your setup before optimizing.';
        return;
      }
      if(chosen.some((key,i)=>key&&acePreferences[i]!==undefined&&key!==allies[i])){
        error='A selected ace is no longer available. Review your team before optimizing.';
        return;
      }
    }
    if(!ready||(usesOpponents&&teamCount<32)){
      error=!ready?'Load event teams before optimizing.':'At least 32 teams required. Broaden the opponent filters.';
      return;
    }
    await action('run',!asBuilt);
  }
  function offlineEvent(){
    customSetup={course:{...course},mood};
    slots=packSlots();
    changePressure('auto');
    allyCount=2;
    pack='mixed';
    strength='typical';
    changeMode('custom');
  }
  function changeMode(next:string){
    if(next===kind||next==='loh')return;
    if(kind==='cm')cmSetup={preset,goal,role,allies,acePreferences,style,fieldMode,preferSaved,shop:shop?.key};
    if(kind==='custom')customSetup={course:{...course},mood};
    filtersOpen=false;preferSaved=false;kind=next;mood=5;randomMood=false;
    role='ace';goal=defaultGoal;allies=[];acePreferences=[];
    if(kind==='cm'){
      if(cmSetup&&cmSetup.shop===shop?.key){
        ({role,goal,allies,acePreferences,style,fieldMode,preferSaved}=cmSetup);
      }
      applyPreset(cmSetup?.preset||presets.events.find(p=>p.kind==='cm'&&p.number===23)?.id||'',true);
      return;
    }
    preset='';localSettings();
    if(kind==='trials')chooseCategory(category);
    else{
      if(customSetup)({course,mood}=customSetup);
      void load(false,undefined,true);
    }
  }
  function chooseCategory(value:string){
    category=value;
    course={courseId:groups[value],season:1,weather:1,ground:1,time:2,grade:100};
    void load(false,undefined,true);
  }
  function chooseStrategy(value:number){
    const next={...edits};
    if(value===state?.shop?.focal.strategy)delete next.strategy;
    else next.strategy=value;
    void configure(next);
  }
  function applyPreset(id:string,restoring=false){
    const p=presets.events.find(p=>p.id===id);
    if(!p?.courseId)return;
    if(!restoring)preferSaved=false;
    preset=id;
    course={courseId:p.courseId,season:p.season??1,weather:p.weather??1,ground:p.ground??1,time:p.time??2,grade:100};
    void load(false,undefined,true);
  }
  function editRunner(s:Shop){
    const u=s.focal.uma;
    draft={stats:{...u.stats},fans:u.fans,fast:s.fast,budget:s.budget};
    if(u.aptitudes){draft.aptitudes={...u.aptitudes};draft.strategy=s.focal.strategy;}
    editing=true;
  }
  async function configure(next:Edits,forms=keepGold,selection=ids,nextMood=mood){
    const original=state?.shop;
    if(!original)return;
    const seq=++requestId;
    error='';busy=nextMood!==mood?'Checking race conditions…':same(forms,keepGold)?'Updating prices…':'Updating evolutions…';
    try{
      const adjusted=kind==='custom'||Object.keys(next).length||forms.length||original.initialGold?.length?await api<Shop>('advisor/configure',{shop:original.key,edits:next,keepGold:forms,mood:nextMood},token):original;
      if(!alive||seq!==requestId)return;
      const cost=(list:number[])=>adjusted.choices.reduce((total,c)=>total+(list.includes(c.id)?c.price:0),0);
      if(cost(selection)>adjusted.budget){
        const keep:number[]=[];
        for(const id of [...locked,...selection.filter(i=>!locked.includes(i))]){
          if(cost([...keep,id])<=adjusted.budget)keep.push(id);
        }
        error='Removed over-budget skills · '+selection.filter(id=>!keep.includes(id)).map(id=>skillName(reference,id)).join(', ');
        locked=locked.filter(id=>keep.includes(id));selection=keep;resetFilters();
      }
      void keepShopPosition();
      ids=selection;edits=next;keepGold=forms;shop=adjusted;mood=nextMood;editing=false;
    }catch(e){error=String(e)}finally{if(seq===requestId)busy=''}
  }
  function applyRunner(){
    const base=state?.shop;
    if(!base)return;
    const u=base.focal.uma;
    const next:Edits={};
    if(draft.budget!==base.budget)next.budget=draft.budget;
    if(draft.fast!==base.fast)next.fast=draft.fast;
    if(draft.strategy&&draft.strategy!==base.focal.strategy)next.strategy=draft.strategy;
    if(draft.fans!==u.fans)next.fans=draft.fans;
    if(!same(draft.stats,u.stats))next.stats=draft.stats;
    if(!same(draft.aptitudes,u.aptitudes))next.aptitudes=draft.aptitudes;
    void configure(next);
  }
  function watch(){
    window.clearTimeout(timer);
    if(alive&&job.phase==='running')timer=window.setTimeout(()=>action('status'),90);
  }
  async function action(mode:'run'|'cancel'|'status',optimize=false){
    if(mode==='run'){
      earlyIndex=0;
      preparingComparison=!optimize&&!asBuilt;
      comparisonError='';
    }
    if(mode!=='status')busy=mode==='run'?'Preparing…':'Stopping…';
    error='';
    try{
      job=await api<Job>('advisor/'+mode,mode==='run'?{...raceOptions,ids,n,locked,excluded,keepGold,
        acePreferences:[0,1].map(i=>acePreferences[i]===undefined?'auto':acePreferences[i]),
        compareWith:!optimize&&current&&hasSearch?finished?.identity:undefined,
        ...(optimize?{budget:planned,searchMode}:{}),optimize}:{},token);
      if(job.phase==='complete'){
        finished=job;checks={};openCheck='';displayIndex=-1;against='';reportSource='main';
        if(!job.params?.optimize){
          await tick();
          verdict?.focus({preventScroll:true});
          verdict?.scrollIntoView({block:'start'});
        }
      }
      if(job.phase==='error'&&(preparingComparison||comparing))comparisonError=job.message??'Comparison failed.';
      else comparisonError='';
      watch();
    }catch(e){
      error=String(e);
      if(preparingComparison||comparing)comparisonError=error;
      if(mode==='status')watch();
    }finally{preparingComparison=false;busy=''}
  }
  // A purchase can switch the results above the shop between a tested
  // build and an untested one. Keep the visible rows under the pointer.
  let shopList:HTMLElement|undefined,toolHeight=0;
  async function keepShopPosition(){
    const list=shopList;
    if(!list)return;
    const {top,bottom}=list.getBoundingClientRect();
    if(top>=window.innerHeight||bottom<=0)return;
    await tick();
    if(list!==shopList||!list.isConnected)return;
    const shift=list.getBoundingClientRect().top-top;
    if(Math.abs(shift)>=1)window.scrollBy(0,shift);
  }
  function toggle(c:Choice){
    if(!shop||!sp.actions.get(c.id)?.canPick)return;
    void keepShopPosition();
    ids=selectTier(shop.choices,ids,c);
  }
  function rule(c:Choice,mode:string){
    void keepShopPosition();
    locked=locked.filter(id=>id!==c.id);
    excluded=excluded.filter(id=>id!==c.id);
    if(mode==='lock'){
      if(!sp.actions.get(c.id)?.canPick)return;
      if(!ids.includes(c.id))toggle(c);
      locked=[...locked,c.id];
    }
    if(mode==='exclude'){
      ids=ids.filter(id=>id!==c.id);
      excluded=[...excluded,c.id];
    }
  }
  const respectsRules=(row:Pick<Row,'ids'>,required:number[],banned:number[])=>required.every(id=>row.ids.includes(id))&&!banned.some(id=>row.ids.includes(id));
  async function preview(s:Shop,selection:number[],overrides:Edits,forms:number[]){
    const seq=++previewVersion;
    formError='';
    previewReady=false;
    if(!selection.length||!s.options.length){progress=s.options;previewReady=true;return;}
    try{
      const result=await api<{changes:Evolution[]}>('advisor/preview',{shop:s.key,ids:selection,edits:overrides,keepGold:forms,mood},token);
      if(seq===previewVersion){
        void keepShopPosition();
        progress=result.changes;previewReady=true;
      }
    }catch(e){if(seq===previewVersion)error=String(e)}
  }
  function resetFilters(){
    scope='fits';filter='any';query='';
  }
  async function showFirstSkill(){
    await tick();
    if(shopList&&shopList.getBoundingClientRect().top<0)shopList.scrollIntoView({block:'start'});
  }
  async function toggleAffordable(){
    if(showingAffordable)resetFilters();
    else{scope='all';filter='affordable';query='';}
    await showFirstSkill();
  }
  async function pick(row:Pick<Row,'ids'>&Partial<Pick<Row,'evolved'>>){
    if(!shop)return;
    if(!sameList(ids,row.ids)){
      const forms=row.evolved?buildForms(shop.options,shop.owned,row.ids,row.evolved,keepGold):keepGold;
      await applySelection([...row.ids],forms);
    }
    resetFilters();
    await tick();
    shopList?.scrollIntoView({block:'start'});
  }
  let now=Date.now();
  onMount(()=>{
    const clock=window.setInterval(()=>now=Date.now(),60000);
    return ()=>window.clearInterval(clock);
  });
  onMount(()=>{
    loadedRevision=revision;mounted=true;void resume();
    return ()=>{
      rememberCareer();
      if(rematchProgress)void pollRematch(rematchProgress.id,true);
      alive=false;
      if(transfer)stopTransfer();
      window.clearTimeout(pollTimer);window.clearTimeout(spaceTimer);window.clearTimeout(timer);
    };
  });
  $: running=job.phase==='running';
  $: if(mounted&&revision!==loadedRevision&&!busy&&!running){
    loadedRevision=revision;
    advisorSession.revision=revision;
    if(!revision||sourceMode!=='career'||revision!==shop?.key){
      if(revision||sourceMode==='career')switchSource('career');
    }
  }

  $: disabled=!!busy||running||editing;
  $: usesOpponents=kind==='cm'&&!timeTrial;
  $: field=usesOpponents?state?.pool:null;
  $: skipped=skippedSkills(field?.missing??{},field?.skillStatus);
  $: canRecover=skipped.some(row=>row.status==='supported');
  $: checkedAt=field?.checkedAt??field?.retrieved;
  $: dueUpdate=usesOpponents&&needsOpponentUpdate(field,now);
  $: canSkip=dueUpdate&&state?.event===event&&canUseSavedTeams(field,event);
  $: pendingUpdate=dueUpdate&&!(canSkip&&preferSaved);
  $: eventPreset=presets.events.find(e=>e.id===preset);
  $: substitute=!!eventPreset&&event.split('-')[0]!==eventPreset.kind+eventPreset.number;
  $: sourceName=event.split('-')[0].toUpperCase();
  $: filtered=style!==0||fieldMode!=='mixed';
  $: track=reference.courses[course.courseId];
  $: source=state?.events.find(e=>e.key===event);
  $: points=goal==='trials'||goal==='loh';
  $: unit=timeTrial?'ms':points?'pts':'pp';
  $: uma=shop?.focal.uma;
  $: unique=uma?.skills.find(s=>s.id<900000&&[3,4,5].includes(getSkillReference(reference,s.id)?.rarity??0))?.id;
  $: recorded=shop?.choices.filter(c=>c.recorded)??[];
  $: picked=shop?.choices.filter(c=>ids.includes(c.id))??[];
  $: remaining=(shop?.budget??0)-picked.reduce((sum,c)=>sum+c.price,0);
  $: saving=picked.reduce((sum,c)=>sum+c.base-c.price,0);
  $: sp=shopBudget(shop?.choices??[],picked,remaining,locked,excluded);
  $: buyCount=sp.affordable.size;
  $: savingOptions=kind==='cm'||kind==='custom'?shop?.sameBoosts:undefined;
  $: manualSaving=shop?cheaperBoost(savingOptions,shop.choices,ids,locked,excluded,remaining):undefined;
  $: showingAffordable=filter==='affordable'&&scope==='all'&&!query.trim();
  $: evolutionNote=sp.otherEvolutions?
    'Race + evolutions includes '+sp.otherEvolutions+' more affordable '+(sp.otherEvolutions===1?'skill':'skills')+' with an evolution path despite a race mismatch.':'';
  $: buyHint=showingAffordable?'Return to the default skill list':
    'Show all affordable purchases and upgrades, with race fits first. '+evolutionNote;
  $: seats=timeTrial?[]:kind==='trials'?allies.filter(Boolean):[allies[0]??'',allies[1]??''];
  $: mates=allies.map(id=>state?.roster.find(v=>v.key===id)??state?.guests.find(v=>v.key===id));
  $: trialMode=kind==='trials';
  $: raceCount=state?.trials[category]?.length??0;
  $: guestTeams=new Set(mates.map(v=>v?.team).filter((v):v is number=>v!=null));
  $: circuit=({2:'Inner',3:'Outer',4:'Outer to inner'} as Record<number,string>)[track?.course];
  $: fieldSize=slots.length+1;
  $: rivalCap=maxDebuffers(fieldSize,allyCount);
  $: if(debuffers!=null&&(!Number.isInteger(debuffers)||debuffers>rivalCap||debuffers<0||stress>0))debuffers=undefined;
  $: pressure=trialStress?String(trialStress):debuffers==null?'auto':'r'+debuffers;
  $: lineup=selectedSlots(pack,slots);
  $: params=finished?.params;
  $: current=params&&params.snapshot===(field?.snapshot??null)&&params.source===(field?.source??null)
      &&(params.category??null)===(trialMode?category:null)
      &&params.shop===shop?.key&&params.goal===goal&&(params.stress??0)===trialStress
      &&(kind!=='custom'||(params.pack??'mixed')===pack&&(params.risk??'balanced')===risk&&strengthChoice(params.strength)===strength
        &&(params.debuffers??undefined)===debuffers&&(params.fieldSize??9)===fieldSize&&(params.allyCount??2)===allyCount&&same(params.lineup??[],lineup??[]))
      &&same(params.edits??{},edits)&&(params.role??'ace')===role
      &&(params.style??0)===style
      &&params.mood===mood&&params.fieldMode===fieldMode&&params.randomMood===randomMood&&params.field===(field?.digest??null)
      &&params.engine.startsWith(state?.engine??'')&&params.allies.join()===seats.join()&&params.event===event
      &&Object.keys(course).every(key=>course[key as keyof Course]===params?.course[key as keyof Course]);
  $: rows=current?finished?.rows:undefined;
  $: scores=current?finished?.scores:undefined;
  $: fieldModeActive=timeTrial&&kind==='custom'&&pack!=='alone';
  $: savedRanks=savedFieldRanks(fieldModeActive?params?.pilot:undefined,shop?.choices??[],scores);
  $: fieldHelp=impactHelp+(savedRanks.size?' Based on saved skill scores.':' The model compares builds with and without each purchase, including activation and interactions with other skills.');
  function shopReadings(offers:Choice[],owned:number[],scores:Record<number,Score>|undefined,ms:boolean,field:boolean,row:Row|undefined,name:string,
      saved:Map<number,FieldRank>,builds:Row[]){
    const byForm=new Map<number,ReturnType<typeof reading>>();
    const purchases=new Set(row?.ids);
    const groups=new Set(offers.filter(c=>purchases.has(c.id)).map(c=>c.group));
    for(const id of owned){
      const group=tier(id)?.group;
      if(group)groups.add(group);
    }
    function reading(c:Choice,form:number,score:Score,rank?:FieldRank){
      const activationInfo=activeRate(score,field);
      const measured=hasImpact(score,ms,score.activated);
      const check=row?.advice?.checks?.[c.id];
      const omission=check?.form===form?check.recovery:undefined;
      const reason=field&&purchases.has(c.id)?row?.advice?.skills?.[form]:undefined;
      const inBuild=reason?.opportunity;
      const usage=field?buildUsage(builds,c,form):undefined;
      const mix=reason?.front!=null&&reason.late!=null&&Math.abs(reason.front-reason.late)>=.03?
        [reason.front,reason.late]:rank?.mix;
      const rate=inBuild??activationInfo.rate;
      const estimated=activationInfo.estimated||inBuild!=null;
      const baseline=purchases.has(c.id)?omission:groups.has(c.group)?undefined:row?.advice?.recovery;
      const recovery=ms?recoveryValue(baseline,score.earlyHeal,rate):undefined;
      const referenceName=name+(omission?' without this purchase':'');
      const note=recovery?recoveryNote(recovery,referenceName,rate!):'';
      const activation=estimated?'Activation is estimated for this field. ':'';
      const timing=measured?evidence(score):estimated?'':'No activation in '+score.pairs+' tests.';
      const presence=usage?'In '+usage.hits+' of '+usage.total+' recommended builds. ':'';
      const hint=presence+activation+(estimated&&rank?'':timing)+(note?' '+note:'')+(score.expected!=null?' · '+score.expected.toFixed(1)+' expected skill points':'')+(score.seconds!=null?' · '+Math.abs(score.seconds).toFixed(2)+' s '+(score.seconds>=0?'faster':'slower'):'');
      return {rate,estimated,measured,score,hint,note,recovery,timing,rank,usage,mix};
    }
    const order:Record<number,Score>={};
    const byTier=new Map(saved);
    const ranks:Record<number,FieldRank>={},efficiencies:Record<number,FieldRank>={};
    let scale=0,spurtScale=0;
    if(scores)for(const c of offers){
      for(const form of c.evo?[c.id,c.evo]:[c.id]){
        const s=formScore(scores[c.id],c.id,form);
        const r=field?s?.fieldRank??saved.get(form):undefined;
        if(r){
          byTier.set(form,r);
          if(r.rank<(ranks[c.id]?.rank??Infinity))ranks[c.id]=r;
          if(r.perSP!=null&&r.perSP<(efficiencies[c.id]?.perSP??Infinity))efficiencies[c.id]=r;
        }
        if(!s)continue;
        const info=reading(c,form,s,r);
        byForm.set(form,info);
        if(!info.measured&&info.recovery)spurtScale=Math.max(spurtScale,info.recovery.pp);
        if(info.measured){
          scale=Math.max(scale,Math.abs(s.score));
          if(!order[c.id]||order[c.id].score<s.score)order[c.id]=s;
        }
      }
    }
    return {byForm,byTier,order,scale,spurtScale,ranks,efficiencies,hasRanks:Object.keys(ranks).length>0};
  }
  $: readings=shopReadings(shop?.choices??[],shop?.owned??[],scores,timeTrial,fieldModeActive,selectedResult,buildName,savedRanks,numbered);
  $: idea=shop&&timeTrial&&scores&&!manualSaving&&!formsChanged?
    fundedSwap(shop.choices,ids,locked,excluded,remaining,scores,id=>{
      const effects=getSkillReference(reference,id)?.branches.flatMap(b=>b.effects)??[];
      return effects.length>0&&effects.every(e=>[21,22,27].includes(e.type)&&e.rawValue>0&&(e.targetType??1)===1);
    }):undefined;
  $: detailReading=definition!=null&&!customDraft?readings.byForm.get(definition):undefined;
  $: lowerHeal=detailReading?.recovery&&detailOffer&&shop?.choices.find(c=>c.group===detailOffer?.group
    &&c.price<detailOffer.price&&readings.byForm.get(c.id)?.recovery);
  $: upgradeNote=lowerHeal&&detailOffer&&detailReading?.recovery?recoveryUpgrade(readings.byForm.get(lowerHeal.id)!.recovery!,
    detailReading.recovery,detailOffer.price-lowerHeal.price,skillName(reference,lowerHeal.id)):undefined;
  $: ranked=rows?.filter(r=>r.label!=='Keep SP').sort((a,b)=>b.value-a.value||a.cost-b.cost)??[];
  $: hasSearch=!!(params?.optimize||params?.buildOrder?.length);
  const sameList=(a:number[],b:number[])=>a.length===b.length&&a.every(i=>b.includes(i));

  function evidence(score:Score){
    const note=formsChanged?'Scores use original forms · ':'';
    if(timeTrial)return note+score.pairs.toLocaleString()+' matched runs across '+score.pairedBuilds+' builds · Average time saved · Standard error '+(score.se*1000).toFixed(1)+' ms';
    const estimate=score.bounds?
      `${score.gained} ${score.gained===1?'win':'wins'} gained · ${score.lost} lost · Exploratory 95% range ${signed(score.bounds[0])} to ${signed(score.bounds[1])} pp`:
      `Standard error ${score.se.toFixed(1)} ${unit}`;
    return note+`${uncertain(score)?'Uncertain · ':''}${score.pairs.toLocaleString()} races repeated without this skill across ${score.pairedBuilds} builds · ${estimate} · Used in ${score.tournamentBuilds} of ${score.builds} competing builds`;
  }
  // A check is conditional on this exact list. Never replace the search
  // evidence for other builds or the shop with these conditional scores.
  function listEstimates(check:Check):Record<number,Check['items'][number]&Estimate>{
    return Object.fromEntries(check.items.map(item=>[item.id,{
      ...item,pairs:check.n,score:item.value
    }]));
  }
  function omissionHint(item:Check['items'][number],unit:string){
    return item.bounds?
      (item.gained!=null&&item.lost!=null?`${item.gained} ${item.gained===1?'win':'wins'} gained · ${item.lost} lost · `:'')+'95% range '+signed(item.bounds[0])+' to '+signed(item.bounds[1])+' pp · Accounts for every skill tested':
      'Standard error '+(item.se*(unit==='ms'?1000:1)).toFixed(1)+' '+unit;
  }
  function preferField(mode:string,estimated:boolean,heal:boolean){
    if(isFieldOrder(mode))return true;
    // Keep direct time changes available in the time sorts. For traffic
    // skills the field estimate incorporates the chance of a valid position.
    return mode!=='impact'&&mode!=='value'&&estimated&&!heal;
  }
  function orderBy(mode:string,impact?:Record<number,Pick<Score,'score'|'net'|'expected'>>,ratings?:Record<number,FieldRank|undefined>){
    if(isFieldOrder(mode)&&ratings){
      const compare=fieldOrder(mode,ratings);
      return (a:Choice,b:Choice)=>compare(a,b)||a.display-b.display||a.id-b.id;
    }
    const expected=(c:Choice)=>mode==='efficient'?(impact?.[c.id]?.net??-Infinity)/Math.max(1,c.price):impact?.[c.id]?.expected??-1;
    const value=(c:Choice)=>(impact?.[c.id]?.score??-Infinity)/(mode==='value'?Math.max(c.price,1):1);
    return (a:Choice,b:Choice)=>(mode==='expected'||mode==='efficient'?expected(b)-expected(a):mode==='impact'||mode==='value'?value(b)-value(a)
      :mode==='price'?a.price-b.price:mode==='hint'?b.hint-a.hint:0)||a.display-b.display||a.id-b.id;
  }
  $: families=skillFamilies(shop?.owned??[],shop?.evolving?[]:shop?.choices??[],shop?.options);
  $: evolutionFamilies=families.filter(f=>f.evolution||f.steps.some(s=>shop?.options.some(e=>e.id===s.id)));
  $: shopOrder=orderBy(sort,readings.order,sort==='fieldValue'?readings.efficiencies:readings.ranks);
  $: if(!readings.hasRanks){
    if(isFieldOrder(sort))sort='display';
    if(isFieldOrder(resultOrder))resultOrder='display';
  }
  $: view=shopView(families,reference,query,scope,filter,sp,
    filter==='affordable'?raceFitFirst(shopOrder,sort==='price'?sp:undefined):shopOrder);
  $: scopes=[
    {key:'all',label:'All skills',title:'Include skills that don’t fit this race'},
    {key:'fits',label:families.some(f=>f.evolution)?'Race + evolutions':'Fits this race',
      title:evolutionNote||'Show skills that fit this race and all evolution paths'},
    {key:'recorded',label:'In-game picks',title:'Show the purchases from this career without changing My Build',
      hidden:!recorded.length||shop?.pending||shop?.sandbox}
  ] as const;
  const statuses=[
    ['any','Any status'],['affordable','Affordable'],['selected','Selected'],
    ['learned','Learned'],['locked','Locked'],['excluded','Excluded']
  ] as const;
  $: detailOffer=shop?.choices.find(c=>c.id===definition||definition!==null&&c.evo===definition);
  $: detailCost=customDraft?undefined:definition!==null&&shop?.owned.includes(definition)?'Already learned':
    detailOffer?detailOffer.price+' SP · Hint Lv. '+detailOffer.hint:undefined;
  $: manual=(ids.length||shop?.sandbox)&&(!shop?.options.length||previewReady)
    ?rows?.find(row=>row.label!=='Keep SP'&&sameList(row.ids,ids)&&formMatches(row,progress,keepGold)):undefined;
  $: numbered=params?.buildOrder?.length
    ?params.buildOrder.flatMap(label=>ranked.filter(r=>r.label===label))
    :ranked.filter(r=>r.label.startsWith('Build '));
  $: recommendations=hasSearch&&numbered.length?numbered:ranked.filter(row=>row.label!=='Your plan');
  $: defaultCards=shop&&params&&hasSearch&&(params.kind==='custom'||params.kind==='cm')
    ?buildCards(numbered,params,id=>skillName(reference,id),id=>getSkillReference(reference,id)?.branches,shop.options,shop.owned,families):[];
  $: compared=manual&&!recommendations.includes(manual)?[...recommendations,manual]:recommendations;
  $: closeRunner=params?.optimize&&goal==='solo'?params.search?.closeRunner:undefined;
  $: fasterIndex=closeRunner?numbered.findIndex(r=>r.label===closeRunner?.label):-1;
  $: personalBest=params?.optimize&&params.search?.sharedFinalists&&goal==='team'&&numbered.length
    &&numbered.every(row=>row.samples===numbered[0].samples&&row.team<=numbered[0].team)
    ?numbered.reduce((best,row,i)=>row.solo>numbered[best].solo?i:best,0):-1;
  $: balanced=personalBest>0&&role==='ace'&&params?.budget===40000&&params?.search?.conditioned
    &&!formsChanged&&numbered.every(row=>respectsRules(row,locked,excluded))?balancedAce(numbered):-1;
  $: showGaps=hasSearch&&compared.some(r=>compared.some(o=>o.gap?.leader===r.label));
  $: tradeoff=recommendations.find(row=>row.lineup[0]!==recommendations[0]?.lineup[0]);
  $: showManual=!!manual&&(displayIndex===-2||displayIndex===-1&&!params?.optimize);
  $: selectedResult=showManual?manual:recommendations[displayIndex]??recommendations[0]??manual;
  $: selectedNumber=selectedResult?numbered.indexOf(selectedResult):-1;
  $: defaultCard=defaultCards[selectedNumber];
  $: chosenTarget=compared.find(r=>r!==selectedResult&&r.label===against);
  $: comparisonLabel=chosenTarget?.label??numbered[defaultCard?.rival]?.label??'';
  // A change of reference only updates the active row. Other options keep
  // their original reference, and the optimizer's order stays intact.
  $: selectedCard=shop&&params&&defaultCard&&chosenTarget&&chosenTarget!==numbered[defaultCard.rival]
    ?comparisonCard(numbered,selectedNumber,chosenTarget,params,id=>skillName(reference,id),
      id=>getSkillReference(reference,id)?.branches,shop.options,shop.owned,families)
    :defaultCard;
  $: selectedKey=selectedResult?checkKey(selectedResult,impactBudget,finished?.identity):'';
  $: activeCheck=selectedKey&&openCheck===selectedKey?checks[selectedKey]:undefined;
  $: buildName=showManual?'My Build':selectedResult&&numbered.includes(selectedResult)
    ?'Build '+(numbered.indexOf(selectedResult)+1):selectedResult?.label??'';
  $: early=running?job.preliminary?.[earlyIndex]??job.preliminary?.[0]:undefined;
  $: report=Object.values(scores??{})[0];
  $: previewIds=ids;
  $: if(shop)void preview(shop,previewIds,edits,keepGold);
  $: raceOptions={shop:shop?.key,snapshot:field?.snapshot,source:field?.source,allies:seats,stress:trialStress,...(kind==='custom'?{pack,risk,strength,lineup,fieldSize,allyCount,debuffers}:{}),fieldMode,randomMood,auto:true,kind,preset,edits,style,
    category:trialMode?category:null,role,goal,course,event,mood,field:field?.digest};
  // Only offer samples that belong to this runner and the current race settings.
  $: opponentSamples=[
    ...(selectedResult&&params&&field&&(!running||!job.params?.optimize)
      &&(params.opponents||selectedResult.matchups.length)?[{
        id:'main',label:params.optimize?'Build search':'Build comparison',field:params.opponents,
        original:!params.optimize,coverage:params.coverage,available:field.available,
        build:{...selectedResult,name:buildName}
      }]:[]),
    ...(activeCheck?.opponents&&(!running||!job.params?.optimize)?[{
      id:'check',label:buildName+' · Skill impact',field:activeCheck.opponents
    }]:[]),
    ...progress.flatMap(e=>{
      const test=formTests[e.id];
      return e.met&&e.owned&&ready&&test?.opponents&&test.context===contextKey(raceOptions,previewIds,keepGold,e.id)
        ?[{id:'evo-'+e.id,label:skillName(reference,e.gold)+' · Evolution test',field:test.opponents}]:[];
    })
  ] satisfies OpponentSample[];
  $: sample=opponentSamples.find(s=>s.id===reportSource)??opponentSamples[0];
  $: searchGold=params?.searchGold??params?.keepGold??[];
  $: formsChanged=!!scores&&!same(keepGold,searchGold);
  $: teams=field?.teamStyles??[];
  $: band=teams.filter((_,i)=>!guestTeams.has(i)&&(fieldMode==='mixed'||(fieldMode==='strong')===(i<Math.floor(teams.length/2))));
  $: selectedTeams=style?band.filter(trio=>trio.includes(style)):band;
  $: teamCount=selectedTeams.length;
  function countStrategies(teams:number[][],perTeam=false){
    const counts=styles.map(()=>0);
    for(const trio of teams){
      for(let i=0;i<trio.length;i++){
        if(!perTeam||trio.indexOf(trio[i])===i)counts[trio[i]]++;
      }
    }
    return counts;
  }
  $: distribution=countStrategies(selectedTeams);
  $: teamsByStrategy=countStrategies(band,true);
  $: unlockedBudget=(shop?.budget??0)-picked.filter(c=>locked.includes(c.id)).reduce((sum,c)=>sum+c.price,0);
  $: toScore=kind==='custom'&&space?space.eligible:
    shop?.choices.filter(c=>!c.conflict&&!excluded.includes(c.id)&&!sp.fixedGroups.has(c.group)&&c.price<=unlockedBudget).length??0;
  $: if(mounted)countSpace(shop,edits,locked,excluded,keepGold,goal,!!busy||running,mood,
    kind==='custom'?{fieldSize,allyCount,pack,lineup}:undefined);
  $: minRaces=space?.minRaces??2000;
  $: maxRaces=space?.maxRaces??2147483647;
  $: planned=searchMode==='custom'?raceCountInput(customRaces):space?.budgets[searchMode]??(searchMode==='quick'?20000:40000);
  $: invalidBudget=!Number.isSafeInteger(planned)||planned<minRaces||planned>maxRaces;
  $: estimatedTime=space?.rate&&!invalidBudget?duration(planned/space.rate):undefined;
  $: canSweep=!!field&&teamCount>=32;
  $: sweepSize=Math.ceil(teamCount/(points?1:2));
  $: comparisonRaces=(n||sweepSize).toLocaleString();
  $: comparisonHint=trialStress
    ? `Each build runs ${comparisonRaces} races with HP drain and ${comparisonRaces} without it, using the same seeds.`
    : `Each skill build runs ${comparisonRaces} races. `+
      (timeTrial?'All builds use the same seeds.':
        !field?'All builds face the same practice opponents.':
        n===0?'All covers every eligible team.'+(!points&&teamCount%2?' One team repeats to fill the last race.':''):
        'All builds face the same opponents in each race. Larger samples take longer.');
  $: ready=timeTrial||trialMode||!!field;
  $: learnedCount=shop?.owned.length===1?'1 learned skill':`${shop?.owned.length??0} learned skills`;
  $: asBuilt=!!shop?.sandbox&&!toScore&&!ids.length;
  $: comparing=!asBuilt&&(preparingComparison||running&&!job.params?.optimize);
  $: comparisonBlocked=!ready?'No opponents available':usesOpponents&&teamCount<32?'At least 32 teams required':
    !n&&!canSweep?'Choose a comparison size':!ids.length&&!shop?.sandbox&&(shop?.pending||shop?.modified)?'Select a skill to compare':'';
  $: canOptimize=!!state&&(asBuilt||!!toScore&&!invalidBudget)&&(!usesOpponents||pendingUpdate||teamCount>=32);
  $: if(!busy&&state&&n===0&&!canSweep)n=4096;
  $: if(!busy&&state&&formPairs===0&&!canSweep)formPairs=4096;
  $: if(!Object.keys(scores??{}).length){
    if(['expected','efficient'].includes(sort))sort='impact';
  }
</script>

{#snippet conditionIcon(key:string,value:number)}
  {#if key==='season'&&value===5}
    <SimSymbol name="blossom" size={18}/>
  {:else if key==='season'||key==='weather'}
    <GameIcon name={key+'-'+value} size={20}/>
  {:else if key==='time'&&value>=2&&value<=4}
    <img class="time-icon" src={'./icons/time-'+value+'.png'} alt="" width="19" height="19"/>
  {:else if key==='ground'}
    <SimSymbol name={track?.surface===2?'dirt':'ground'} size={18}/>
  {:else}
    <SimSymbol name="dawn" size={18}/>
  {/if}
{/snippet}

{#snippet savingsLine(edit:NonNullable<ReturnType<typeof cheaperBoost>>,source?:Row)}
  <div class="boost-saving">
    <div class="boost-info">
      <b title="Same speed increase, duration and activation conditions on this course. The change preserves evolution progress.">Same boost · Opens room for {skillName(reference,edit.unlocks[0].id)}{edit.unlocks.length>1?' or '+(edit.unlocks.length-1)+' more':''}</b>
      <div>
        {#each [edit.from,edit.to] as item,index}
          {#if index}<span aria-hidden="true">→</span>{/if}
          <button type="button" class="boost-name" onclick={()=>inspect(item.id)}>
            <GameIcon name={skillIconKey(reference,item.id)} size={18}/>
            <span>{skillName(reference,item.id)}</span><span class="boost-price">{item.price} SP</span>
          </button>
        {/each}
      </div>
    </div>
    {#if source}
      <button type="button" {disabled} class="swap-boost" onclick={()=>pick({ids:edit.ids,evolved:source.evolved})}
        title="Copy this list with the cheaper skill to My Build. Race it separately to compare results.">Copy swap to My Build</button>
    {:else}
      <button type="button" {disabled} class="swap-boost" onclick={()=>applySelection(edit.ids,keepGold)}>Swap in My Build</button>
    {/if}
  </div>
{/snippet}

{#snippet formComparison(evo:Evolution)}
  {@const test=formTests[evo.id]}
  {@const match=test&&test.context===contextKey(raceOptions,previewIds,keepGold,evo.id)}
  {#if !timeTrial&&evo.met&&evo.owned&&ready}
    <div class="test-forms">
      <select aria-label={skillName(reference,evo.gold)+' races per version'} disabled={disabled} bind:value={formPairs}>
        {#each [512,2048,4096,8192,16384] as size}<option value={size}>{size.toLocaleString()} races each</option>{/each}
        {#if canSweep}<option value={0}>All eligible teams</option>{/if}
      </select>
      <button disabled={disabled||!previewReady} title="Run the gold and evolved versions against the same opponents under the same conditions."
        onclick={()=>testForms(evo.id)}>{testingForm===evo.id?'Racing…':match?'Retest forms':'Compare forms'}</button>
    </div>
    {#if failedForm===evo.id&&formError}<small class="warn" role="alert">{formError}</small>{/if}
    {#if match}
      {@const metric=test.stats[points?'points':goal==='team'?'team':'personal']}
      {@const [low,high]=formBounds(metric)}
      <div class="form-stats">
        <small>{test.n.toLocaleString()} races per version{test.teams?' · '+test.teams.toLocaleString()+' teams':''}{shop?.evolving?'':' · '+previewIds.length+' purchases'}</small>
        <div><small></small><small>Gold</small><small>Evo</small><small>Change</small></div>
        {#each Object.entries(test.stats) as [stat,s]}
          {@const pt=stat==='points'}
          {@const [lower,upper]=formBounds(s)}
          {@const clear=lower>0||upper<0}
          <div title={`95% range ${signed(lower)} to ${signed(upper)} ${pt?'pts':'pp'} · ${s.gained} gained · ${s.lost} lost`}>
            <span>{stat==='team'?'Team WR':pt?'Points':'Personal WR'}</span>
            <span>{s.gold.toFixed(1)}{pt?'':'%'}</span>
            <span>{s.evolved.toFixed(1)}{pt?'':'%'}</span>
            <b class:good={clear&&s.delta>0} class:warn={clear&&s.delta<0}>{signed(s.delta)}{pt?'':' pp'}</b>
          </div>
        {/each}
        <small title={points?'Approximate 95% range on matched fields.':'95% range for this build on matched fields. Both forms race the same opponents and seed.'}>
          {low>0?'Evolved leads':high<0?'Gold leads':'Too close to call'} · {signed(low)} to {signed(high)} {unit}
        </small>
      </div>
    {/if}
  {/if}
{/snippet}

{#snippet fieldSorts()}
  <option value="field">Impact</option>
  <option value="fieldValue">Impact per SP</option>
{/snippet}

{#snippet skillScore(c:Choice,evolved:boolean)}
    {@const measured=scores?.[c.id]}
    {@const data=readings.byForm.get(evolved?c.evo!:c.id)}
    {#if data}
      {@const score=data.score}
      <AdvisorSkillMeters estimate={data.measured?score:undefined} {unit} price={c.price} scale={readings.scale} spurtScale={readings.spurtScale}
        rate={data.rate} estimated={data.estimated} hint={data.hint} recovery={data.recovery}
        rating={data.rank} usage={data.usage} showField={preferField(sort,data.estimated,!!data.recovery)} bySP={sort==='fieldValue'}
        missing="No trigger"
        extra={trialMode&&score.expected!=null?((score.net??score.expected)/Math.max(1,c.price)).toFixed(2)+' net pts/SP':undefined}/>
    {:else if savedRanks.has(evolved?c.evo!:c.id)}
      {@const form=evolved?c.evo!:c.id}
      <AdvisorSkillMeters estimate={undefined} {unit} price={c.price} scale={1} rate={undefined}
        rating={savedRanks.get(form)} showField bySP={sort==='fieldValue'} hint={fieldHelp}/>
    {:else if measured&&c.evo}
      <small class="form-label">{measured.evolvedPairs&&measured.evolvedPairs<measured.pairs?'No separate estimate':evolved?'Gold only':'Evolution only'}</small>
    {:else if kind==='custom'&&(space?.blocked?.includes(c.id)||current&&params?.expectation?.blocked?.includes(c.id))}
      <small class="impact" title="No eligible position, starting gate or target in this field. You can still test it in My Build.">Blocked by field</small>
    {:else if kind==='custom'&&space?.triggerOnly?.includes(c.id)}
      <small class="impact" title="No rival can be hit. Advisor considers this purchase only to help another skill or evolution.">Support only</small>
    {:else if report}
      <small class="impact">{excluded.includes(c.id)?'Excluded':locked.includes(c.id)?'Locked':'No estimate'}</small>
    {:else if !measured&&!evolved&&trialMode&&c.award&&c.coverage!=null}
      <small>{c.fixed?percent(c.coverage,1)+' active · '+(c.coverage*c.award).toFixed(1)+' pts':c.award.toLocaleString()+' pts per activation'}</small>
    {/if}
{/snippet}

{#snippet skillEvolution(evo:Evolution)}
  {@const usage=state?.evolutionUsage?.[evo.id]}
  {#if usage?.total||(!timeTrial&&evo.met&&evo.owned&&ready)}
    <div class="evo-choice">
      {#if usage?.total}
        <small class="adoption" title={`Same outfit in the selected dataset · ${usage.total-usage.gold-usage.evolved} had neither form`}>
          <b>{usage.evolved} / {usage.total}</b> evolved · {usage.gold} kept gold
        </small>
      {/if}
      {@render formComparison(evo)}
    </div>
  {/if}
{/snippet}

{#snippet skillRows(list:SkillFamily[])}
  <AdvisorSkills {reference} families={list} budget={sp} {locked} {excluded} {disabled} sandbox={!!shop?.sandbox}
    {progress} {previewReady} {chooseForm} {toggle} {rule} {inspect} {skillScore} {skillEvolution}/>
{/snippet}

{#snippet buildGap(row:Row)}
  {@const leader=row.gap?.leader??row.label}
  {@const group=compared.filter(other=>other.gap?.leader===leader)}
  {@const tied=group.some(other=>other.gap?.delta===0)}
  {@const unclear=!timeTrial&&!points&&!row.gap&&group.some(other=>other.gap&&closeGap(other.gap))}
  {#if showGaps&&group.length}
    <small class="gap" class:good={!row.gap&&!tied&&!unclear}
      title={row.gap?gapHint(row.gap,points):unclear?'Highest measured win rate. At least one other build is within sampling uncertainty.':undefined}>
      {#if tied&&(!row.gap||row.gap.delta===0)}Tied for best
      {:else if row.gap}{closeGap(row.gap)?'Too close to call':signed(row.gap.delta*(timeTrial?1000:points?1:100))+' '+unit}
      {:else if unclear}No clear lead
      {:else}{timeTrial?'Fastest average':'Highest estimate'}{/if}
    </small>
  {/if}
{/snippet}

{#snippet myBuildTab(preliminary=false)}
  <button class="my-build" class:chosen={!preliminary&&showManual} aria-pressed={!preliminary&&showManual}
    onclick={()=>{if(!preliminary&&manual){displayIndex=-2;against='';reportSource='main'}
      else shopList?.scrollIntoView({block:'start'})}}>
    <small>My Build</small>
    {#if !preliminary&&manual}
      {@render buildStats(manual)}
      {@render buildGap(manual)}
      {#if tradeoff||manual.evolved.length}
        <small class="role">{tradeoff?styles[manual.lineup[0]]:''}{tradeoff&&manual.evolved.length?' · ':''}{manual.evolved.length?evoCount(manual):''}</small>
      {/if}
    {:else}
      <b>{running&&!job.params?.optimize?'Testing…':'Not yet tested'}</b>
      <small>{#if asBuilt&&shop}{learnedCount}{:else}{skillCount(picked.length)} · {picked.reduce((v,c)=>v+c.price,0).toLocaleString()} SP{/if}</small>
    {/if}
  </button>
{/snippet}

{#snippet buildStats(row:Pick<Row,'samples'|'solo'|'team'|'value'|'cost'|'ids'|'fastDecile'|'medianTime'>&{empty?:number|null;advice?:Advice})}
  {#if timeTrial}
    <b class="trial-clock" title={row.medianTime!=null?typicalHelp:'Average finish time'}>{row.medianTime!=null?'Typical':'Average'} · {timeLabel(row.medianTime??-row.value)}</b>
    {#if row.fastDecile!=null}<small title={peakHelp}>Peak · {timeLabel(row.fastDecile)}</small>{/if}
    {#if kind==='custom'&&row.advice?.endurance}
      {@const forecast=row.advice.endurance}
      <small class="risk-estimate" title={'Estimated chance of running out of HP in this field · '+rivalRange(forecast)}>
        <span>Est. HP risk</span><span class="hp-range">{fieldRiskRange(forecast)}</span>
      </small>
    {:else}
      <small title="Baseline chance of running out of HP">{percent(row.empty??0,row.samples)} exhausted</small>
    {/if}
  {:else}
  {#if points}<b class="pts">{row.value.toFixed(1)} pts</b>{/if}
  <span class="rates">
    <span class:objectiveRate={goal==='solo'}><small>Personal WR</small><b>{percent(row.solo,row.samples)}</b></span>
    <span class:objectiveRate={goal==='team'}><small>Team WR</small><b>{percent(row.team,row.samples)}</b></span>
  </span>
  {/if}
  <small class="sp">{#if shop?.sandbox&&!row.ids.length}{learnedCount}{:else}{row.cost.toLocaleString()} SP · {skillCount(row.ids.length)}{/if}</small>
{/snippet}

<div class="advisor" class:editing-custom={sourceMode==='custom'&&!!customDraft}>
  <div class="source-bar">
    <div class="sources" role="group" aria-label="Runner source">
      <button disabled={!!busy||running} aria-pressed={sourceMode==='career'} class:chosen={sourceMode==='career'} onclick={()=>sourceMode!=='career'&&switchSource('career')}>
        <svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true"><rect x="3" y="3" width="18" height="14" rx="3"/><path d="M8 21h8m-4-4v4M7 10h2l2-4 2 8 2-4h2"/></svg>Career
      </button>
      <button disabled={!!busy||running} aria-pressed={sourceMode==='custom'} class:chosen={sourceMode==='custom'} onclick={()=>sourceMode!=='custom'&&switchSource('custom')}>
        <svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true"><path d="m4 15 11-11a3 3 0 0 1 5 5L9 20l-6 1zM14 6l4 4M12 20h9"/></svg>Custom
      </button>
    </div>
    {#if sourceMode==='career'}
      <span class:good={shop?.pending}>{busy||(!captureEnabled?'Capture off':shop?.pending?'Final selection':shop?'Saved career':'Waiting for final selection')}</span>
      {#if state?.selection&&shop&&job.phase==='idle'}<span>Build restored · Run again for current results</span>{/if}
      {#if !captureEnabled}<button class="settings-link" disabled={!!busy} onclick={openCollection}>Collection settings</button>{/if}
    {:else if customDraft}<span>Draft · This session</span>{/if}
  </div>
  {#if sourceMode==='custom'&&customDraft}
    {#key customDraft.uma.id+'-'+importVersion}
    <AdvisorCustom {reference} {inspect} bind:draft={customDraft} busy={!!busy} {error} onApply={applyCustom}
      onCancel={customRunnerData?cancelCustom:undefined} onScan={()=>scanOpen=true}/>
    {/key}
  {:else if !shop&&!running}
    <section class="waiting">
      {#if busy}<h2 role="status">{busy}</h2>
      {:else if error}<p role="alert" class="warn">{error}</p>
      {:else if captureEnabled&&state?.incomplete}
        <h2>Final selection detected</h2>
        <p>The capture is missing race history or skill data for this career. Your last comparison is still saved.</p>
      {:else if sourceMode==='career'}
        <h2>{captureEnabled?'No final selection captured':'Career capture is off'}</h2>
        <p>{!captureEnabled?'Enable collection in Settings.':
          'Reach skill selection after the last race in game. Your runner and skill shop will appear here.'}</p>
      {/if}
      {#if !busy}<div class="controls">
        {#if sourceMode==='career'}
          <button onclick={()=>switchSource('career')}>Reload career</button>
          <button class="run" onclick={()=>switchSource('custom')}>Use custom runner</button>
        {:else}<button onclick={editCustom}>Edit custom runner</button>{/if}
      </div>{/if}
    </section>
  {:else}
  <div class="grid">
    <div class="stack primary-flow">
      <section class="hero">
        {#if state&&shop&&uma}
          <div class="profile"><Portrait {uma} size={66}/>
            <div><h2>{name(uma)}</h2><small>{reference.metadata.outfits[uma.cardId]??'Grandmasters'}</small>
              <div class="profile-grades"><span>{styles[shop.focal.strategy]} <GameIcon name={'rank-'+shop.focal.strategyAptitude} label={shop.focal.strategyAptitude} size={16}/></span>
                <span>{distanceBand(track?.distance)} <GameIcon name={'rank-'+shop.focal.distance} label={shop.focal.distance} size={16}/></span>
                <span>{surfaceLabel(track?.surface)} <GameIcon name={'rank-'+shop.focal.surface} label={shop.focal.surface} size={16}/></span></div></div></div>
        {:else}<h2>Runner</h2>{/if}
        <div class="controls">
          {#if sourceMode==='custom'}
            <button disabled={disabled} onclick={editCustom}>Edit runner &amp; shop</button>
            <button disabled={disabled} onclick={()=>scanOpen=true}>Import screenshots</button>
          {:else}
            {#if shop&&!shop.evolving}<div class="edit-actions">
              <button disabled={disabled} onclick={()=>shop&&editRunner(shop)}>Edit runner</button>
              {#if shop.modified}<button disabled={disabled} onclick={()=>configure({})}>Reset edits</button>{/if}
            </div>{/if}
            <button disabled={disabled} onclick={()=>switchSource('career')}>Reload career</button>
          {/if}
        </div>
      </section>
      {#if state&&shop&&uma}
        {#if editing&&draft.stats}
          <form class="editor" onsubmit={e=>{e.preventDefault();applyRunner()}}>
            <div class="line"><h3>Runner settings</h3><small>Simulation only</small></div>
            <div class="inputs">
              <label>Available SP<input required type="number" min="1" max="99999" bind:value={draft.budget}/></label>
              <label>Fans<input required type="number" min="0" bind:value={draft.fans}/></label>
              {#if draft.aptitudes}<label>Strategy<select bind:value={draft.strategy}>{#each styles.slice(1,5) as text,i}<option value={i+1}>{text}</option>{/each}</select></label>{/if}
              <label class="fast"><input type="checkbox" bind:checked={draft.fast}/> Fast Learner</label>
            </div>
            <div class="inputs five">{#each statNames as stat}
              <label>{stat==='wisdom'?'Wit':stat}<input required type="number" min="1" max="2000" value={draft.stats[stat]} oninput={e=>{if(draft.stats)draft.stats[stat]=e.currentTarget.valueAsNumber}}/></label>
            {/each}</div>
            {#if draft.aptitudes}
              <div class="inputs grades">{#each Object.entries(aptitudeLabels) as [key,label]}
                <label>{label}<select value={draft.aptitudes[key]} onchange={e=>{if(draft.aptitudes)draft.aptitudes[key]=e.currentTarget.value}}>{#each grades as grade}<option>{grade}</option>{/each}</select></label>
              {/each}</div>
            {/if}
            <div class="controls"><button type="submit" class="run" disabled={!!busy}>Apply settings</button><button type="button" disabled={!!busy} onclick={()=>editing=false}>Cancel</button></div>
          </form>
        {/if}
      {/if}
      <section class="setup">
        <div class="line">
          <div class="controls modes">{#each modes as mode,i}
            <button disabled={disabled||mode[0]==='loh'} title={mode[0]==='loh'?'Not yet available':undefined} class:chosen={kind===mode[0]} aria-pressed={kind===mode[0]} onclick={()=>changeMode(mode[0])}>
              <svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-linecap="round" stroke-width="1.8">
                <path d={['M6 3h12v6a6 6 0 0 1-12 0ZM6 5H2q0 7 5 7M18 5h4q0 7-5 7M12 15v5M8 21h8','M12 2 3 5v6q0 6 9 11 9-5 9-11V5ZM8 12l3 3 5-6','M2 20v-9h6v9M8 20V4h8v16M16 20v-6h6v6ZM2 20h20','M3 6h4m4 0h10M3 12h10m4 0h4M3 18h4m4 0h10M7 4v4h4V4ZM13 10v4h4v-4ZM7 16v4h4v-4Z'][i]}/>
              </svg>{mode[1]}
            </button>
          {/each}</div>
        </div>
        <div class="controls course" class:three={kind==='custom'} class:trials={trialMode}>
          {#if trialMode}
            <label>Distance<select disabled={disabled} aria-label="Distance" value={category} onchange={e=>chooseCategory(e.currentTarget.value)}>
              {#each Object.keys(groups) as group}<option>{group}</option>{/each}
            </select></label>
          {:else if kind==='cm'}
            <label class="event">Event<select aria-label="Event preset" disabled={disabled} value={preset} onchange={e=>applyPreset(e.currentTarget.value)}>
              {#each presets.events.filter(p=>p.kind===kind).reverse() as p}
                <option value={p.id} disabled={!p.courseId||!reference.courses[p.courseId]}>CM {p.number} · {p.name} · {p.date}{p.predicted?' *':''}</option>
              {/each}
            </select></label>
          {:else}
            <label class="event"><span class="parameter"><SimSymbol name="track" size={17}/>Course</span><select aria-label="Course" disabled={disabled} value={course.courseId} onchange={e=>{course.courseId=+e.currentTarget.value;void load(false,undefined,true)}}>
              {#each Object.values(reference.courses).sort((a,b)=>a.trackName.localeCompare(b.trackName)||a.distance-b.distance) as c}
                <option value={c.id}>{c.name}</option>
              {/each}
            </select></label>
          {/if}
          <div class="strategy" role="group" aria-label="Strategy">
            <span>Strategy</span>
            <div>{#each ['Front Runner','Pace Chaser','Late Surger','End Closer'] as title,i}
              {@const grade=uma?.aptitudes?.[['front','pace','late','end'][i]]}
              <AdvisorRole code={i+1} trialIcon {title} ariaLabel={title} pressed={shop?.focal.strategy===i+1}
                disabled={!!(disabled||!uma?.aptitudes||shop?.evolving)} pick={()=>chooseStrategy(i+1)} {grade}/>
            {/each}</div>
          </div>
          {#if usesOpponents}
          <div class="strategy" role="group" aria-label="Role">
            <span>Role</span>
            <div>
              <AdvisorRole code={7} {disabled} pressed={role==='ace'} title="Explore builds from runners using this strategy" pick={()=>role='ace'}/>
              <AdvisorRole code={6} {disabled} pressed={role==='debuffer'} title="Explore rival-targeting skills and debuffer builds. Team wins rewards helping either teammate." pick={()=>role='debuffer'}/>
            </div>
          </div>
          {/if}
          {#if kind==='cm'}
            <label>Objective<select aria-label="Objective" disabled={disabled} bind:value={goal}>
              <option value="solo">Runner wins</option><option value="team">Team wins</option>
            </select></label>
          {/if}
          {#if timeTrial}
              <label class="hp-drain"><span>Stamina pressure <span class="hp-info" aria-hidden="true">?</span></span>
                <select aria-label="Stamina pressure" aria-describedby="hp-drain-help" {disabled} value={pressure} onchange={e=>changePressure(e.currentTarget.value)}>
                  <option value="auto">Auto</option>
                  <optgroup label="Rival debuffers">
                    {#each Array.from({length:rivalCap+1},(_,i)=>i) as count}
                      <option value={'r'+count}>{debufferLabel(count)}</option>
                    {/each}
                  </optgroup>
                  <optgroup label="HP drain at halfway">
                    {#each Array.from({length:30},(_,i)=>i+1) as amount}
                      <option value={String(amount)}>−{amount}% max HP</option>
                    {/each}
                  </optgroup>
                </select>
                <span id="hp-drain-help" role="tooltip">{drainHint}</span>
              </label>
          {/if}
        </div>
        {#if kind==='custom'}
          <div class="conditions">
            {#each conditions as item}
              <label><span class="parameter">{@render conditionIcon(item[0],course[item[0]])}{item[1]}</span><select aria-label={item[1]} value={course[item[0]]} disabled={disabled} onchange={e=>{course[item[0]]=+e.currentTarget.value;void load(false,undefined,true)}}>
                {#each item[2] as text,i}{#if i}<option value={i}>{text}</option>{/if}{/each}
              </select></label>
            {/each}
            <label><span class="parameter"><SimSymbol name="trophy" size={17}/>Grade</span><select aria-label="Grade" disabled={disabled} value={course.grade} onchange={e=>{course.grade=+e.currentTarget.value;void load(false,undefined,true)}}>
              {#each [100,200,300,400,700,800,900] as g,i}<option value={g}>{['G1','G2','G3','Open','Pre-Open','Maiden','Debut'][i]}</option>{/each}
            </select></label>
            <label><span class="parameter"><SimSymbol name={randomMood?'shuffle':'heart'} size={17}/>Mood</span><select aria-label="Mood" title={timeTrial?'Same mood for every build':'Applies to every runner. Random draws a mood per runner and shares it across builds.'} disabled={disabled} value={randomMood?0:mood} onchange={e=>{const v=+e.currentTarget.value;if(kind==='custom'&&shop)void configure(edits,keepGold,ids,v);else{randomMood=!v;mood=v||5}}}>
              {#each ['Random mood','Awful','Bad','Normal','Good','Great'] as text,i}{#if i||!timeTrial}<option value={i}>{text}</option>{/if}{/each}
            </select></label>
          </div>
        {:else if track}
          <div class="context">
            {#if trialMode}
              <span class="parameter venue"><SimSymbol name="track" size={18}/>{category} · {raceCount} layouts</span>
              <span class="parameter"><SimSymbol name="trophy" size={17}/>Skill, start and positioning points</span>
              <span>Career NPCs</span>
            {:else}
              <div class="course-facts">
                <span class="parameter venue"><SimSymbol name="track" size={19}/>{track.trackName}</span>
                <span class="parameter"><SimSymbol name="race" size={17}/>{track.distance} m</span>
                <span class="parameter surface" class:dirt={track.surface===2}>
                  <SimSymbol name={track.surface===2?'dirt':'ground'} size={18}/>{surfaceLabel(track.surface)}
                </span>
                <span class="parameter">
                  <SimSymbol name={track.turn===1?'right':track.turn===2?'left':'straight'} size={17}/>
                  {track.turn===1?'Right':track.turn===2?'Left':'Straight'}{circuit?' · '+circuit:''}
                </span>
              </div>
            {/if}
            <div class="course-facts">
              {#if !trialMode}
                {#each conditions as item}
                  <span class="parameter" title={item[1]}>
                    {@render conditionIcon(item[0],course[item[0]])}{item[2][course[item[0]]]}
                  </span>
                {/each}
              {/if}
              {#if randomMood}
                <span class="parameter"><SimSymbol name="shuffle" size={17}/>Random mood</span>
              {:else}
                <span class="parameter" title="Mood"><GameIcon name={'mood-'+mood} label={['','Awful','Bad','Normal','Good','Great'][mood]+' mood'} size={19}/></span>
              {/if}
              {#if eventPreset?.predicted}<span class="projected" title="The event schedule is projected">* Projected</span>{/if}
            </div>
          </div>
        {/if}
        {#if kind==='custom'}
          <AdvisorSoloOptions bind:pack bind:risk bind:strength bind:slots bind:allyCount strategy={shop?.focal.strategy??0} {disabled}/>
          {#if state?.packPreview&&shop}
            <div class="compact-field"><AdvisorFieldPreview preview={state.packPreview} {pack} {slots} {allyCount} {debuffers} stress={trialStress}/></div>
          {/if}
        {:else if usesOpponents}
        <div class="line opponents">
          <div class="controls opponent-info">
            <strong>Opponents</strong>
            {#if busy==='Loading race settings…'||!state}
              <small role="status">{busy}</small>
            {:else}
              <span class="dataset-name" title={source?.name}>
                {#if field?.local}Imported · {/if}
                {sourceName}{substitute?' stand-ins':''}
              </span>
              {#if field}
                <small title={checkedAt&&!field.local?'Checked '+when(checkedAt):undefined}>
                  {teamCount.toLocaleString()} {filtered?'of '+field.count.toLocaleString()+' ':''}teams{field.sample<field.available?' · Sample':''}
                </small>
              {/if}
              {#if canSkip&&field&&!transfer}
                <select class="refresh-choice" aria-label="Opponent update" title={field.retrieved?'Downloaded '+when(field.retrieved):undefined} bind:value={preferSaved} disabled={disabled}>
                  <option value={false}>Update on Optimize</option>
                  <option value={true}>Use saved teams</option>
                </select>
              {:else if updateMessage}<small role="status">{updateMessage}</small>
              {:else if pendingUpdate&&!transfer}<small>Downloads on Optimize</small>
              {:else if checkedAt&&!field?.local}<small>Checked {when(checkedAt)}</small>{/if}
            {/if}
          </div>
          <div class="controls">
            <button class:chosen={filtersOpen||filtered} class="filters" aria-expanded={filtersOpen} aria-controls="advisor-filters"
              onclick={()=>filtersOpen=!filtersOpen}>
              <svg aria-hidden="true" width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round">
                <path d="M2 4h3m4 0h5M2 12h6m4 0h2"/><circle cx="7" cy="4" r="2"/><circle cx="10" cy="12" r="2"/>
              </svg>
              {filtered?'Filters on':'Filters'}
            </button>
          </div>
        </div>
        {#if substitute&&source&&state&&busy!=='Loading race settings…'}
          <small class="stand-in">No matching event data. {sourceName} teams keep their grades from {source.name}.</small>
        {/if}
        <section class="dataset" id="advisor-filters" hidden={!filtersOpen}>
          <div class="dataset-grid">
            <label>Rank
              <select disabled={disabled||!field} bind:value={fieldMode}><option value="mixed">All ranks</option><option value="strong">Upper half</option><option value="reserve">Lower half</option></select>
            </label>
            <label>Each team must include
              <select disabled={disabled||!field} bind:value={style}>
                <option value={0}>Any strategy</option>
                {#each roleOrder as id}<option value={id}>{styles[id]} ({teamsByStrategy[id].toLocaleString()})</option>{/each}
              </select>
            </label>
            {#if filtered}<button disabled={disabled} onclick={()=>{fieldMode='mixed';style=0}}>Clear filters</button>{/if}
            {#if state}
              <button disabled={disabled} onclick={()=>load(true)} title={field?.local?'Replace imported teams with the public snapshot':'Check for a newer snapshot, including after an event ends'}>
                {field?.local?'Use '+opponentProvider:field?'Check for updates':'Download now'}
              </button>
            {/if}
            <input type="file" accept=".json" bind:this={fileInput} hidden onchange={()=>importPages(fileInput.files?.[0])}/>
            <button class="import" disabled={disabled} onclick={()=>fileInput.click()} title={'Import the '+sourceName+' manifest entry and six ranked team pages'}>Import JSON</button>
          </div>
        </section>
        {#if field&&teamCount<32}<small class="warn">At least 32 teams required. Broaden the opponent filters.</small>{/if}
        {#if state&&!shop?.evolving&&(substitute||refreshFailed||!field)}
          <button class="offline" disabled={disabled} onclick={offlineEvent} title="Keep the course and conditions. Estimate a nine-runner field without downloading teams.">Use this course in Custom race</button>
        {/if}
        {/if}
        {#if state&&shop&&uma&&!shop.evolving}
          <div class="search-plan">
            {#if asBuilt}
              <label>Races<select aria-label="Test races" disabled={disabled} bind:value={n}>
                {#each comparisonSizes as count}<option value={count}>{count.toLocaleString()}</option>{/each}
                {#if canSweep}<option value={0}>All · {sweepSize.toLocaleString()}</option>{/if}
              </select></label>
            {:else}
              <div class="search-modes" role="group" aria-label="Search mode">
                {#each searchModes as [id,label]}
                  <button class:chosen={searchMode===id} disabled={disabled} aria-pressed={searchMode===id}
                    onclick={()=>searchMode=id}>{label}</button>
                {/each}
              </div>
            {/if}
            <div class="race-budget">
              {#if asBuilt}
                <small>{learnedCount} · No eligible purchases</small>
              {:else}
                {#if searchMode==='custom'}
                  <label class="custom-count">
                    <input type="text" inputmode="numeric" aria-label="Total races" aria-invalid={invalidBudget}
                      disabled={disabled} bind:value={customRaces} onfocus={e=>e.currentTarget.select()}
                      onblur={()=>{if(!invalidBudget)customRaces=planned.toLocaleString('en-US')}}/>
                    races
                  </label>
                {:else}
                  <b>{(running&&job.params?.optimize?job.total??planned:planned).toLocaleString()} races</b>
                {/if}
                {#if invalidBudget}
                  <small class="invalid" role="alert">{planned>maxRaces?'Maximum '+maxRaces.toLocaleString()+' races':'Enter a whole number of at least '+minRaces.toLocaleString()}</small>
                {:else if !running}
                  <small title="Estimates use completed searches for this course and objective on this device.">
                    {searchMode==='quick'?'5 s target':estimatedTime?'About '+estimatedTime:''}
                  </small>
                {/if}
              {/if}
            </div>
            {#if running}<button class="stop" onclick={()=>action('cancel')}>Stop</button>
            {:else}
              <div class="controls execute">
                {#if refreshFailed&&ready&&teamCount>=32}
                  <button disabled={disabled||!canOptimize} onclick={()=>optimize(true,asBuilt)}>{asBuilt?'Test with saved teams':'Optimize with saved teams'}</button>
                {/if}
                <button class="run" disabled={disabled||!canOptimize}
                  title={asBuilt?'Run with the current learned skills':!toScore?'No more skills fit. Compare your selection or adjust the rules.':pendingUpdate?'Check '+opponentProvider+' for '+sourceName+' teams before racing':undefined}
                  onclick={()=>optimize(false,asBuilt)}>{transfer?.search?'Gathering teams…':asBuilt?'Test runner ↗':'Optimize ↗'}</button>
              </div>
            {/if}
          </div>
          {#if running&&!comparing}
            <div class="progress">
              <small role="status">{job.recovered?'Retrying on CPU':job.stage??'Simulating'}{job.count?' · '+job.scored+'/'+job.count+' skills':''}</small>
              <progress aria-label="Search progress" value={job.done} max={job.total}></progress>
              <small>{job.done?.toLocaleString()} / {job.total?.toLocaleString()}</small>
            </div>
          {/if}
        {/if}
      </section>
      {#if error||job.phase==='error'}<p class="warn" role="alert">{error||job.message}</p>{/if}
      {#if transfer}
        <AdvisorDownload {transfer} source={sourceName} cancel={stopTransfer}
          skip={transfer.search&&canSkip&&teamCount>=32?useSavedDuringDownload:undefined}/>
      {/if}
      {#if state&&shop&&uma}
        {#if !shop.evolving&&!timeTrial}
          <AdvisorAces {reference} roster={state.roster} rosterAt={state.rosterAt} {refreshRoster} bind:guests={state.guests} {token} digest={field?.digest??''} skillIds={field?.skillIds??[]} hasRecords={field?.hasRecords??false} bind:allies {onPick} rotating={!trialMode} runner={uma.charaId}
            {disabled} dataset={sourceName} local={field?.local??false} distance={distanceBand(track?.distance)} surface={surfaceLabel(track?.surface)}/>
        {/if}
      {/if}
    </div>
    <aside class="stack overview">
      {#if state&&shop&&uma}
        <section class="sheet">
          <div class="line"><h3>Runner stats</h3><small>{uma.fans?.toLocaleString() ?? '—'} fans</small></div>
      <div class="stats">{#each statNames as stat,i}<div><GameIcon name={`stat-${stat}`} size={22}/><strong>{uma.stats[stat]}</strong><div class="bar"><i style:width={Math.min(100,uma.stats[stat]/16)+'%'} style:background={colors[i]}></i></div><small>{stat==='wisdom'?'Wit':stat}</small></div>{/each}</div>
      <div class="budget">{#if shop.evolving}<small>Evolution selection</small><strong>0 SP</strong>{:else}<small>Available SP</small><div><strong>{remaining.toLocaleString()}</strong>{#if remaining!==shop.budget} / {shop.budget.toLocaleString()}{/if}</div><small>{saving?saving+' saved · ':''}{shop.fast?'Fast Learner':'No Fast Learner'}</small>{/if}</div>
        </section>
        {#if timeTrial}
          {#if state.packPreview}
            <section class="side-field"><AdvisorFieldPreview preview={state.packPreview} {pack} {slots} {allyCount} {debuffers} stress={trialStress}/></section>
          {/if}
        {:else if !shop.evolving&&usesOpponents}
        <section>
          <div class="line"><h3>Opponent teams</h3>{#if field}<small>{sourceName} · {field.snapshot.replace(event+'-','')}</small>{/if}</div>
          {#if field}
            <div class="pool"><strong>{teamCount.toLocaleString()}</strong><span>{teamCount===field.count?'eligible':'of '+field.count.toLocaleString()+' selected'}</span></div>
            {#if field.count<.95*field.sample||Object.entries(field.observed).some(([i,total])=>total>=30&&(field?.styles[+i]??0)<.9*total)}
              <small class="warn">Some opponent teams could not be loaded.</small>
            {/if}
            {#if !field.roles}<small class="warn">Refresh teams to load debuffer roles.</small>{/if}
            <div class="ribbon">{#each roleOrder as id}<i style:background={roleColors[id-1]} style:width={percent(distribution[id],3*teamCount||1)}></i>{/each}</div>
            {#each roleOrder as id}<div class="line style"><span><i style:background={roleColors[id-1]}></i>{styles[id]}</span><small title="Runners">{distribution[id].toLocaleString()}</small><b>{percent(distribution[id],teamCount*3||1)}</b></div>{/each}
            {#if field.rejected.unsupported}
              <details class="omissions">
                <summary>{field.rejected.unsupported.toLocaleString()} {field.rejected.unsupported===1?'team':'teams'} skipped at import</summary>
                {#each skipped as row}
                  <div class="miss">
                    {#if getSkillReference(reference,row.id)}
                      <button class="skill-link" onclick={()=>inspect(row.id)}>
                        <GameIcon name={skillIconKey(reference,row.id)} size={19}/>
                        <span>{skillName(reference,row.id)}</span>
                      </button>
                    {:else}<span>{skillName(reference,row.id)}</span>{/if}
                    <small title="Teams with this skill">{row.count.toLocaleString()}</small>
                    <small class:good={row.status==='supported'}>{availabilityLabel(row.status)}</small>
                  </div>
                {/each}
                {#if skipped.reduce((n,row)=>n+row.count,0)>field.rejected.unsupported}
                  <small>Some teams had several of these skills.</small>
                {/if}
              </details>
              {#if canRecover}
                <div class="recover-teams">
                  <small>The simulator now supports more of these skills.</small>
                  {#if field.local}
                    <button disabled={disabled} onclick={()=>fileInput.click()}>Reimport JSON</button>
                  {:else}
                    <button disabled={disabled} onclick={()=>load(true)} title="Check for updates and download the team data again">Refresh teams</button>
                  {/if}
                </div>
              {/if}
            {/if}
            {#each Object.entries(field.rejected) as [reason,count]}
              {#if reason!=='unsupported'}<small>{count.toLocaleString()} {reason} {count===1?'team':'teams'} skipped</small>{/if}
            {/each}
            {#if field.local||field.sample!==field.available}<small>{field.local?'Imported':'Sample'} · {field.sample.toLocaleString()} of {field.available.toLocaleString()} teams</small>{/if}
          {:else}<p>{opponentProvider} supplies the teams. Your builds stay on this device.</p>{/if}
        </section>
        {/if}
        <section class="notes"><details><summary>Assumptions & sources</summary>
          {#if field}<p title={field.source}>{field.snapshot} · {field.source.slice(0,12)}{field.retrieved?' · Loaded '+when(field.retrieved):''}</p>{/if}
          {#if shop.sandbox}
            <p>Custom runner · SP covers new purchases. Evolutions use the milestones you marked, stats and each build’s skills.</p>
          {:else}<p>{shop.pending?'Live career':'Last career'} · {when(shop.at)}. Hints, awakening and prerequisites are priced together. Evolution counters for edited builds are estimates.</p>{/if}
          {#if timeTrial}<p>Finish times provide a baseline. Rankings also account for passing, positioning and traffic using a local model trained on past races.</p>
          {:else}<p>{#if current&&params?.search?.conditioned}The model suggests builds using your runner, teammates, course and a sample of current rivals. Fresh races decide the ranking.{:else}{trialMode?'Course coverage and activation awards':'Skill use by similar runners in the training sample'} help propose lists. The top builds then race on fresh draws.{/if}</p>
          <p>{#if trialMode}Team Trials weights each layout and season equally, using weather and track conditions from Global data. Career NPCs fill the remaining slots. The ace bonus adds 10% to positive awards.{:else if kind==='loh'}Weather and going vary by season. League uses one rival team and six Career NPCs, without Hero Skills.{:else}Opponents and guest aces retain their original race grades.{/if}</p>{/if}
          <p>{state.compatible.bundled?'Offline':'Installed'} Global ·
            {state.compatible.total-state.compatible.unsupported.length-(state.compatible.eventOnly?.length??0)}/{state.compatible.total-(state.compatible.eventOnly?.length??0)} race skills supported
            {#if state.compatible.eventOnly?.length}
              · <span title="Event bonuses stay inactive. The simulator counts them as learned skills.">{state.compatible.eventOnly.length} event only</span>
            {/if}
            · {state.compatible.new} new, {state.compatible.changed} changed since the offline snapshot.
          </p>
          {#each state.compatible.unsupported as id}
            <div class="miss">
              <button class="skill-link" onclick={()=>inspect(id)}>
                <GameIcon name={skillIconKey(reference,id)} size={19}/><span>{skillName(reference,id)}</span>
              </button>
              <small>{availabilityLabel(state.compatible.status?.[id])}</small>
            </div>
          {/each}
          <p>v77 · {state.engine}{field?' · '+field.digest.slice(0,12):''}</p></details></section>
        {#if sample}
          <section class="rival-report" aria-label="Opponent insights">
            <AdvisorOpponents {reference} {styles} colors={roleColors} {role} {goal} {sample} samples={opponentSamples}
              onSelect={(id)=>reportSource=id}/>
          </section>
        {/if}
        {#if trialMode}
          <section class="math"><h3>Team Trials points</h3>
            <div class="line"><span>Ordinary</span><b>500</b></div>
            <div class="line"><span>Gold or evolved</span><b class="gold">1,200</b></div>
            <div class="line"><span>Unique</span><b>By level</b></div>
            <div class="line"><span>Strong start</span><b>1,000</b></div>
            <div class="line"><span>Mid / late positioning</span><b>1,000 each</b></div>
            <div class="line"><span>Rushed</span><b>−500 · −100/s</b></div>
            <details><summary>How it’s scored</summary>
              <p>Start delay under 0.02 s earns Strong Start. Lead your running style at the start of mid-race and late-race for positioning. Runaway counts as Front.</p>
              <p>Expected skill points = activation chance × award. We count one award per learned skill. An upgrade replaces its lower tier.</p>
              <p>Each of the {raceCount} layouts has equal weight. The simulator rolls max(20%, 1 − 90 / effective Wit) for skills with a Wit check.</p>
              <p>Points per SP deducts replaced skills. Build impact includes effects on other skills. The ace bonus excludes penalties.</p>
            </details>
          </section>
        {/if}
        {/if}
    </aside>
    {#if state&&shop&&uma}
        {#if shop.evolving}
          <section class="evolution-shop"><h3>Evolution selection</h3>
            {#if evolutionFamilies.length}{@render skillRows(evolutionFamilies)}
            {:else}<p>No gold skills to evolve in this build.</p>{/if}
          </section>
        {:else}
        <section class="comparison">
          {#if running&&(!comparing||!rows)}
            {#if early}
              <div class="line provisional"><b>Preliminary lists</b><small>{early.samples} races per build · still testing</small></div>
              <div class="build-tabs" class:four={job.preliminary?.length===3}>{#each job.preliminary??[] as plan,i}
                <button class:chosen={plan===early} aria-pressed={plan===early} onclick={()=>earlyIndex=i}>
                  <small>Build {i+1}</small>{@render buildStats(plan)}
                </button>
              {/each}{@render myBuildTab(true)}</div>
              <div class="purchase">{#each shop.choices.filter(c=>early?.ids.includes(c.id)).sort(orderBy('display',undefined)) as c}
                <span><GameIcon name={skillIconKey(reference,c.id)} size={22}/><span class:gold={c.gold}>{skillName(reference,c.id)}</span><b>{c.price}</b></span>
              {/each}</div>
              {#if early.evolved.length}<small class="good">Evolve · {early.evolved.map(id=>skillName(reference,id)).join(' · ')}</small>{/if}
            {/if}
          {:else if rows&&selectedResult}
            {@const best=selectedResult}
            {@const alternative=best.label==='Recorded'?undefined:cheaperBoost(savingOptions,shop.choices,best.ids,locked,excluded,shop.budget-best.cost)}
            {@const impact=checks[selectedKey]}
            {@const initial=best.advice&&trialEvidence(best)}
            {@const check=activeCheck??(initial?{...initial,full:best.finishTime??0} as Check:undefined)}
            {@const tested=check?listEstimates(check):undefined}
            {@const averages=buildAverages(scores,best,shop.options)}
            {@const estimates=Object.fromEntries(Object.entries(tested??averages??{}).filter(([id,s])=>
              hasImpact(s,timeTrial,tested?.[+id]?.active??averages?.[+id]?.activated)))}
            {@const questions=impactQuestions(best.ids,averages,tested)}
            {@const purchaseRanks=Object.fromEntries(shop.choices.map(c=>[c.id,readings.byTier.get(c.evo&&best.evolved.includes(c.evo)?c.evo:c.id)]))}
            {@const purchases=shop.choices.filter(c=>best.ids.includes(c.id)).sort(orderBy(resultOrder,estimates,purchaseRanks))}
            {@const scale=Math.max(0,...purchases.map(c=>Math.abs(estimates?.[c.id]?.score??0)))}
            {@const objective=timeTrial?((best.medianTime!=null?'Typical finish':'Average finish')+(trialStress?' with HP drain':'')):goal==='loh'?'League points':trialMode?'Runner points':goal==='solo'?'Personal win rate':'Team win rate'}
            <div class="verdict" bind:this={verdict} tabindex="-1" role="group" aria-label={buildName+' results'}>
              <div class="headline">
                <strong>{timeTrial?timeLabel(best.medianTime??-best.value):points?best.value.toFixed(1):percent(best.value,1)}</strong>
                <div><b>{buildName} · {objective}</b>
                  {#if kind==='custom'&&timeTrial}
                    <small title="Rankings combine baseline finish times with estimated skill effects in your field.">{numbered.includes(best)?'Ranked for':'Expected field of'} {params?.expectation?.size??fieldSize} runners{strength!=='typical'?' · '+strength+' field':''} · {best.samples.toLocaleString()} timing runs{trialStress?' per condition':''}</small>
                  {:else}
                    <small>{best.samples.toLocaleString()} races per build{trialStress?' per condition':''}{seats.includes('')?' · Rotating teammates':''}
                      {#if showManual&&best.screenRaces!=null}
                        <span title="Counts whole builds with the same learned skills and evolutions during the original search. The comparison above uses fresh races."> · {numbered.includes(best)?'Original finalist':best.screenRaces?best.screenRaces.toLocaleString()+' races in the original search':'Outside the original search'}</span>
                      {/if}
                    </small>
                  {/if}
                </div>
              </div>
              <div class="right">
                <small title={engineDetail(finished)}>{finished?.done?.toLocaleString()} races · {finished?.seconds?.toFixed(2)} s</small>
                {#if report}<button onclick={()=>{resetFilters();sort=readings.hasRanks?'field':'impact';shopList?.scrollIntoView({block:'start'})}}>View skill impact ↓</button>{/if}
              </div>
            </div>
            {#if !timeTrial&&!points&&ranked.every(r=>r.value===0)}<small>No wins against these teams. Try a weaker rank band.</small>{/if}
            {#if report}
              {#if params?.search}
                {@const info=params.search}
                <details class="search-info">
                  <summary>{params.optimize?'':'Original search · '}{info.exhaustive?'All '+legalCount(info)+' builds raced':info.screened.toLocaleString()+' builds raced'} · {info.skills} of {info.eligible} skills included</summary>
                  <div class="exposure" title="Includes affordable builds that leave SP unused."><span>{legalCount(info)} possible builds</span><span>{report.contexts.toLocaleString()} builds used to estimate skill impact</span></div>
                  {#if info.recombined||info.refined||info.retested}
                    <div class="exposure">
                      {#if info.recombined}
                        <span title="The optimizer used results from complete builds to suggest other ways to spend your SP. Each suggestion raced to qualify.">{info.recombined} {info.recombined===1?'extra build':'extra builds'} from first-round results</span>
                      {/if}
                      {#if info.refined&&info.extraDraws}
                        <span title="After {info.initialDraws} runs each, close contenders and standout alternatives shared extra runs. Finalists use fresh draws.">{info.refined} contenders received {info.extraDraws} extra runs each</span>
                      {/if}
                      {#if info.retested}
                        <span title="Only the purchases carry over. Every result comes from this search.">Retested {info.retested===1?'one previous finalist':'the previous top two'} on fresh draws</span>
                      {/if}
                    </div>
                  {/if}
                  {#if info.training&&info.validation}
                    <div class="exposure"><span>{info.training.toLocaleString()} races exploring builds</span><span>{info.validation.toLocaleString()} races comparing finalists</span>{#if info.explanation}<span>{info.explanation.toLocaleString()} races checking skill effects</span>{/if}</div>
                  {/if}
                  {#if info.feasiblePairs}
                    <div class="exposure" title="Counts two skills when they appeared together in at least one build. This doesn’t tell us how well they work together.">
                      <b>Two-skill combinations tried</b>
                      <span>Skill impact · {info.pilotPairs.toLocaleString()} of {info.feasiblePairs.toLocaleString()}</span>
                      <span>Competing builds · {info.pairs.toLocaleString()} of {info.feasiblePairs.toLocaleString()}</span>
                    </div>
                  {/if}
                  {#if !info.sharedFinalists&&info.personalAnchor&&goal==='team'}
                    {@const personal=numbered.findIndex(row=>sameList(row.ids,info.personalAnchor??[]))}
                    {#if personal>=0}<span title="The strongest personal contender during screening keeps a place in the team finals.">Personal contender · Build {personal+1}</span>{/if}
                  {/if}
                  {#if info.targeted}<div class="exposure">Three-skill combinations tested · {info.triples} of {info.targeted} selected</div>{/if}
                  {#if info.conditioned}
                    <div class="exposure">
                      <b title="Suggestions use this runner, teammates, the course and a sample of rival teams. Only fresh races decide the results.">Adapted to this field</b>
                      {#if info.matchedDraws}<span title="Shared skills get the same random activation checks during the search. The final races use fresh seeds.">Matched skill rolls in screening</span>{/if}
                    </div>
                  {/if}
                  {#if info.model&&info.model!=='custom'}
                    <div class="exposure" title="The model suggests builds. The final ranking uses fresh simulations.">
                      <span title={info.model==='interaction'?'The prediction includes how skills work together.':'The prediction adds up individual skill estimates.'}>{info.predictions?.toLocaleString()} skill swaps considered</span>
                      <span>{info.proposed} {info.proposed===1?'suggested build':'suggested builds'} raced</span>
                      {#if info.exchanges}
                        <span title="We try dropping or downgrading up to three skills to pay for one or two purchases. A competitive My Build can be a starting point.">
                          Includes {info.exchanges} multi-skill {info.exchanges===1?'swap':'swaps'}
                        </span>
                      {/if}
                    </div>
                  {/if}
                  {#if info.agreement}<small>{kind==='custom'?'Average finish time · ':''}{({agree:'The same build led both groups of races.',split:'Different builds led each group of races.',tie:'At least one group of races ended in a tie.'})[info.agreement]}</small>{/if}
                </details>
              {:else}
                <small class="evidence">{report.contexts} builds used to estimate skill impact · {report.builds} competing builds</small>
              {/if}
            {/if}
            {@const showOptions=!!params&&numbered.length>1&&(params.kind==='custom'||params.kind==='cm')}
            {#if showOptions}
              <div class="choice-heading">
                <h3>Build options</h3>
                <small>{timeTrial?'Ranked for your field':'Matched races'}</small>
              </div>
            {/if}
            <div class="build-tabs" class:options={showOptions} class:four={recommendations.length===3} aria-label="Purchase options">
              {#each recommendations as row,i}
                {@const conflict=!respectsRules(row,locked,excluded)}
                {@const number=numbered.indexOf(row)+1}
                {@const card=row===selectedResult?selectedCard:defaultCards[number-1]}
                {@const reason=card?.reason}
                {@const added=card?.added}
                {@const removed=card?.removed}
                <button disabled={disabled} class:chosen={!showManual&&row===best} aria-pressed={!showManual&&row===best} onclick={()=>{
                  if(row!==best||showManual)against='';
                  displayIndex=i;reportSource='main';
                }}>
                  <small>{number?'Build '+number:row.label}
                    {#if number&&row===manual}<span class="mine" title="Identical to My Build"> · Mine</span>{/if}
                    {#if conflict}<span class="conflict-mark" title="Conflicts with locked or excluded skills" aria-label="Rule conflict"> ⚠</span>{/if}
                  </small>
                  {#if reason}
                    <span class="score-cell">
                      {#if timeTrial}
                        <small title={row.medianTime!=null?typicalHelp:'Mean finish across all timing runs'}>{row.medianTime!=null?'Typical':'Average'}</small>
                        <b>{timeLabel(row.medianTime??-row.value)}</b>
                        {#if row.fastDecile!=null}<small class="peak" title={peakHelp}>Peak {timeLabel(row.fastDecile)}</small>{/if}
                      {:else}
                        <small>{goal==='team'?'Team':'Personal'} WR</small>
                        <b>{percent(goal==='team'?row.team:row.solo,row.samples)}</b>
                        <small>{goal==='team'?'Personal':'Team'} WR {percent(goal==='team'?row.solo:row.team,row.samples)}</small>
                      {/if}
                    </span>
                    <span class="swap-cell">
                      {#if added}<span><GameIcon name={skillIconKey(reference,added)} size={20}/><b>{skillName(reference,added)}</b></span>{/if}
                      {#if card.extra}<span><GameIcon name={skillIconKey(reference,card.extra)} size={20}/><b>{skillName(reference,card.extra)}</b></span>{/if}
                      {#if card.lower&&removed&&card.changes<=2}
                        <small>{skillName(reference,removed)} → {skillName(reference,card.lower)}</small>
                      {:else if removed}
                        <small>{card.lower?'Downgrades':added?'Over':'Drops'} {skillName(reference,removed)}</small>
                      {/if}
                      {#if card.changes>2&&!card.extra}<small>{card.changes} changes in all</small>{/if}
                    </span>
                    <span class="option-note" title={reason.source}>
                      <span class="note-title"><strong>{reason.title}</strong><span class="relative">vs {card.reference}</span></span>
                      <span>{reason.note}</span>
                    </span>
                    <span class="amount"><b>{row.cost.toLocaleString()} SP</b><small>{skillCount(row.ids.length)}{row.evolved.length?' · '+evoCount(row):''}</small></span>
                  {:else}
                    {@render buildStats(row)}
                    {@render buildGap(row)}
                    {#if tradeoff||row.evolved.length}
                      <small class="role">{tradeoff?styles[row.lineup[0]]:''}{tradeoff&&row.evolved.length?' · ':''}{row.evolved.length?evoCount(row):''}</small>
                    {/if}
                  {/if}
                </button>
              {/each}
              {@render myBuildTab()}
            </div>
            {#if closeRunner&&fasterIndex>=0&&!showManual&&(best.label===closeRunner.label||best.label===closeRunner.leader)}
              <div class="tradeoff" title="Both builds faced the same fields. The win-rate difference is uncertain. Average time and placing favor this alternative.">
                <button class="link" disabled={disabled} onclick={()=>{displayIndex=fasterIndex;against='';reportSource='main'}}>Build {fasterIndex+1} · Faster finish</button>
                <span>{Math.round(closeRunner.seconds*1000)} ms faster · {closeRunner.places.toFixed(2)} places better · {closeRunner.wins===0?'Same wins':closeRunner.wins+' fewer '+(closeRunner.wins===1?'win':'wins')} vs. Build 1</span>
              </div>
            {/if}
            {#if personalBest>0&&!showManual&&!formsChanged&&numbered.every(row=>respectsRules(row,locked,excluded))}
              {@const alternate=balanced>0?balanced:personalBest}
              {@const runner=numbered[alternate]}
              {@const personalGain=runner.solo-numbered[0].solo}
              {@const teamLoss=numbered[0].team-runner.team}
              <div class="tradeoff" title={balanced>0?'Counts each team win once and each personal win as an extra half. Build 1 still ranks first by team wins.':'A win taken from a teammate leaves team wins unchanged.'}>
                <button class="link" disabled={disabled} onclick={()=>{displayIndex=alternate;against='';reportSource='main'}}>Build {alternate+1} · {balanced>0?'Balanced pick':'Most personal wins'}</button>
                <span>{personalGain} more personal {personalGain===1?'win':'wins'} · {teamLoss===0?'Same team wins':teamLoss+' fewer team '+(teamLoss===1?'win':'wins')} vs. Build 1</span>
              </div>
            {/if}
            {#if hasSearch&&numbered.length}
              {#key finished?.identity}
                <AdvisorChanges against={comparisonLabel} onCompare={label=>against=label} settings={params??{goal}} matchedRolls={params?.matchedComparison===true} {reference} {inspect} {numbered} {manual}
                    selection={best} options={shop.options} owned={shop.owned} {families} {disabled}
                    onRematch={params?.kind==='cm'&&usesOpponents?rematch:undefined} progress={rematchProgress}
                    stop={()=>rematchProgress&&pollRematch(rematchProgress.id,true)}/>
              {/key}
            {/if}
            {#if best.advice&&kind==='custom'}
              {@const rules=numbered.includes(best)?params?.pilotRules??params:params}
              {#key best}
                <AdvisorSoloReview bind:this={soloReview} ratings={readings.byTier} distance={track?.distance} against={comparisonLabel} {reference} row={best} {numbered} {manual} {inspect} {pack} {risk} debuffers={params?.debuffers}
                    expectation={params?.expectation} locked={rules?.locked??[]} evidence={activeCheck??initial}
                    offers={shop.choices} owned={shop.owned} budget={shop.budget} excluded={rules?.excluded??[]}
                    onSwap={swap=>checkSwap(best,swap)}
                    {disabled} onPair={(pair,budget)=>checkPair(best,pair,budget)} checking={busy==='Checking purchases…'} checked={!!activeCheck} onCheck={()=>checkList(best)}/>
              {/key}
            {/if}
            {#if timeTrial&&best.normalTime!=null}
              <div class="stress-results">
                <small>HP drain</small><small>Avg. finish</small><small>Exhausted</small>
                <span>None</span><b>{timeLabel(best.normalTime)}</b><span>{percent(best.normalEmpty??0,best.samples)}</span>
                <span>−{trialStress}% max HP</span><b>{timeLabel(-best.value)}</b><span class:risk={(best.empty??0)>(best.normalEmpty??0)}>{percent(best.empty??0,best.samples)}</span>
              </div>
            {/if}
            {#if tradeoff&&best.fullSpurt!=null&&!points}
              {@const other=best.lineup[0]===tradeoff.lineup[0]?recommendations[0]:tradeoff}
              <div class="tradeoff" title="Compares complete builds on the same draws">
                <b>{styles[best.lineup[0]]} vs. {styles[other.lineup[0]]}</b>
                <span>{signed(100*(best.value-other.value))} pp {goal==='solo'?'runner':'team'} wins</span>
                <span>{signed(100*(best.fullSpurt/best.samples-(other.fullSpurt??0)/other.samples))} pp full spurt</span>
              </div>
            {/if}
            <div class="detail">
              <div class="line result-controls">
                <b>{#if shop.sandbox&&!best.ids.length}{learnedCount}{:else}{best.ids.length} purchases · {shop.budget-best.cost} SP left{/if}</b>
                <div class="controls"><select aria-label="List order" value={!report&&!check&&['impact','value'].includes(resultOrder)?'display':resultOrder} onchange={e=>resultOrder=e.currentTarget.value}>
                  <option value="display">Shop order</option><option value="price">Lowest SP</option>
                  {#if readings.hasRanks}{@render fieldSorts()}{/if}
                  {#if report||check}<option value="impact">{readings.hasRanks?'Baseline time saved':'Skill impact'}</option><option value="value">{timeTrial?'Baseline time':'Impact'} per 100 SP</option>{/if}
                </select>
                {#if best.ids.length}<button class="run use-list" disabled={disabled||!respectsRules(best,locked,excluded)} onclick={()=>pick(best)}
                  title={respectsRules(best,locked,excluded)?undefined:'This list conflicts with locked or excluded skills'}>{!respectsRules(best,locked,excluded)?'Rule conflict':sameList(ids,best.ids)?formMatches(best,progress,keepGold)?'View selection ↓':'Compare edits ↓':'Use list'}</button>{/if}</div>
              </div>
              {#if alternative&&!sameList(best.ids,ids)&&!sameList(alternative.ids,ids)}
                {@render savingsLine(alternative,best)}
              {/if}
              {#if purchases.length}
                {#if isFieldOrder(resultOrder)}
                  <small class="scorehelp" title={fieldHelp}>Impact · 100% is best among tested options</small>
                {:else if best.advice&&check}
                  <small class="scorehelp">{#if readings.hasRanks}<span title={fieldHelp}>Impact · 100% is best</span> · {/if}Baseline time saved · {check.n.toLocaleString()} paired tests · ≈ uncertain</small>
                {:else if timeTrial&&report}
                  <small class="scorehelp" title="Matched runs across different legal builds. ≈ indicates an uncertain estimate.">{#if readings.hasRanks}<span title={fieldHelp}>Impact · 100% is best</span> · {/if}Baseline time saved across builds · ≈ uncertain</small>
                {/if}
                {#if !timeTrial&&best.label!=='Recorded'}
                  <div class="impact-panel">
                    <div class="score-basis" role="status">
                      {#if check}
                        <b>{objective} · This build · {check.full.toFixed(1)}{points?' pts':'%'}</b>
                        <small title={check.teams?check.teams.toLocaleString()+' teams':undefined}>{check.n.toLocaleString()} fresh races per version · ≈ uncertain</small>
                      {:else}
                        <b>{report?objective+' · Average across builds':'Skill impact in this build'}</b>
                        <small>{report?'≈ uncertain · ':''}Each test removes one purchase and replays the race.</small>
                      {/if}
                    </div>
                    <div class="controls">
                      <select aria-label="Races for skill impact" title="Total races for the full build and all versions with one purchase removed."
                        disabled={disabled} bind:value={impactBudget} onchange={()=>{openCheck='';reportSource='main'}}>
                        {#each [4096,20000,40000] as budget}
                          {@const size=Math.floor(budget/(1+best.ids.length))}
                          <option value={budget}>{((1+best.ids.length)*(budget===4096?Math.min(128,size):size)).toLocaleString()} races</option>
                        {/each}
                      </select>
                      {#if impact&&report}
                        <div class="score-switch" role="group" aria-label="Skill impact estimates">
                          <button disabled={disabled} aria-pressed={!check} class:chosen={!check} onclick={()=>{if(check)void checkList(best)}}>Across builds</button>
                          <button disabled={disabled} aria-pressed={!!check} class:chosen={!!check} onclick={()=>{if(!check)void checkList(best)}}>This build only</button>
                        </div>
                      {:else}
                        <button class="test-list" disabled={disabled}
                          title={check?'Return to the original results':impact?'View the skill tests already run for this build':'Freed SP stays unspent. Other purchases can lose their evolution or stop activating.'} onclick={()=>checkList(best)}>
                          {busy==='Checking purchases…'?'Testing skills…':check?'Back to build':impact?'Impact in this build':'Test skills in this build'}
                        </button>
                      {/if}
                    </div>
                  </div>
                {/if}
                {#key best}
                  {#if !best.advice}<AdvisorImpact rows={questions} {reference} {goal} checked={!!check} {unit}/>{/if}
                {/key}
                <ol class="buy-list" aria-label="Build purchases">
                  {#each purchases as c (c.id)}
                    {@const evo=shop.options.find(e=>e.gold===c.id&&best.evolved.includes(e.id))}
                    {@const form=evo?.id??c.id}
                    {@const item=tested?.[c.id]}
                    {@const score=estimates?.[c.id]}
                    {@const rate=item&&!best.advice?item.active/item.pairs:best.rates?.[form]??((best.activations?.[form]??0)/best.samples)}
                    {@const reason=best.advice?.skills?.[form]}
                    {@const estimated=pack!=='alone'?reason?.opportunity:undefined}
                    <li title={skillSummary(reference,form)}>
                      <button type="button" class="purchase-info" aria-haspopup="dialog" aria-label={'Details for '+skillName(reference,form)} onclick={()=>inspect(form)}>
                      <span class="icon"><GameIcon name={skillIconKey(reference,form)} size={30}/></span>
                      <span class="purchase-name">
                        <b class:gold={c.gold}>{skillName(reference,c.id)}</b>
                        {#if evo}<small class="good">→ {skillName(reference,form)}</small>{:else if c.evo}<small>Gold</small>{/if}
                        <small>{c.price} SP{#if !check&&!report&&(item||best.activations||best.rates)} · {estimated!=null?'~'+frequency(estimated):percent(rate,1)} active{/if}</small>
                        {#if estimated==null&&timeTrial&&best.triggerTime?.[form]!=null}<small title="Mean time of first activation in runs where it fired">First activation · {best.triggerTime[form].toFixed(1)} s</small>{/if}
                        {#if item?.changed.length}<small>Also loses {item.changed.map(i=>skillName(reference,i)).join(', ')}</small>{/if}
                      </span>
                      </button>
                      {#if reason}
                        <button type="button" class="explain" aria-label={'Why '+skillName(reference,form)+'?'} onclick={()=>soloReview?.why(form)}>Why?</button>
                      {/if}
                      {#if check||report}
                        {@const searchScore=averages?.[c.id]}
                        {@const reading=readings.byForm.get(form)}
                        {@const active=estimated??(item||best.activations||best.rates?rate:reading?.rate)}
                        {@const omission=item?.recovery??best.advice?.checks?.[c.id]?.recovery}
                        {@const heal=recoveryValue(omission,searchScore?.earlyHeal??omission?.amounts[0]?.hp,active)}
                        {@const verdict=item?.field}
                        {@const rank=purchaseRanks[c.id]}
                        {@const showField=!!rank&&(!score&&!heal||preferField(resultOrder,estimated!=null,!!heal))}
                        <span class="effect">
                          <AdvisorSkillMeters estimate={score} {unit} {scale} price={c.price} rate={active}
                            estimated={estimated!=null} recovery={heal} spurtScale={readings.spurtScale}
                            rating={rank} {showField} usage={reading?.usage} bySP={resultOrder==='fieldValue'}
                            missing={verdict&&verdict.edge!=='missing'?(verdict.edge==='close'?'Too close':verdict.edge==='here'?'Keep':'Skip'):!item&&!searchScore?'No estimate':'No trigger'}
                            hint={(item?(timeTrial&&!item.active&&!score?reading?.hint??fieldHelp:omissionHint(item,unit)):reading?.hint??'No matched estimate')+
                              (heal?' '+recoveryNote(heal,buildName+' without this purchase',active!):'')}/>
                          {#if showField&&verdict&&verdict.edge!=='missing'}
                            {@const result=fieldVerdict(verdict,'keeping','skipping')}
                            <small class="verdict-note" title={buildName+' · '+result.title+'. '+result.note}>{fieldContribution(verdict)}</small>
                          {:else if item&&!showField&&(!timeTrial||score)}<small>Without it · {timeTrial?timeLabel(item.without):item.without.toFixed(1)+(points?' pts':'%')}</small>{/if}
                        </span>
                      {/if}
                    </li>
                  {/each}
                </ol>
              {/if}
              {#each best.evolved.filter(id=>!purchases.some(c=>c.evo===id)) as id}
                <small class="good">Evolve · {skillName(reference,id)}</small>
              {/each}
              {#if check}<small>Purchase checks leave the SP unspent and recheck evolutions. Effects can overlap.</small>{/if}
              {#if timeTrial}
                {#if unique&&best.activations}
                  {@const chance=best.advice?.skills[unique]?.opportunity}
                  <small class="scorehelp">{skillName(reference,unique)} · {chance!=null?'~'+frequency(chance):percent(best.activations[unique]??0,best.samples)} active</small>
                {/if}
              {:else if best.breakdown}
                <div class="expectations">
                  {#each [['skills','Skills'],['start','Strong start'],['middle','Mid-race'],['late','Late-race'],['rushed','Rushed']] as part}
                    <div><small>{part[1]}</small><b>{best.breakdown[part[0]].toFixed(0)}</b></div>
                  {/each}
                </div>
                <small>{best.expectedActivations?.toFixed(2)} activations · {(best.value+.1*(best.value-best.breakdown.rushed)).toFixed(0)} pts as ace · Excludes placement, time and team bonuses</small>
              {:else}
                <div class="expectations">
                  <div><small>Team wins</small><b>{percent(best.team,best.samples)}</b></div>
                  <div><small>Runner wins</small><b>{percent(best.solo,best.samples)}</b></div>
                  {#if unique&&best.activations}
                    <div title={skillName(reference,unique)+' · races with at least one activation'}>
                      <small>Unique active</small><b>{percent(best.activations[unique]??0,best.samples)}</b>
                    </div>
                  {/if}
                  <div><small>Avg. place</small><b>{best.mean.toFixed(2)}</b></div>
                  {#if best.finishTime!=null}<div><small>{best.medianTime!=null?'Typical':'Average'}</small><b>{timeLabel(best.medianTime??best.finishTime)}</b></div>{/if}
                  {#if best.fastDecile!=null}<div title="Average finish time in the fastest tenth of races, including losses."><small>Peak</small><b>{timeLabel(best.fastDecile)}</b></div>{/if}
                  {#if best.fullSpurt!=null}
                    <div title="Enough stamina for maximum speed at the first spurt decision"><small>Full spurt</small><b>{percent(best.fullSpurt,best.samples)}</b></div>
                  {/if}
                  {#if best.empty!=null}<div title="HP reached zero during the race"><small>Exhausted</small><b>{percent(best.empty,best.samples)}</b></div>{/if}
                </div>
              {/if}
            </div>
            {#if ranked.every(r=>r.solo===0)&&ranked.some(r=>r.team>0)&&goal==='team'}<small>All team wins came from teammates.</small>{/if}
            {#if space&&!report&&!asBuilt}<small>{legalCount(space)} possible builds</small>{/if}
          {:else if job.phase==='cancelled'}<p>Search stopped.</p>
          {:else if !asBuilt}<div class="scope">
            <span><b>{toScore}</b> eligible {toScore===1?'skill':'skills'}</span>
            {#if kind==='custom'&&space?.blocked?.length}
              <span title={space.blocked.map(id=>skillName(reference,id)).join(', ')}><b>{space.blocked.length}</b> blocked by field</span>
            {/if}
            {#if space}<span><b>{legalCount(space)}</b> possible builds</span>{/if}
            {#if locked.length}<span><b>{locked.length}</b> locked</span>{/if}
            {#if excluded.length}<span><b>{excluded.length}</b> excluded</span>{/if}
          </div>
          {/if}
          {#if running&&(!comparing||!rows)?!early:!rows||!selectedResult}
            <div class="build-tabs empty-build">{@render myBuildTab(true)}</div>
          {/if}
        </section>
        <div class="shop-workspace" bind:this={shopList}>
          <aside class="shop-tools" aria-label="My Build controls" bind:clientHeight={toolHeight} style:--tool-height={toolHeight+'px'}>
            {#if !asBuilt||shop.choices.length}
              <div class="basket" class:comparing>
                <div class="sp-meter">
                  <div class="sp-summary">
                    <h3>My Build <span>{picked.length}</span></h3>
                    <strong>{remaining.toLocaleString()} SP left</strong>
                  </div>
                  <div class="bar"><i style:width={shop.budget?percent(shop.budget-remaining,shop.budget):'0%'}></i></div>
                  <div class="sp-foot">
                    <small>{(shop.budget-remaining).toLocaleString()} / {shop.budget.toLocaleString()} SP<span class="used">{' used'}</span></small>
                    <span aria-live="polite" aria-atomic="true">
                      {#if buyCount||showingAffordable}
                        <button class="affordable" type="button" aria-pressed={showingAffordable}
                          title={buyHint} onclick={toggleAffordable}>
                          {#if showingAffordable}
                            <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 4 8 8m0-8-8 8"/></svg>
                          {:else}
                            <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M1.5 3h13l-5 5.5v4L6.5 14V8.5Z"/></svg>
                          {/if}
                          {#if buyCount}
                            <span>{buyCount} affordable{#if sp.fitsRace!==buyCount}{' · '}{sp.fitsRace} {sp.fitsRace===1?'fits':'fit'}<span class="race-scope">{' this race'}</span>{/if}</span>
                          {:else}None affordable{/if}
                        </button>
                      {:else}
                        <small>None affordable</small>
                      {/if}
                    </span>
                  </div>
                </div>
                {#if !asBuilt&&comparing}
                  <div class="comparison-live" role="status">
                    <div><b>{busy==='Stopping…'?'Stopping…':preparingComparison?'Preparing comparison…':job.recovered?'Retrying on CPU':'Comparing My Build'}</b>
                      {#if !preparingComparison&&job.total}<small>{(job.done??0).toLocaleString()} / {job.total.toLocaleString()} races</small>{/if}
                    </div>
                    <progress aria-label="My Build comparison progress" value={preparingComparison?undefined:job.done} max={job.total||1}></progress>
                  </div>
                  <button class="stop" disabled={!!busy} onclick={()=>action('cancel')}>Stop</button>
                {:else if !asBuilt}
                  <div class="compare-actions">
                    <div class="comparison-count">
                      <select class="compare-size" aria-label="Comparison size" aria-describedby="comparison-hint" disabled={disabled} bind:value={n}>
                        {#each comparisonSizes as count}<option value={count}>{count.toLocaleString()} / {trialStress?'condition':'build'}</option>{/each}
                        {#if canSweep}<option value={0}>All · {sweepSize.toLocaleString()} / build</option>{/if}
                      </select>
                      <span class="hp-info" aria-hidden="true">?</span>
                      <span role="tooltip" id="comparison-hint">{comparisonHint}</span>
                    </div>
                    <button class="run compare" title={comparisonBlocked||undefined} disabled={disabled||!!comparisonBlocked} onclick={()=>action('run')}>
                      <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 20h18M6 16V9m6 7V4m6 12v-5"/></svg>
                      Compare My Build
                    </button>
                  </div>
                {/if}
                {#if !asBuilt&&!comparing&&(comparisonBlocked&&ids.length||comparisonError)}
                  <small class="unavailable" role="status">{comparisonError||comparisonBlocked}</small>
                {/if}
              </div>
            {/if}
            <div class="shop-filters" oninput={showFirstSkill}>
              <div class="shop-search">
                <input type="search" aria-label="Search skills" placeholder="Search skills" bind:value={query}/>
                <div class="shop-scope" role="group" aria-label="Skill list">
                  {#each scopes as option}
                    {#if !('hidden' in option&&option.hidden)}
                      <label title={option.title}>
                        <input type="radio" name="shop-scope" bind:group={scope} value={option.key}/>
                        <span>{option.label}</span>
                      </label>
                    {/if}
                  {/each}
                </div>
                <select aria-label="Sort skills" value={!report&&['impact','value'].includes(sort)?'display':sort} onchange={e=>sort=e.currentTarget.value}><option value="display">Shop order</option>
                {#if readings.hasRanks}{@render fieldSorts()}{/if}
                {#if Object.keys(scores??{}).length}<option value="impact">{readings.hasRanks?'Baseline time saved':'Skill impact'}</option>{#if !trialMode}<option value="value">{timeTrial?'Baseline time':'Impact'} per 100 SP</option>{/if}{#if trialMode}<option value="expected">Expected points</option><option value="efficient">Points per SP</option>{/if}{/if}
                <option value="price">Lowest SP</option><option value="hint">Highest hint</option></select>
              </div>
              {#if shop.choices.length}
                <div class="shop-status" role="group" aria-label="Skill status">
                  {#each statuses as [key,label]}
                    <label title={key==='affordable'&&scope==='fits'&&!query&&evolutionNote?evolutionNote:undefined}>
                      <input type="radio" name="shop-status" bind:group={filter} value={key}
                        disabled={key!=='any'&&key!==filter&&!view.counts[key]}/>
                      <span>{label}<b>{view.counts[key]}</b></span>
                    </label>
                  {/each}
                </div>
              {/if}
            </div>
          </aside>
          <section class="shoplist">
            {#if manualSaving}
              {@render savingsLine(manualSaving)}
            {:else if idea&&scores}
              {@const swap=idea}
              <div class="boost-saving">
                <div class="boost-info">
                  <b title="Similar average time gains across builds. Compare My Build to test the combination, since effects can overlap.">Swap to fit {skillName(reference,swap.extra.id)} · {swap.extra.price} SP</b>
                  <div>
                    {#each [swap.from,swap.to] as choice,index}
                      {#if index}<span aria-hidden="true">→</span>{/if}
                      <button type="button" class="boost-name" onclick={()=>inspect(choice.id)}>
                        <GameIcon name={skillIconKey(reference,choice.id)} size={18}/>
                        <span>{skillName(reference,choice.id)}</span><span class="boost-price">{choice.price} SP · {impactLabel(scores[choice.id],unit)}</span>
                      </button>
                    {/each}
                  </div>
                </div>
                <button class="swap-boost" type="button" {disabled} onclick={()=>applySelection(swap.ids,keepGold)}
                  title="Swap the first two skills, add the extra skill and review My Build before comparing.">Try both in My Build</button>
              </div>
            {/if}
            <div class="line shop-head">
              <h3>{asBuilt?'Skills':'Skill shop'}</h3>
              {#if shop.sandbox}<button disabled={disabled} onclick={editCustom}>{shop.choices.length?'Edit offers':'Add skill offers'}</button>{/if}
              {#if shop.choices.length}
                <div class="controls shop-actions">
                  <button disabled={disabled||!locked.length&&!excluded.length}
                    title="Remove locks and exclusions without changing My Build"
                    onclick={()=>{locked=[];excluded=[];if(filter==='locked'||filter==='excluded')filter='any'}}>Reset all skills to optional</button>
                  <button disabled={disabled||ids.length===locked.length} title="Keep locked purchases and learned skills"
                    onclick={()=>{ids=[...locked];if(filter==='selected'&&!ids.length)filter='any'}}>Clear optional skills</button>
                </div>
              {/if}
            </div>
            {#if timeTrial&&report&&view.visible.length}
              <div class="shop-key">
                {#if !isFieldOrder(sort)}<span title="Time saved is the average baseline improvement. Impact also accounts for positioning and traffic. ≈ marks uncertain differences. Per 100 SP uses the full purchase price.">+ faster · − slower · ≈ uncertain</span>{/if}
                {#if readings.hasRanks}<strong title={fieldHelp}>Impact · 100% is best</strong>{/if}
                {#if !isFieldOrder(sort)&&(readings.spurtScale||selectedResult?.advice?.recovery)}
                  <b title="Estimated gain in full-spurt chance, in percentage points. Teal bars compare recovery options separately from finish times. Open Details for the HP gaps and activation assumptions.">Full spurt vs {buildName}</b>
                {/if}
              </div>
            {/if}
            {#if view.visible.length}
              {@render skillRows(view.visible)}
            {:else if query||filter!=='any'||scope!=='all'}
              <div class="empty-shop" role="status">No matching skills. <button onclick={()=>{scope='all';filter='any';query=''}}>Show all skills</button></div>
            {:else}<small>No skills available.</small>{/if}
          </section>
        </div>
        {/if}
    {/if}
  </div>
  {/if}
  {#if definition!==null}
    <SkillDefinitionPopover skillId={definition} {reference} purchase={detailCost}
      distance={trialMode||customDraft?0:track?.distance??0} fieldSize={customDraft?undefined:timeTrial?kind==='custom'?fieldSize:1:points?12:9}
      onClose={()=>definition=null}>
      {#snippet analysis()}
        {#if detailReading&&detailOffer}
          {@const d=detailReading}
          {@const rank=d.rank}
          {@const showTime=d.measured&&(!d.estimated||!rank||sort==='impact'||sort==='value'||resultOrder==='impact'||resultOrder==='value')}
          <div class="skill-evidence">
            {#if rank}
              {@const local=activeCheck?.items.find(i=>i.id===detailOffer?.id)??selectedResult?.advice?.checks?.[detailOffer.id]}
              <b class="field-value" title={fieldHelp}>{impactText(rank)}{rank.perSP!=null?' · '+impactText(rank,true):''}</b>
              <span>{fieldSummary(rank)}</span>
              {#if local?.form===definition&&local?.field&&local.field.edge!=='missing'}
                {@const decision=fieldVerdict(local.field,'keeping this skill','skipping this skill')}
                <span title={decision.note}><b>{buildName}</b> · {decision.title}.</span>
              {/if}
            {/if}
            {#if d.rate!=null}
              <b>{d.estimated?'Estimated activation':'Activation'} · {frequency(d.rate)}{showTime?(d.estimated?' · Baseline ':' · ')+impactLabel(d.score,unit):''}</b>
            {/if}
            {#if d.usage}<span>In <b>{d.usage.hits} of {d.usage.total}</b> recommended builds.</span>{/if}
            {#if d.mix&&d.estimated}
              <span class="field-mix" title="Only the mix of strategies in unassigned slots changes.">
                <span>Front-heavy <b>{frequency(d.mix[0])}</b></span>
                <span>Closer-heavy <b>{frequency(d.mix[1])}</b></span>
              </span>
            {/if}
            {#if d.timing&&(showTime||!d.measured)}<span>{d.timing}</span>{/if}
            {#if d.score.expected!=null}<span>{d.score.expected.toFixed(1)} expected skill points. Net efficiency accounts for the tier it replaces.</span>{/if}
            {#if d.note}<span>{d.note}</span>{/if}
            {#if upgradeNote}<b>{upgradeNote}</b>{/if}
            {#if showTime||d.recovery}<span>Per 100 SP uses the full {detailOffer.price} SP price, including prerequisites. Missed activations already count.</span>{/if}
          </div>
        {:else if !customDraft&&definition!=null&&readings.byTier.has(definition)}
          {@const rank=readings.byTier.get(definition)!}
          <div class="skill-evidence">
            <b class="field-value" title={fieldHelp}>{impactText(rank)}{rank.perSP!=null?' · '+impactText(rank,true):''}</b>
            <span>{fieldSummary(rank)}</span>
          </div>
        {:else if !customDraft&&definition!=null&&fieldModeActive&&selectedResult?.advice?.skills[definition]?.opportunity!=null}
          <div class="skill-evidence"><b>{buildName} · Estimated activation {frequency(selectedResult.advice.skills[definition].opportunity!)}</b></div>
        {/if}
      {/snippet}
    </SkillDefinitionPopover>
  {/if}
  <UmaScreenshotImport advisor runner={customDraft??customRunnerData} onShop={reviewCustom} bind:this={importDialog} {reference} visible={scanOpen} onClose={()=>scanOpen=false} onImport={importCustom}/>
</div>
<style>
  .advisor.editing-custom{max-width:1870px}
  .source-bar,.sources,.sources button{display:flex;align-items:center;gap:8px}
  .source-bar{margin-bottom:16px;flex-wrap:wrap;scroll-margin:12px}
  .sources{background:var(--panel);border:1px solid var(--border);padding:4px;border-radius:11px;gap:3px;margin-right:6px}
  .sources button{min-width:112px;justify-content:center;font-weight:650;padding:9px 16px;border-radius:8px}
  .sources button:not(.chosen){background:transparent;border-color:transparent;color:var(--subtle)}
  .sources svg{fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
  .source-bar span,.settings-link{font-size:var(--font-12);color:var(--subtle)}
  .settings-link{margin-left:auto}
  .waiting{padding:30px}.waiting .controls{margin-top:18px}

  .advisor{
    --subtle:color-mix(in srgb,var(--muted) 76%,var(--text));
    font-family:"Segoe UI Variable Text",Inter,"Segoe UI",system-ui,sans-serif;
    font-size:var(--font-13);font-variant-numeric:tabular-nums;line-height:1.48;
  }
  .advisor :global(:is(h2,h3,h4)){letter-spacing:-.018em;line-height:1.3}
  .advisor :global(:is(button,input,select)){line-height:1.35}
  .advisor :global(:is(button,select,input,summary):focus-visible){outline:2px solid var(--accent);outline-offset:2px}
  .advisor :global(:is(b,strong)){font-weight:650}
  .advisor :global(dialog){font-family:inherit}
  .advisor :global(:is(dialog,button,input,select)){font-variant-numeric:tabular-nums}
  .advisor :global(p){text-wrap:pretty}
  .advisor .headline{display:flex;align-items:center;gap:14px}
  .headline b,.search-plan b,.score-basis b,.result-controls>b{color:var(--text);font-size:var(--font-13)}
  .search-plan{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:12px 18px;align-items:center;
    margin-top:18px;padding-top:16px;border-top:1px solid var(--border)}
  .search-plan .run,.search-plan .stop{min-width:10em;min-height:48px;font-size:var(--font-15);font-weight:700;justify-content:center;border-radius:10px}
  .search-plan .run:enabled:hover{filter:brightness(1.09)}
  .search-plan .execute{display:grid;gap:8px;max-width:14em}
  .race-budget{display:grid;gap:2px;justify-items:center;max-width:14em;text-align:center}
  .race-budget small:empty{display:none}
  .search-plan .race-budget b{font-size:var(--font-14)}
  .search-modes{display:grid;grid-template-columns:repeat(3,1fr);gap:4px;background:var(--bg);border:1px solid var(--border);padding:4px;border-radius:12px}
  .search-modes button{background:transparent;border-color:transparent;color:var(--subtle);padding:8px 6px;min-height:40px;justify-content:center;font-size:var(--font-14);font-weight:600}
  @container race-setup (max-width:680px){
    .search-plan{grid-template-columns:minmax(0,1fr) auto;gap:12px 8px}
    .search-modes,.search-plan>label{grid-column:1/-1}
    .race-budget{justify-items:start;text-align:left}
    .search-plan .run,.search-plan .stop{min-width:9em}
  }
  @container race-setup (max-width:370px){
    .search-plan{grid-template-columns:minmax(0,1fr)}
    .race-budget{justify-self:center;justify-items:center;text-align:center}
    .search-plan .execute{max-width:none}
    .search-modes button{font-size:var(--font-13);padding-inline:3px}
  }
  .search-modes button.chosen{background:var(--accent-soft);color:var(--accent-text);border-color:color-mix(in srgb,var(--accent) 55%,transparent)}
  .custom-count{display:flex;align-items:center;gap:8px;font-size:var(--font-13)}
  .advisor .custom-count input{width:14ch;font-weight:600;font-size:var(--font-13);text-align:right}
  .advisor .custom-count input[aria-invalid=true]{border-color:#e79573}
  .search-plan .invalid{color:color-mix(in srgb,#e79573 78%,var(--text))}
  .impact-panel{display:flex;align-items:center;justify-content:space-between;gap:10px 18px;flex-wrap:wrap;border-top:1px solid var(--border);padding-top:10px}
  .impact-panel .controls{gap:6px}
  .impact-panel .controls :is(button,select){font-size:var(--font-11);padding-block:6px}
  .impact-panel select{min-width:10.5em}
  .impact-panel .test-list{min-width:10em}
  .score-basis{flex:1 1 17em}
  .score-switch{display:flex;gap:3px;padding:3px;background:var(--bg);border-radius:9px}
  .score-switch button{background:transparent;color:var(--subtle);border-color:transparent;font-weight:600}
  .score-switch button.chosen{background:var(--accent-soft);color:var(--accent-text);border-color:var(--accent)}
  .impact-panel .controls .score-switch button{flex:auto;white-space:nowrap;padding:6px 9px}
  .score-basis small{margin-top:2px}
  @container optimizer (max-width:36em){
    .impact-panel .controls{width:100%}
    .impact-panel .controls :is(button,select){flex:1;min-width:0}
  }
  .advisor{width:100%;max-width:2048px;margin:0 auto;padding:20px clamp(12px,1.25vw,26px);container:advisor-layout / inline-size}
  .line,.controls,.profile,.hero,.progress,.pool{display:flex;align-items:center;gap:10px}
  .line,.hero{justify-content:space-between}
  .line,.controls,.hero{flex-wrap:wrap}
  small{display:block;color:var(--subtle);font-size:var(--font-11);font-weight:400}
  button.chosen{border-color:var(--accent);background:var(--accent-soft)}
  button:hover:enabled{border-color:var(--accent)}
  h2,h3,p{margin:0}

  h2{font-size:var(--font-20)}h3{font-size:var(--font-15);font-weight:650}
  p,.detail,.notes,.style{color:var(--subtle);font-size:var(--font-12)}
  p{margin:10px 0}

  section{padding:16px;background:var(--panel);border:1px solid var(--border);border-radius:10px;min-width:0}
  .hero{padding:16px 20px;margin:0;background:linear-gradient(115deg,var(--panel) 52%,var(--accent-soft))}
  .stats{display:grid;grid-template-columns:1fr 1.18fr 1fr 1fr .82fr;gap:6px;margin-top:14px;text-align:center;flex:1;max-width:470px}
  .stats strong{display:block;font-size:var(--font-16)}
  .stats small{text-transform:capitalize}
  .budget strong,.pool strong{font-size:var(--font-26);color:var(--accent-text)}
  .exposure{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 12px;color:var(--subtle);font-size:var(--font-12);font-variant-numeric:tabular-nums}
  .exposure b{color:var(--text)}
  .budget{display:grid;grid-template-columns:1fr auto;align-items:baseline;margin-top:15px;padding-top:10px;border-top:1px solid var(--border);font-weight:600}
  .budget small:last-child{grid-column:1/-1}
  .budget small:first-child{font-size:var(--font-12);color:var(--text)}
  .sheet{background:linear-gradient(150deg,var(--panel),var(--accent-soft))}
  .hero>.controls{gap:6px}
  .hero>.controls button{font-size:var(--font-12)}
  .profile{gap:14px}.profile small{font-size:var(--font-12);margin:2px 0 5px}
  .profile-grades,.profile-grades span,.scope{display:flex;align-items:center;gap:5px 14px;flex-wrap:wrap}
  .profile-grades span{gap:4px;font-size:var(--font-12);color:var(--subtle)}
  .scope{font-size:var(--font-12);color:var(--subtle);gap:4px 20px;margin:5px 0 14px}
  .scope b{color:var(--text)}
  .context,.course-facts,.parameter{display:flex;align-items:center}
  .context,.course-facts{flex-wrap:wrap;gap:6px 14px}
  .setup .context{font-size:var(--font-12);color:var(--subtle);margin-top:14px;gap:8px 20px}
  .parameter{gap:5px;min-height:20px;white-space:nowrap}
  .venue{font-weight:650;color:var(--text)}
  .venue :global(svg){color:var(--accent-text)}
  .surface :global(svg){color:#75bd74}
  .surface.dirt :global(svg){color:#cb9658}
  .time-icon{display:block}
  .projected{font-size:var(--font-11)}
  .profile h2{letter-spacing:-.03em}
  .line.style{display:grid;gap:10px;grid-template-columns:minmax(0,1fr) auto 6ch;padding:3px 0}
  .style small{font-variant-numeric:tabular-nums;font-size:var(--font-12)}
  .style span{display:flex;align-items:center}
  .evo-choice{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:7px 12px;border-top:1px solid var(--border);background:var(--panel);border-radius:0 0 10px 10px}
  .grid,.shop-workspace{display:grid;grid-template-columns:minmax(0,1fr) clamp(300px,27%,380px);align-items:start;gap:18px}
  .compact-field{display:none}
  .grid>.comparison,.grid>.evolution-shop{grid-column:1/-1}
  .shop-workspace{grid-column:1/-1;scroll-margin-top:12px}
  /* Keep the controls stationary even if a filter leaves just one row. */
  @container advisor-layout (min-width:841px){
    .shop-workspace{min-height:calc(100dvh - 24px)}
  }
  .shoplist{grid-area:1/1;min-width:0}
  .shop-tools{grid-area:1/2;position:sticky;top:max(12px,calc((100dvh - var(--tool-height)) / 2));min-width:0;
    max-height:calc(100dvh - 24px);overflow:auto;z-index:5;padding:15px;
    background:var(--panel);border:1px solid var(--border);border-radius:12px;box-shadow:0 5px 18px #0002}
  .shop-filters{display:grid;gap:12px}
  .basket+.shop-filters{border-top:1px solid var(--border);margin-top:16px;padding-top:16px}
  @container advisor-layout (max-width:840px){
    .side-field{display:none}
    .compact-field{display:block;margin-top:13px;border-top:1px solid var(--border);padding-top:13px}
  }
  .stack{display:grid;gap:14px;min-width:0;grid-template-columns:minmax(0,1fr)}
  .advisor input:not([type=checkbox]),.advisor select{color:var(--text);background:var(--bg);max-width:100%;min-width:0;border:1px solid var(--border);border-radius:6px;padding:7px;font-size:var(--font-12)}
  .advisor select,.advisor :global(.tools select){
    appearance:none;
    padding-right:32px;
    background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='m3 6 5 5 5-5' fill='none' stroke='%23959fae' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
    background-size:14px;background-repeat:no-repeat;background-position:right 10px center;
  }
  .advisor input[type=checkbox]{accent-color:var(--accent)}
  .run{background:var(--accent);color:#142009;border:0;padding:9px 16px}

  .basket{display:grid;gap:12px}
  .sp-meter{min-width:0;container:meter / inline-size}
  @container meter (max-width:23em){.sp-foot .used{display:none}}
  @container meter (max-width:21em){.sp-foot .race-scope{display:none}}
  .sp-foot{display:flex;align-items:center;justify-content:space-between;gap:4px 10px;flex-wrap:wrap;min-height:1.45em}
  .sp-foot>span{display:flex;align-items:center;margin-left:auto}
  .sp-foot small{white-space:nowrap}
  .sp-foot .affordable{border:0;padding:2px 0 2px 4px;background:transparent;gap:5px;font-size:var(--font-11);
    font-weight:600;color:var(--text);border-radius:4px}
  .affordable svg{fill:none;stroke:currentColor;stroke-width:1.65;stroke-linecap:round;stroke-linejoin:round}
  .sp-foot .affordable:is(:hover,[aria-pressed=true]){color:var(--accent-text);text-decoration:underline;text-underline-offset:3px}
  .sp-summary,.compare-actions,.comparison-live>div{display:flex;align-items:center;justify-content:space-between;gap:8px}
  .sp-summary{flex-wrap:wrap;gap:3px 8px}
  .sp-summary strong{color:var(--accent-text);white-space:nowrap}
  .sp-summary h3 span{padding:1px 6px;border-radius:5px;color:var(--subtle);font-size:var(--font-11);background:var(--bg)}
  .basket .bar{height:6px;margin:6px 0;background:color-mix(in srgb,var(--subtle) 24%,transparent)}
  .basket .bar i{border-radius:4px;transition:width .15s}
  .basket .compare{padding:12px 16px;border-radius:8px;font-weight:700;justify-content:center;gap:8px;white-space:nowrap}
  .basket .compare:enabled:hover{filter:brightness(1.09)}
  .basket .compare:disabled{opacity:.62}
  .compare-actions{display:grid;grid-template-columns:minmax(0,1fr);gap:8px}
  .comparison-live{flex:1 1 310px;min-width:0}
  .comparison-live>div{flex-wrap:wrap;gap:0 8px}
  .comparison-live progress{display:block;width:100%;margin-top:7px;height:9px;accent-color:var(--accent)}
  .comparison-live progress::-webkit-progress-bar{background:var(--border);border-radius:5px;overflow:hidden}
  .comparison-live progress::-webkit-progress-value{background:var(--accent);border-radius:5px}
  .basket.comparing .sp-summary h3{color:var(--accent-text)}
  .unavailable{flex:1 0 100%;text-align:right;margin-top:-6px}
  .shop-head{margin-bottom:12px}
  .shop-key strong,.skill-evidence .field-value{color:color-mix(in srgb,#a38bff 78%,var(--text))}
  .shop-key{display:flex;gap:4px 16px;flex-wrap:wrap;font-size:var(--font-11);font-weight:500;color:var(--muted);margin-bottom:6px;line-height:1.45}
  .shop-key b{color:color-mix(in srgb,#18b9bc 75%,var(--text))}
  .shop-actions{justify-content:flex-end;gap:8px}
  .shop-actions button,.shop-head button{font-size:var(--font-12);padding:6px 10px}
  .comparison-count{display:inline-flex;align-items:center;gap:7px;position:relative;max-width:100%}
  .basket .compare-size{flex:1;min-width:0;font-size:var(--font-12);min-height:34px}
  .comparison-count .hp-info{color:var(--subtle);flex:none}
  #comparison-hint{display:none;position:absolute;top:calc(100% + 7px);left:0;z-index:5;
    width:min(260px,65vw);background:var(--panel);border:1px solid var(--border);border-radius:9px;
    padding:10px 12px;box-shadow:0 5px 16px #0003;color:var(--text);font-size:var(--font-12);line-height:1.45;pointer-events:none}
  .comparison-count:hover #comparison-hint,.comparison-count:focus-within #comparison-hint{display:block}
  .opponents{margin-top:14px;padding-top:13px;border-top:1px solid var(--border);font-size:var(--font-12);gap:8px 14px}
  .opponent-info{min-width:0}
  .opponents .dataset-name{background:var(--accent-soft);padding:3px 7px;border-radius:6px}
  .opponents strong{font-size:var(--font-13)}
  .opponents .controls{gap:8px}
  .opponent-info span{font-weight:600;color:var(--accent-text)}
  .opponent-info small{font-variant-numeric:tabular-nums;font-size:inherit}
  .opponents button,.dataset button{font-size:var(--font-12);padding:6px 10px}
  .opponents .filters{gap:6px}
  .opponents .refresh-choice{padding-block:5px;font-size:var(--font-12);max-width:100%;min-width:0}
  .stand-in{margin-top:7px}
  .offline{margin-top:10px;color:var(--accent-text);font-size:var(--font-13);font-weight:620}
  .hp-drain{position:relative}
  .hp-info{display:inline-grid;place-items:center;border:1px solid currentColor;border-radius:50%;height:15px;width:15px;font-size:11px;cursor:help}
  #hp-drain-help{display:none;position:absolute;z-index:5;top:calc(100% + 5px);right:0;width:min(255px,65vw);padding:10px 12px;border:1px solid var(--border);border-radius:8px;background:var(--panel-raised);color:var(--text);font-size:var(--font-13);font-weight:400;line-height:1.5;box-shadow:0 5px 15px #0003;pointer-events:none}
  .hp-drain:hover #hp-drain-help,.hp-drain:focus-within #hp-drain-help{display:block}
  .stress-results .risk{color:#ea936e;font-weight:650}
  .risk-estimate{display:flex;align-items:baseline;gap:1px 4px;justify-content:space-between;flex-wrap:wrap}
  .build-tabs .risk-estimate{font-size:var(--font-11)}
  .hp-range{white-space:nowrap;font-variant-numeric:tabular-nums}
  .trial-clock{font-size:var(--font-18);font-variant-numeric:tabular-nums}
  .stress-results{display:grid;grid-template-columns:auto 1fr 1fr;gap:8px 10px;padding:12px 14px;background:var(--panel-raised);border:1px solid var(--border);border-radius:10px;text-align:right;font-variant-numeric:tabular-nums;margin:12px 0;font-size:var(--font-13)}
  .stress-results>:nth-child(3n+1){text-align:left}
  .dataset .import{margin-left:auto}
  .course label,.dataset label{display:grid;gap:4px}
  .dataset[hidden]{display:none}
  .math .line{font-size:var(--font-12);margin:7px 0}.math summary{font-size:var(--font-12);color:var(--accent-text)}
  .expectations{display:grid;grid-template-columns:repeat(auto-fit,minmax(84px,1fr));gap:10px;margin:10px 0;padding:6px}
  .expectations b{font-size:var(--font-15)}
  .dataset{margin-top:14px;padding:12px 16px}
  .edit-actions button{font-size:var(--font-12);padding:5px 9px}
  .dataset-grid,.inputs{display:flex;gap:8px;align-items:flex-end;flex-wrap:wrap}
  label{font-size:var(--font-11);color:var(--subtle);font-weight:550}
  .inputs label,.dataset-grid label{display:grid;gap:4px}
  .editor{border:1px solid var(--accent);padding:16px;background:var(--panel);border-radius:10px;margin:0 0 16px}
  .inputs{margin:12px 0}.inputs label{flex:1 0 105px;min-width:0}
  .inputs.five label{flex-basis:80px;text-transform:capitalize}
  .inputs.grades label{flex-basis:66px}
  .inputs .fast{display:flex;align-items:center;height:32px}
  .edit-actions{display:flex;flex-wrap:wrap;gap:6px}
  .use-list{min-width:140px}
  .boost-saving,.boost-info>div,.boost-name{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
  .boost-saving{justify-content:space-between;background:var(--accent-soft);border-radius:9px;
    padding:9px 12px;margin:9px 0;font-size:var(--font-12);color:var(--subtle)}
  .boost-info{min-width:0}
  .boost-info b{color:var(--accent-text);line-height:1.6}
  .boost-name{background:transparent;border:0;padding:2px 0;color:var(--text);font-size:inherit;
    max-width:100%;white-space:normal;text-align:left}
  .boost-name:hover{color:var(--accent-text);text-decoration:underline}
  .boost-price{color:var(--subtle);font-variant-numeric:tabular-nums;font-size:var(--font-11)}
  .swap-boost{font-size:inherit;background:var(--panel);color:var(--accent-text);font-weight:600}
  .comparison{scroll-margin-top:12px;container:optimizer / inline-size}
  .result-controls .controls{gap:8px;max-width:100%}

  .tradeoff{display:flex;align-items:center;gap:6px 14px;flex-wrap:wrap;font-size:var(--font-12);margin:12px 0}
  .tradeoff b,.tradeoff button{color:var(--accent-text)}
  .tradeoff button{font-weight:650;font-size:inherit;background:transparent;padding:0;border:none;text-decoration:underline;text-underline-offset:3px}
  .provisional{margin-top:15px}
  .build-tabs{display:flex;flex-wrap:wrap;gap:7px;margin:10px 0}
  .build-tabs button{flex:1 1 9.5em;align-items:stretch;justify-content:flex-start;flex-direction:column;gap:6px;padding:10px 8px;white-space:normal;text-align:left;min-width:0;font-size:var(--font-13)}
  @container optimizer (min-width:20em) and (max-width:39.5em){.build-tabs.four button{flex-basis:40%}}
  @container optimizer (min-width:39.5em) and (max-width:49.5em){.build-tabs:not(.four):has(:nth-child(5)) button{flex-basis:30%}}
  .choice-heading{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 14px;margin-top:16px}
  .build-tabs.options{display:grid;grid-template-columns:minmax(0,1fr);gap:6px;margin:10px 0 16px}
  .build-tabs.options button{display:grid;align-items:center;grid-template-columns:6.5em minmax(120px,.65fr) minmax(0,1.08fr) minmax(0,2.52fr) minmax(110px,auto);gap:8px 15px;padding:11px 15px 11px 38px;overflow-wrap:anywhere;line-height:1.35}
  .build-tabs.options button::after{right:auto;top:calc(50% - 7px);left:13px}
  .build-tabs.options .conflict-mark{right:auto;left:11px;top:1px}
  .build-tabs.options button>small:first-child{font-size:var(--font-13);padding-right:0;white-space:normal;overflow:visible}
  .build-tabs.options .option-note{display:grid;gap:2px;color:var(--subtle);font-size:var(--font-12);padding-left:15px;border-left:1px solid var(--border)}
  .option-note strong{font-weight:650;color:var(--text);font-size:var(--font-13)}
  .options .score-cell .peak{font-variant-numeric:tabular-nums;color:var(--text);white-space:normal}
  .options .score-cell b{font-size:var(--font-15);color:var(--accent-text);font-variant-numeric:tabular-nums}
  .options .amount{text-align:right;line-height:1.65}
  .options .amount b{font-weight:600}
  .options .swap-cell span{display:flex;align-items:center;gap:6px}
  .options .swap-cell b{font-weight:570}
  .options .swap-cell span+span{margin-top:3px}
  .options .note-title{display:flex;align-items:baseline;gap:3px 10px;flex-wrap:wrap}
  .options .relative{color:var(--subtle);font-weight:550;font-size:var(--font-11);white-space:nowrap}
  .options .chosen .relative{color:var(--accent-text)}
  .options .swap-cell small{margin-top:3px}
  .build-tabs.options .my-build{display:flex;flex-flow:row wrap;gap:6px 18px;justify-content:flex-start}
  .build-tabs.options .my-build .rates{gap:18px}
  .build-tabs.options .my-build .sp{margin:0;border:0;padding:0}
  @container optimizer (max-width:900px){
    .build-tabs.options button{grid-template-columns:6em minmax(112px,.8fr) minmax(0,1.35fr) minmax(0,2.5fr);gap:4px 10px}
    .options .amount{grid-column:1/3;grid-row:2;text-align:left;display:flex;gap:6px;align-items:center;font-size:var(--font-11)}
    .options .swap-cell{grid-row:1/3;grid-column:3}
    .options .option-note{grid-row:1/3;grid-column:4}
  }
  @container optimizer (max-width:650px){
    .build-tabs.options button{grid-template-columns:minmax(0,1fr) minmax(0,1.4fr);gap:5px 10px;padding-left:34px}
    .build-tabs.options button::after{top:12px;left:9px}
    .options .amount{grid-row:2;grid-column:1;display:block}
    .options .score-cell{grid-row:1;grid-column:2}
    .options .swap-cell{grid-row:2;grid-column:2}
    .build-tabs.options .option-note{grid-column:1/-1;grid-row:auto;border:0;border-top:1px solid var(--border);padding:6px 0 0}
  }
  .build-tabs .my-build{border-style:dashed;border-color:var(--accent)}
  .build-tabs .my-build>b:not(.trial-clock){font-weight:550;font-size:var(--font-12);color:var(--subtle)}
  .build-tabs.empty-build .my-build{flex-direction:row;align-items:center;flex-wrap:wrap;gap:10px}
  .empty-build .my-build::after{display:none}
  .build-tabs .rates{display:flex;justify-content:space-between;gap:6px}
  .rates small{font-size:var(--font-10);white-space:nowrap}
  .rates span{display:flex;flex-direction:column;gap:1px}
  .rates span+span{text-align:right}
  .rates b,.build-tabs .pts{font-size:var(--font-16);font-variant-numeric:tabular-nums;line-height:1.2}
  .rates span.objectiveRate b,.build-tabs .pts{color:var(--accent-text)}
  .build-tabs .gap{font-size:var(--font-11);line-height:1.3}
  .build-tabs .sp{margin-top:auto;padding-top:6px;border-top:1px solid var(--border)}
  .search-info{padding:6px 0;color:var(--subtle);font-size:var(--font-12);font-variant-numeric:tabular-nums}
  .search-info summary{cursor:pointer;color:var(--accent-text);font-weight:600}
  .search-info[open]{display:grid;gap:6px}
  .evidence{padding:4px 0}
  .pool{margin-top:8px;align-items:baseline;flex-wrap:wrap;gap:2px 6px}.pool span{color:var(--subtle);font-size:var(--font-12)}
  .ribbon,.bar{display:flex;overflow:hidden;border-radius:6px;margin:6px 0;height:8px;background:var(--border)}
  .bar i,.ribbon i{border-radius:0;transform:none}.bar{height:4px}.bar i{background:var(--accent)}
  .style{margin:6px 0}.style b{text-align:right;color:var(--text)}
  .style i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:8px}
  .omissions{border-top:1px solid var(--border);padding-top:9px;margin:10px 0 6px;font-size:var(--font-12)}
  .miss{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 8px;align-items:center;margin:9px 0}
  .miss small{font-variant-numeric:tabular-nums}
  .miss small:last-child{grid-column:1/-1}
  .skill-link{display:flex;align-items:center;text-align:left;gap:6px;justify-content:flex-start;justify-self:start;padding:0;background:none;border:0;color:var(--text);font-size:var(--font-12);max-width:100%}
  .skill-link span{overflow-wrap:anywhere}
  .skill-link:hover span{text-decoration:underline}
  .miss:has(.skill-link) small:last-child{padding-left:25px}
  .recover-teams{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}
  .recover-teams small{flex:1 1 135px}
  .recover-teams button{font-size:var(--font-12);padding:5px 8px}
  .gold{color:color-mix(in srgb,#f2aa2c 70%,var(--text))}
  .warn{color:var(--text);padding:8px;border-left:3px solid #ea936e}
  .setup{container:race-setup / inline-size}
  .modes{width:100%;display:grid;grid-template-columns:1.28fr 1.17fr 1fr 1fr;gap:7px}
  .modes button{justify-content:center;white-space:nowrap}
  .modes button{padding:10px 5px;font-size:var(--font-13);gap:8px;font-weight:650}
  .modes button.chosen{background:var(--accent);color:#142009}
  .strategy{display:grid;gap:4px}
  .strategy>div{container:roles / inline-size;display:grid;grid-auto-columns:minmax(0,1fr);grid-auto-flow:column;gap:5px}
  .strategy[aria-label="Role"]>div{grid-template-columns:2fr 1fr}
  .strategy>span,.course label{font-size:var(--font-12);font-weight:600;color:var(--subtle)}
  .course select{font-weight:600}
  .build-tabs button{position:relative;border-radius:9px;background:var(--panel-raised)}
  .build-tabs button.chosen{box-shadow:inset 0 0 0 1px var(--accent)}
  .build-tabs button.chosen{background:var(--accent-soft)}
  .build-tabs button:after{content:'';position:absolute;right:9px;top:10px;width:13px;height:13px;border:1px solid var(--border);border-radius:50%}
  .build-tabs button.chosen:after{content:'✓';display:grid;place-items:center;line-height:1;font-size:11px;font-weight:900;color:#142009;background:var(--accent);border-color:var(--accent)}
  .build-tabs button>small:first-child,.build-tabs .role{font-weight:650;color:var(--text)}
  .build-tabs button>small:first-child{padding-right:17px;line-height:1.35;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}
  .build-tabs .mine{color:var(--accent-text)}
  .build-tabs .conflict-mark{position:absolute;top:8px;right:30px;color:color-mix(in srgb,#ec9b31 80%,var(--text));font-size:14px}
  .build-tabs button:has(.conflict-mark)>small:first-child{padding-right:35px}
  .build-tabs button.chosen>small:first-child{color:var(--accent-text)}
  .shop-search{display:grid;grid-template-columns:minmax(0,1fr);gap:10px}
  .shop-search input[type=search]{width:100%;padding-inline:11px;border-radius:9px}
  .shop-search select{border-radius:9px}
  .shop-scope,.shop-status{display:flex;gap:3px;font-size:var(--font-12);font-weight:600;color:var(--subtle)}
  .shop-scope{background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:3px}
  .shop-status{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}
  .shop-scope label,.shop-status label{position:relative;display:flex;min-width:0;flex:1 1 auto}
  .shop-tools input[type=radio]{position:absolute;inset:0;margin:0;opacity:0;width:100%;height:100%;padding:0;cursor:pointer}
  .shop-tools input[type=radio]:disabled{cursor:default}
  .shop-scope span,.shop-status span{display:flex;flex:1;align-items:center;justify-content:center;gap:5px;
    cursor:pointer;text-align:center;border-radius:7px;border:1px solid transparent;padding:5px}
  .shop-status span{border-color:var(--border);padding:7px 8px;justify-content:space-between;border-radius:9px}
  .shop-status b{font-size:var(--font-11);line-height:1.55;min-width:2em;text-align:center;padding:0 4px;border-radius:6px;background:var(--bg)}
  .shop-tools input:enabled:not(:checked):hover+span{background:var(--panel-raised);color:var(--text)}
  .shop-tools input:checked+span{color:var(--accent-text);background:var(--accent-soft);border-color:color-mix(in srgb,var(--accent) 55%,transparent)}
  .shop-status input:checked+span b{background:var(--accent);color:#142009}
  .shop-tools input:disabled+span{opacity:.53;cursor:default}
  .shop-tools input:focus-visible+span{outline:2px solid var(--accent);outline-offset:2px}
  .empty-shop{display:flex;align-items:center;justify-content:center;gap:12px;min-height:88px;color:var(--subtle)}
  .empty-shop button{font-size:var(--font-12)}
  @container advisor-layout (max-width:840px){
    .shop-workspace{grid-template-columns:minmax(0,1fr);gap:12px}
    .shop-tools{display:contents}
    .shoplist{grid-area:auto}
    .basket,.shop-filters{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:12px}
    .basket+.shop-filters{margin-top:0;padding-top:12px}
    .basket{position:sticky;top:8px;z-index:6;box-shadow:0 5px 18px #0003;background:var(--panel-raised);gap:8px}
    .compare-actions{grid-template-columns:auto minmax(0,1fr)}
    .basket .compare{padding:9px 6px}
    .shop-search{grid-template-columns:minmax(0,1fr) auto}
    .shop-scope{grid-column:1/-1;grid-row:2}
  }
  @container advisor-layout (min-width:445px) and (max-width:840px){
    .shop-status{grid-template-columns:repeat(3,minmax(0,1fr))}
  }
  @container advisor-layout (max-width:365px){
    .compare-actions{grid-template-columns:minmax(0,1fr)}
  }
  .course,.conditions{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));align-items:end;gap:12px 16px;margin-top:16px}
  .conditions{grid-template-columns:repeat(3,minmax(0,1fr));margin-top:12px}
  .conditions label{display:grid;gap:4px;color:var(--subtle);font-size:var(--font-12);font-weight:600;min-width:0}
  .course label,.strategy{min-width:0}
  .course label select,.conditions label select{width:100%;min-width:0;min-height:36px}
  @container race-setup (min-width:74em){
    .course{grid-template-columns:minmax(18em,1.5fr) minmax(22em,1.8fr) minmax(18em,1.5fr) minmax(10em,1fr);gap:10px}
    .conditions{grid-template-columns:repeat(6,minmax(0,1fr));gap:10px}
  }
  @container race-setup (min-width:59em){
    .course.three{grid-template-columns:minmax(16em,1.3fr) minmax(22em,1.65fr) minmax(18em,1.35fr);gap:10px}
  }
  .course.trials{grid-template-columns:minmax(0,1fr) minmax(0,1.65fr)}
  .modes button[disabled][title]{filter:grayscale(1);color:var(--muted);cursor:not-allowed}
  @container race-setup (max-width:52em){
    .modes button{padding:9px 4px;font-size:var(--font-12);gap:5px}
  }
  @container race-setup (max-width:46em){
    .context .course-facts{flex-basis:100%}
    .modes{grid-template-columns:1fr 1fr}
    .course,.conditions{gap:10px}
    .course>:is(.event,.strategy[aria-label="Strategy"]){grid-column:1/-1}
    .course.trials>label:first-child,.course.three>label:first-child{grid-column:1/-1}
    .course.three>.hp-drain{grid-column:1/-1}
  }
  @container race-setup (max-width:38em){
    .course{grid-template-columns:minmax(18em,1.5fr) minmax(0,1fr)}
  }
  @container race-setup (max-width:30em){
    .course,.conditions{grid-template-columns:minmax(0,1fr)}
    .modes button{white-space:normal}
    .modes button svg{display:none}
    .opponents .controls{flex:1}
  }
  .test-forms{display:flex;gap:5px;flex-wrap:wrap;align-items:center}
  .test-forms button{justify-content:center;min-width:0;font-size:var(--font-11);padding:5px 10px}
  .advisor .test-forms select{font-size:var(--font-11);max-width:52%;padding-block:5px}

  .form-label{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .adoption{flex:1 0 13em}
  .evo-choice .form-stats{flex-basis:100%}
  .adoption b{color:var(--text)}
  .form-stats{margin-top:9px;padding-block:8px;border-block:1px solid var(--border)}
  .form-stats div{display:grid;grid-template-columns:1.5fr 1fr 1fr 1.15fr;gap:3px;margin:5px 0;text-align:right;font-size:var(--font-11)}
  .form-stats div>:first-child{text-align:left}
  .scorehelp{margin-bottom:12px}
  .buy-list{list-style:none;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 18px;padding:0;margin:12px 0}
  .buy-list li{display:flex;gap:9px;align-items:center;padding:9px 4px;border-top:1px solid var(--border);color:var(--text)}
  .buy-list li:hover{background:var(--panel-raised)}
  .purchase-info{flex:1;min-width:0;text-align:left;white-space:normal;padding:0;border:none;background:none;font-weight:400;justify-content:flex-start;gap:9px}
  .purchase-info:hover b{text-decoration:underline;text-underline-offset:3px}
  .buy-list .icon{width:34px;flex:none;display:grid;place-items:center}
  .purchase-name{min-width:0;overflow-wrap:anywhere}
  .purchase-name b{font-size:var(--font-13);font-weight:600}
  .purchase-name small{margin-top:2px}
  .buy-list .explain{font-weight:570;padding:4px 7px;color:var(--accent-text);font-size:var(--font-12);border-radius:8px;background:transparent;border:1px solid var(--border)}
  .buy-list .explain:hover{background:var(--panel-raised);border-color:var(--accent-text)}
  @container optimizer (max-width:55em){.buy-list:has(.explain){grid-template-columns:1fr}}
  @container optimizer (max-width:25em){.buy-list li:has(.explain){flex-wrap:wrap}.buy-list li:has(.explain) .purchase-info{flex-basis:70%}}
  .skill-evidence{display:grid;gap:5px;border-radius:8px;background:var(--panel-raised);padding:12px;margin:12px 0;font-size:var(--font-12);line-height:1.45;color:var(--muted)}
  .skill-evidence b{color:var(--text)}
  .field-mix{display:flex;gap:4px 18px;flex-wrap:wrap;font-variant-numeric:tabular-nums}
  .field-mix b{margin-left:4px}
  .effect{flex:none;width:clamp(168px,36%,210px);text-align:right;margin-left:auto;color:var(--subtle);font-size:var(--font-12)}
  .effect small{font-size:var(--font-10);margin-top:2px}
  .effect .verdict-note{color:var(--text);font-size:var(--font-11)}
  @container optimizer (max-width:42em){.buy-list{grid-template-columns:1fr}}
  .verdict{display:flex;align-items:center;gap:12px;justify-content:space-between;flex-wrap:wrap}
  .verdict strong{font-size:var(--font-26);letter-spacing:-.025em;color:var(--accent-text)}
  .right{text-align:right}.right button{padding:3px 0;background:none;color:var(--accent-text);border:none;font-size:var(--font-12)}
  .purchase{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(205px,100%),1fr));gap:6px 14px;margin:10px 0}
  .purchase>span{display:flex;padding:4px 0;align-items:center;gap:6px;font-size:var(--font-12);color:var(--text)}
  .purchase b{margin-left:auto;color:var(--subtle)}.impact{margin-top:2px}
  .verdict{scroll-margin:18px;outline:none}
  summary{cursor:pointer}
  .good{color:var(--accent-text)}
  .detail{border-radius:8px;padding:12px;background:var(--panel-raised)}

  .detail .line{margin-bottom:8px}
  .progress{margin-top:12px}.progress progress{min-width:0;flex:1;accent-color:var(--accent)}
  @container advisor-layout (max-width:840px){
    .grid{grid-template-columns:minmax(0,1fr)}
    .primary-flow,.overview{display:contents}
    .grid .comparison,.grid .shop-workspace{order:2;grid-column:1}
    .rival-report{order:3}
    .stats{order:3;flex-basis:100%;max-width:100%}.hero{gap:14px}}
  @container(max-width:540px){section{padding:10px}.hero{padding:10px}.stats{gap:5px}}
</style>
