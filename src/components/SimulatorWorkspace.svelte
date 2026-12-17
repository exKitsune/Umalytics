<script lang="ts">
  import {statColors} from '../sandbox/stat-colors';
  import {onMount} from 'svelte';
  import {readWorkspaceSession,checkpointWorkspace} from '../sandbox/session';
  const restoredSession=readWorkspaceSession().simulator;
  import {mergeJobProgress} from '../sandbox/progress';
  import {api,saveDesktopExport} from '../api';
  import {jsonDownloadName} from '../data/umalator';
  import {exportUma,importUmas} from '../sandbox/uma-transfer';
  import {loadSimulationDashboard} from '../sandbox/dashboard';
  import {type ReferenceData} from '../data/reference';


  import {type PreparedRace} from '../analysis/prepared';
  import {blankSetup,blankUma,participant,randomSeed,uid,type UmaBuild,type Setup,type Library,type Job} from '../sandbox/model';
  import {totalSkillCost} from '../data/skill-cost';

  import UmaEditor from './UmaEditor.svelte';
  import UmaScreenshotImport from './UmaScreenshotImport.svelte';
  import ScreenshotImportIcon from './ScreenshotImportIcon.svelte';
  import {syncParticipantAptitudes,replaceParticipantBuild} from '../sandbox/aptitudes';
  import EventPresets from './EventPresets.svelte';
  import SaveAsDialog from './SaveAsDialog.svelte';
  import {setupTeams,addTeam,deleteTeam,fullTeams,TEAM_SIZE} from '../sandbox/teams';
  import UmaPortrait from './SimulatorPortrait.svelte';
  import GameIcon from './GameIcon.svelte';
  import {withOwnUnique,normalizePopularity,defaultOutfitSkills} from '../sandbox/editor';
  import UmaLibrary from './UmaLibrary.svelte';
  import SimulatorTeams from './SimulatorTeams.svelte';
  import {opponentProvider} from '../data/advisor-download';
  import type {Team,TeamMember} from '../sandbox/model';
  import SimulatorConditions from './SimulatorConditions.svelte';
  import {impactSetup,type ImpactRequest} from '../sandbox/insights';
  import type {AutomaticSkills} from '../sandbox/automatic-skills';
  import MoodPicker from './MoodPicker.svelte';
  import RaceIconPicker from './RaceIconPicker.svelte';
  import SimSymbol from './SimSymbol.svelte';
  import SimulationResults from './SimulationResults.svelte';
  export let mode:'races'|'simulator'|'umas';
  export let reference:ReferenceData;
  export let token:string|undefined;
  export let incoming:{setup:Setup;warnings:string[]}|null=null;
  export let onOpen:(value:PreparedRace,reference:ReferenceData)=>void;
  export let onMode:(mode:'simulator'|'umas')=>void;
  export let onNavigate:(view:'setup'|'results',jobId?:string)=>void=()=>{};
  let navigationVersion=0,lastNavigation='';
  export function cancelNavigation(){navigationVersion++;opening=null;}
  export async function navigateTo(next:'setup'|'results',jobId?:string){
    cancelNavigation();const version=navigationVersion;
    if(jobId&&job?.id!==jobId){const loaded=await api<Job>(`simulator/job?id=${encodeURIComponent(jobId)}`);if(version!==navigationVersion)return;job=loaded;if(!setup.participants.length&&!restoredSession)setup=editable(structuredClone(loaded.setup));void loadImpacts();}
    if(version===navigationVersion)view=next;
  }
  $: if(initialized&&mode==='simulator'&&lastNavigation!==`${view}:${job?.id??''}`){lastNavigation=`${view}:${job?.id??''}`;onNavigate(view,job?.id);}
  let setup:Setup={...(restoredSession?.setup??blankSetup()),autoPopularity:true},library:Library={umas:[],setups:[],conditions:[],templates:[]},warnings:string[]=restoredSession?.warnings??[],seen:unknown;
  let error='',notice='',busy=false,job:Job|null=null,history:Pick<Job,'id'|'phase'|'createdAt'|'total'|'completed'|'impactSourceId'|'autoImpact'>[]=[],view:'setup'|'results'=restoredSession?.view??'setup';
  let outfitDefaults:number[]=restoredSession?.outfitDefaults??[];
  let editing:UmaBuild|null=restoredSession?.editing??null,editingSlot:number|null=restoredSession?.editingSlot??null,opening:number|null=null,conditionName='',conditionId='',setupId='',libraryView=restoredSession?.libraryView??'unfiled',importInput:HTMLInputElement;
  let saveSetupAs=false,sharedMood=5,addingTeam:number|null=restoredSession?.addingTeam??null;
  $: teams=setupTeams(setup);
  // Scalar dependency keeps unrelated setup edits from reloading the pool.
  $: rotatingEvents=mode==='simulator'&&view==='setup'&&initialized
    ?[...new Set(teams.flatMap(t=>t.rotation?[t.rotation.event]:[]))].sort().join(','):'';
  $: if(token&&rotatingEvents){
    void api('advisor/simulator-preload',{events:rotatingEvents.split(',')},token)
      .catch(()=>{}); // Run validates the snapshot even if preloading failed.
  }
  $: full=fullTeams(setup);
  $: oversized=groups.some(g=>g.id!==null&&g.participants.length>TEAM_SIZE);
  let target:Team|null=null;
  function editedTeam(id:number|null){
    if(id!==null&&setup.teams?.some(t=>t.id===id&&t.pick))
      setup.teams=setup.teams.map(t=>t.id===id?{id,name:t.name}:t);
  }
  function removeTrio(id:number){
    const remaining=setup.participants.filter(p=>p.team!==id);
    const order=[...remaining].sort((a,b)=>a.gate-b.gate);
    setup={...setup,teams:teams.map(t=>t.id===id?{id,name:t.name}:t),
      participants:normalizePopularity(remaining.map(p=>({...p,gate:order.indexOf(p)+1})))};
  }
  function chooseTeam(team:Team,members:TeamMember[]){
    const slots=setup.participants.filter(p=>p.team===team.id);
    const roster=setup.participants.filter(p=>p.team!==team.id);
    const added=members.map((m,i)=>{
      const {strategy,surface,distance,strategyAptitude}=m;
      const uma={...m.uma,id:uid(),name:reference.metadata.characters[m.uma.charaId]??m.uma.name};
      const slot=slots[i]??participant(uma,roster.length+i);
      return syncParticipantAptitudes({...slot,uma,team:team.id,strategy,
        aptitudeOverrides:{surface,distance,strategyAptitude}},reference.courses[setup.courseId]);
    });
    setup={...setup,teams:teams.map(t=>t.id===team.id?team:t),participants:slots.length
      ?setup.participants.map(p=>p.team===team.id?added[slots.indexOf(p)]:p):[...roster,...added]};
    target=null;
  }
  $: groups=[...teams.map(t=>({...t,participants:setup.participants.filter(p=>p.team===t.id)})),{id:null,name:'Individuals',rotation:undefined,pick:undefined,participants:setup.participants.filter(p=>p.team===null)}];
  let renamingTeam:number|null=null,teamNameDraft='';
  function renameTeam(team:{id:number;name:string}){teamNameDraft=team.name;renamingTeam=team.id;}
  function finishTeamName(id:number){if(renamingTeam!==id)return;const name=teamNameDraft.trim()||`Team ${id+1}`;setup={...setup,teams:teams.map(t=>t.id===id?{...t,name}:t)};renamingTeam=null;}
  function focusTeamName(node:HTMLInputElement){node.focus();node.select();}
  function newTeam(){setup=addTeam(setup);}
  function startTeamParticipant(team:number|null){addingTeam=team;edit(null);}
  let screenshotImport=false,screenshotImportId='';
  let screenshotImporter:{clear:()=>void}|undefined;
  let actionNotice='',actionTimer:ReturnType<typeof setTimeout>|undefined;
  function notify(text:string){dismissAdded();clearTimeout(actionTimer);actionNotice=text;actionTimer=setTimeout(()=>actionNotice='',5000);}
  let addedRacer=0,addedTimer:ReturnType<typeof setTimeout>|undefined;
  const racerOrdinal=(n:number)=>`${n}${n%100>=11&&n%100<=13?'th':({1:'st',2:'nd',3:'rd'} as Record<number,string>)[n%10]??'th'}`;
  function dismissAdded(){addedRacer=0;clearTimeout(addedTimer);}
  function addFromLibrary(uma:UmaBuild){
    if(setup.participants.length>=18)return;
    addingTeam=null;addUma(uma);view='setup';addedRacer=setup.participants.length;
    clearTimeout(addedTimer);addedTimer=setTimeout(dismissAdded,5000);
  }
  $: if(mode!=='umas')dismissAdded();
  $: if(setup.moodOverride?.mode==='fixed')sharedMood=setup.moodOverride.mood;
  function sharedMoodMode(mode:'fixed'|'random',enabled:boolean){
    if(enabled)setup.moodOverride=mode==='fixed'?{mode,mood:sharedMood}:{mode};
    else delete setup.moodOverride;
    setup=setup;
  }
  function changeSharedMood(mood:number){sharedMood=mood;setup.moodOverride={mode:'fixed',mood};}
  function editable(value:Setup):Setup{return {...value,autoPopularity:true,teams:setupTeams(value),participants:normalizePopularity(value.participants).map(p=>value.teams?.some(t=>t.id===p.team&&(t.pick||t.rotation))?p:{...p,uma:withOwnUnique(p.uma,reference)})};}
  function addUma(uma:UmaBuild){
    if(addingTeam!==null&&full.has(addingTeam))throw new Error('This team already has three runners.');
    editedTeam(addingTeam);setup.participants=[...setup.participants,{...participant(withOwnUnique(uma,reference),setup.participants.length),team:addingTeam}];}
  let stopped=false,polling=false,autoOpened='',initialized=false;
  $: if(initialized)checkpointWorkspace({simulator:{addingTeam,setup,warnings,view,jobId:job?.id,editing,outfitDefaults,editingSlot,libraryView}});
  $: totalRuns=setup.count*(1+(setup.variations?.builds.length??0));
  $: multiRun=setup.count!==1||!!setup.variations;
  let impactJob:Job|null=null,impactJobs:Job[]=[];
  let automatic:AutomaticSkills|null=null;
  const running=(j:Job|null)=>!!j&&['queued','running'].includes(j.phase);
  $: progressJob=running(impactJob)?impactJob:job;
  $: visibleHistory=history.filter(h=>!h.impactSourceId);
  $: if(incoming&&incoming!==seen){seen=incoming;setup=editable(structuredClone(incoming.setup));warnings=incoming.warnings;view='setup';}
  $: courses=Object.values(reference.courses).sort((a,b)=>a.trackName.localeCompare(b.trackName)||a.distance-b.distance);
  $: if(!setup.courseId&&courses.length)setup.courseId=courses[0].id;
  $: active=running(job)||running(impactJob);
  export async function refreshLibrary(){library=await api<Library>('simulator/library');}
  async function save(collection:keyof Library,record:unknown){library=await api<Library>('simulator/library',{collection,record},token);notice='Saved locally.';}
  function checkpointEditor(value:UmaBuild,defaults:number[]){editing=value;outfitDefaults=defaults;}
  async function saveUma(uma:UmaBuild){const importedId=screenshotImportId,imported=!!importedId&&editing?.id===importedId;await save('umas',uma);if(imported&&screenshotImportId===importedId){screenshotImporter?.clear();screenshotImportId='';}}
  async function saveTemplate(name:string,skills:UmaBuild['skills']){await save('templates',{id:uid(),name,skills});}
  async function organize(body:unknown){library=await api<Library>('simulator/library',body,token);}
  function edit(index:number|null,value?:UmaBuild){
    editingSlot=index;editing=structuredClone(value??{...blankUma(),folderId:libraryView.startsWith('folder:')?libraryView.slice(7):''});
    outfitDefaults=[];
    if(!value){
      const initial=defaultOutfitSkills(editing,reference);
      editing=initial.uma;
      outfitDefaults=initial.automatic;
    }
    const saved=library.umas.find(u=>u.id===editing?.id);
    if(saved)Object.assign(editing,{folderId:saved.folderId,tags:saved.tags,favorite:saved.favorite,archived:saved.archived});
  }
  async function apply(uma:UmaBuild){try{if(mode==='umas'){editing=null;return;}else if(editingSlot!==null){editedTeam(setup.participants[editingSlot].team);setup.participants[editingSlot]=replaceParticipantBuild(setup.participants[editingSlot],uma,reference.courses[setup.courseId]);setup=setup;}else{addUma(uma);}editing=null;}catch(e){error=String(e);}}
  $: {const course=reference.courses[setup.courseId],participants=setup.participants.map(p=>syncParticipantAptitudes(p,course));if(participants.some((p,i)=>!setup.participants[i].aptitudeOverrides||!setup.participants[i].uma.aptitudes||p.surface!==setup.participants[i].surface||p.distance!==setup.participants[i].distance||p.strategyAptitude!==setup.participants[i].strategyAptitude))setup={...setup,participants};}
  function removeSlot(index:number){editedTeam(setup.participants[index].team);setup.participants=normalizePopularity(setup.participants.filter((_,i)=>i!==index).map((p,i)=>({...p,gate:i+1}))); }
  function changeGate(index:number,gate:number){if(setup.shuffleGates)return;const previous=setup.participants[index].gate,other=setup.participants.findIndex((p,i)=>i!==index&&p.gate===gate);if(other>=0)setup.participants[other].gate=previous;setup.participants[index].gate=gate;setup=setup;}
  async function run(){busy=true;error='';try{if(!setup.keepSeed)setup.seed=randomSeed();job=await api<Job>('simulator/run',{setup},token);impactJobs=[];automatic=null;view='results';await poll();}catch(e){error=String(e);}finally{busy=false;}}
  async function loadImpacts(){if(!job)return;const source=job,id=source.id,version=navigationVersion;automatic=null;const saved=await api<Job[]>(`simulator/impacts?id=${encodeURIComponent(id)}`);if(version!==navigationVersion||job?.id!==id)return;impactJobs=saved;
    if(token&&source.phase==='complete'&&source.total>1&&!source.impactSourceId&&!source.setup.variations){const state=await api<AutomaticSkills>('simulator/auto-impacts',{jobId:id},token);if(version===navigationVersion&&job?.id===id)automatic=state;}
  }
  async function refreshAutomatic(){if(!job||!automatic)return;const id=job.id,version=navigationVersion,state=await api<AutomaticSkills>(`simulator/auto-impacts?id=${encodeURIComponent(id)}`);if(version!==navigationVersion||job?.id!==id||!state)return;automatic=state;
    for(const meta of state.jobs){const previous=impactJobs.find(j=>j.id===meta.id);if(previous?.completed===meta.completed&&previous.phase===meta.phase)continue;
      const next=previous?await refreshJob(previous):await api<Job>(`simulator/job?id=${encodeURIComponent(meta.id)}&impact=1`);if(version!==navigationVersion||job?.id!==id)return;impactJobs=[...impactJobs.filter(j=>j.id!==next.id),next];}
  }
  async function toggleAutomatic(enabled:boolean){if(!job)return;try{const id=job.id,state=await api<AutomaticSkills>('simulator/auto-impacts',{jobId:id,enabled},token);if(job?.id===id)automatic=state;}catch(e){error=String(e);}}
  async function measureImpact(request:ImpactRequest){if(!job||active||busy)return;busy=true;error='';try{const source=job;const input=impactSetup(source.setup,request);impactJob=await api<Job>('simulator/run',{setup:input,impactSourceId:source.id},token);if(job?.id===source.id)impactJobs=[...impactJobs,impactJob];await poll();}catch(e){error=String(e);}finally{busy=false;}}
  async function refreshJob(previous:Job){const next=await api<Job>(`simulator/job?id=${encodeURIComponent(previous.id)}&after=${previous.runCursor??0}${previous.impactSourceId?'&impact=1':''}`);return mergeJobProgress(previous,next);}
  async function poll(){if(polling||stopped)return;const version=navigationVersion;polling=true;try{
    if(job&&running(job)){const id=job.id;const next=await refreshJob(job);if(version!==navigationVersion)return;if(job?.id===id){job=next;if(mode==='simulator'&&next.total===1&&next.phase==='complete'&&autoOpened!==id){autoOpened=id;await openRun(0);}if(next.phase==='complete'&&next.total>1)await loadImpacts();if((next as any).openError)error=(next as any).openError;}}
    if(impactJob&&running(impactJob)){const id=impactJob.id;const next=await refreshJob(impactJob);if(version!==navigationVersion||impactJob?.id!==id)return;impactJob=next;if(job?.id===next.impactSourceId)impactJobs=[...impactJobs.filter(j=>j.id!==id),next];if(next.error)error=next.error;}
    const list=await api<typeof history>('simulator/jobs');if(version!==navigationVersion||stopped)return;history=list;
    await refreshAutomatic();
  }catch(e){if(version===navigationVersion&&!stopped)error=String(e);}finally{polling=false;}}
  async function historyJob(id:string){cancelNavigation();const version=navigationVersion;error='';try{const loaded=await api<Job>(`simulator/job?id=${encodeURIComponent(id)}`);if(stopped||version!==navigationVersion)return;job=loaded;autoOpened=id;view='results';impactJobs=[];impactJob=null;automatic=null;await loadImpacts();}catch(e){if(!stopped&&version===navigationVersion)error=String(e);}}
  async function openRun(index:number){if(!job||opening!==null)return;opening=index;error='';const id=job.id,version=++navigationVersion;try{
    await api('simulator/open',{jobId:id,index},token);
    let ready=false;
    while(!stopped&&version===navigationVersion&&!ready){const status=await api<Job&{readyRuns:number[];openError?:string}>(`simulator/job?id=${encodeURIComponent(id)}&status=1`);if(status.openError)throw new Error(status.openError);ready=status.readyRuns.includes(index);if(!ready)await new Promise(resolve=>setTimeout(resolve,150));}
    if(stopped||version!==navigationVersion)return;
    const {value,refs}=await loadSimulationDashboard(id,index);if(version===navigationVersion)onOpen(value,refs);
  }catch(e){if(!stopped&&version===navigationVersion)error=String(e);}finally{if(version===navigationVersion)opening=null;}}
  async function cancel(){if(progressJob)await api('simulator/cancel',{jobId:progressJob.id},token);await poll();}
  async function download(name:string,data:unknown):Promise<boolean>{
    const bundle=data as {kind?:string;umas?:UmaBuild[];folders?:Library['folders']};
    if(bundle.kind==='umalytics-uma-library'&&bundle.umas&&bundle.umas.length>0){for(const uma of bundle.umas){if(!await download(uma.name,exportUma(uma,bundle.folders??[],reference)))return false;}if(bundle.umas.length>1)notify(`${bundle.umas.length} Umas exported.`);return true;}
    const filename=jsonDownloadName(name),content=JSON.stringify(data,null,2),label=['umalytics-uma-library','umalytics-uma'].includes((data as {kind?:string})?.kind??'')?'Uma':(data as {kind?:string})?.kind==='umalytics-simulation-results'?'Results':'Setup';
    try{
      if(token){const saved=await saveDesktopExport(filename,content,token);const folder=saved.path.replace(/[\\/][^\\/]+$/,'');notify(`${label} exported to ${/[\\/]Downloads$/i.test(folder)?'Downloads folder':folder}.`);}
      else{const url=URL.createObjectURL(new Blob([content],{type:'application/json'})),link=document.createElement('a');link.href=url;link.download=filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);notify(`${label} download started.`);}
      return true;
    }catch(e){error=String(e);return false;}
  }
  async function importFile(file:File|undefined){if(!file)return;try{if(file.size>8*1024*1024)throw new Error('Simulator imports must be under 8 MB.');const value=JSON.parse(await file.text());const imported=importUmas(value,reference);if(imported){await organize({collection:'umas',action:'import',records:imported.umas,folders:imported.folders});notify(imported.umas.length===1?'Uma imported.':`${imported.umas.length} Umas imported.`);}else if(value.kind==='umalytics-setup'){const imported={...value.setup,id:uid()};await save('setups',imported);setup=editable(imported);view='setup';onMode('simulator');}else throw new Error('Choose an exported Uma or simulator setup. Import captured race JSON through the race library.');}catch(e){error=String(e);}finally{if(importInput)importInput.value='';}}
  async function saveSetup(name:string,id:string){const value={...setup,name,id};await save('setups',value);setup=value;setupId=id;}
  let lastPoll=0;
  function pollProgress(){
    const remaining=active&&progressJob?progressJob.total-progressJob.completed:Infinity;
    const now=performance.now();
    // Keep routine progress at 1 Hz. Pick up short jobs and the final few
    // races promptly without increasing traffic throughout a long batch.
    if(remaining>20&&now-lastPoll<950)return;
    if(active||opening!==null||(automatic&&(!['complete','error','paused'].includes(automatic.phase)||automatic.activeJob))){
      lastPoll=now;
      void poll();
    }
  }
  onMount(()=>{void (async()=>{try{await refreshLibrary();history=await api<typeof history>('simulator/jobs');const running=history.find(j=>j.id===restoredSession?.jobId)??history.find(j=>!j.autoImpact&&['running','queued'].includes(j.phase));if(running&&!job){if(running.impactSourceId){impactJob=await api<Job>(`simulator/job?id=${running.id}`);job=await api<Job>(`simulator/job?id=${running.impactSourceId}`);await loadImpacts();}else job=await api<Job>(`simulator/job?id=${running.id}`);}initialized=true;}catch(e){error=String(e);}})();const timer=setInterval(pollProgress,200);return()=>{stopped=true;cancelNavigation();clearInterval(timer);clearTimeout(addedTimer);clearTimeout(actionTimer);};});
</script>
<div class="sim-workspace" hidden={mode==='races'}>
  <input class="file-input" bind:this={importInput} type="file" accept=".json" onchange={e=>importFile(e.currentTarget.files?.[0])}/>
  <div class="sim-title"><div>{#if mode!=='umas'}<span class="eyebrow">RACE LAB</span>{/if}<h1>{mode==='umas'?'Umas':'Simulator'}</h1></div><div class="toolbar"><button onclick={()=>importInput.click()}>Import JSON</button>{#if mode==='umas'}<button onclick={()=>screenshotImport=true}><ScreenshotImportIcon size={20}/>Import Uma from Screenshots</button><button class="primary" onclick={()=>edit(null)}>＋ Create Uma</button>{:else}<button onclick={()=>{setup=blankSetup();warnings=[];view='setup';}}>New setup</button>{/if}</div></div>
  {#if error}<div class="notice error" role="alert"><span>{error}</span><button onclick={()=>error=''}>×</button></div>{/if}
  {#if notice}<div class="notice" role="status"><span>{notice}</span><button onclick={()=>notice=''}>×</button></div>{/if}
  {#if !initialized}<p class="muted">Opening local simulator library…</p>{/if}
  {#if mode==='umas'}
    <UmaLibrary {library} {reference} bind:view={libraryView} onEdit={uma=>edit(null,uma)} onMutate={organize} onExport={download} onNotify={notify} canAdd={setup.participants.length<18} onChoose={addFromLibrary}/>
  {:else}
    <div class="sim-tabs"><button class:active={view==='setup'} onclick={()=>view='setup'}>Race setup</button><button class:active={view==='results'} disabled={!job} onclick={()=>view='results'}>Results{job?` · ${job.completed??0}/${job.total}`:''}</button>{#if active}<span class="muted">Simulating in the service…</span>{/if}</div>
    {#if active||job?.phase==='failed'||job?.phase==='cancelled'||job?.phase==='interrupted'}<div class="job-progress"><progress max={progressJob?.total??1} value={progressJob?.completed??0}></progress><span>{progressJob?.impactSourceId?'Win impact · ':''}{progressJob?.completed??0} / {progressJob?.total} · {progressJob?.phase}</span>{#if active}<button onclick={cancel} title={progressJob?.impactSourceId?"Finishes the races already running; starts no more.":undefined}>Cancel</button>{/if}{#if job?.error}<p role="alert">{job.error}</p>{/if}</div>{/if}
    {#if view==='results'&&job}
      <section class="panel sim-section"><div class="sim-actions"><button onclick={()=>{setup=editable(structuredClone(job!.setup));view='setup';warnings=[];}}>Edit this setup</button><button onclick={()=>download(`${job!.setup.name}-results`,{kind:'umalytics-simulation-results',job})}>Export results</button></div><SimulationResults {job} {reference} onOpen={openRun} {opening} {impactJobs} {automatic} onAutomatic={toggleAutomatic} onMeasure={measureImpact} measuring={active||busy} canMeasure={!!token}/></section>
    {:else}
      {#if warnings.length}<details class="import-warnings" open><summary>Review imported inputs · {warnings.length} notes</summary>{#each warnings as warning}<p>{warning}</p>{/each}</details>{/if}
      <section class="panel sim-section"><div class="section-head"><h2>Race settings</h2><div class="toolbar preset-toolbar"><EventPresets bind:setup {reference}/><select aria-label="Saved race setup" bind:value={setupId}><option value="">Saved setups…</option>{#each library.setups as s}<option value={s.id}>{s.name}</option>{/each}</select><button disabled={!setupId} onclick={()=>{const s=library.setups.find(s=>s.id===setupId);if(s){setup=editable(structuredClone(s));warnings=[];}}}>Load</button><button disabled={oversized} onclick={()=>saveSetupAs=true}>Save As</button><button onclick={()=>download(setup.name,{kind:'umalytics-setup',schemaVersion:1,setup})}>Export</button></div></div>
      <SimulatorConditions bind:setup {reference}/>
      <details class="condition-presets"><summary>Condition presets</summary><div class="toolbar"><select aria-label="Condition preset" bind:value={conditionId}><option value="">Saved conditions…</option>{#each library.conditions as p}<option value={p.id}>{p.name}</option>{/each}</select><button disabled={!conditionId} onclick={()=>{const p=library.conditions.find(p=>p.id===conditionId);if(p){const {id,name,...conditions}=p;setup={...setup,...conditions};}}}>Apply</button><input placeholder="Preset name" aria-label="Preset name" bind:value={conditionName}/><button disabled={!conditionName.trim()} onclick={async()=>{try{const {courseId,weather,ground,season,time,grade}=setup;await save('conditions',{id:uid(),name:conditionName,courseId,weather,ground,season,time,grade});conditionName='';}catch(e){error=String(e);}}}>Save conditions</button></div></details></section>
      <section class="panel sim-section"><div class="section-head participant-heading">
        <h2>Participants <small>{setup.participants.length} / 18</small></h2>
        <div class="shared-controls">
          <label class="race-toggle"><input type="checkbox" bind:checked={setup.shuffleGates}/>Randomize gates</label>
          <label class="race-toggle"><input type="checkbox" checked={setup.moodOverride?.mode==='random'} onchange={e=>sharedMoodMode('random',e.currentTarget.checked)}/>Randomize moods</label>
          <div class="race-toggle fixed-mood">
            <label><input type="checkbox" checked={setup.moodOverride?.mode==='fixed'} onchange={e=>sharedMoodMode('fixed',e.currentTarget.checked)}/>Fixed mood</label>
            <MoodPicker label="" size={22} value={sharedMood} onChange={changeSharedMood}/>
          </div>
          <button disabled={!setup.participants.length} onclick={()=>{setup={...setup,participants:[],teams:teams.map(({id,name})=>({id,name})),variations:undefined};}}>Clear participants</button>
        </div>
      </div>
      {#if oversized}<p role="alert">Teams can have up to three runners. Move extra runners to another team or choose No team.</p>{/if}
      <div class="team-bands">{#each groups as group (group.id??'independent')}
      <section class="team-band" style={`--team-color:${group.id===null?'#b2becb':['#78b6ed','#ef777c','#7aca9b','#e5bf65','#bca0ee'][group.id%5]}`} aria-label={group.name}>
        <div class="team-head">{#if group.id!==null}{#if renamingTeam===group.id}<input class="team-name-input" aria-label="Team name" bind:value={teamNameDraft} maxlength="80" use:focusTeamName onblur={()=>finishTeamName(group.id!)} onkeydown={e=>{if(e.key==='Enter')finishTeamName(group.id!);else if(e.key==='Escape')renamingTeam=null;}}/>{:else}<button class="team-name" aria-label={`Rename ${group.name}`} title="Rename team" onclick={()=>renameTeam({id:group.id!,name:group.name})}>{group.name}<span aria-hidden="true">✎</span></button>{/if}{:else}<strong title="Each participant races independently.">Individuals</strong>{/if}<span class="team-count">{#if group.id!==null}{group.participants.length} / {TEAM_SIZE}{:else}{group.participants.length} participant{group.participants.length===1?'':'s'}{/if}</span>{#if group.id!==null&&!group.participants.length}
          <button class="source-team" disabled={!token||setup.participants.length>15} onclick={()=>target=group as Team}>＋ {opponentProvider} team</button>
        {/if}
        {#if group.pick}<small>{group.pick.event.toUpperCase()} · #{group.pick.index+1}</small>
          <button disabled={!!setup.variations&&group.participants.some(p=>p.id===setup.variations?.participantId)} onclick={()=>removeTrio(group.id!)}>Remove trio</button>
        {/if}
        {#if group.rotation}
          <button class="source-team" disabled={!token} onclick={()=>target=group as Team}><SimSymbol name="shuffle" size={16}/>{group.rotation.event.toUpperCase()} · Random each race · Edit filters</button>
          <button class="delete-team" onclick={()=>removeTrio(group.id!)}>Remove trio</button>
        {:else if group.id!==null}<button class="delete-team" aria-label={`Delete ${group.name}`} title="Remove team; keep participants as individuals" onclick={()=>setup=deleteTeam(setup,group.id!)}>Delete team</button>{/if}</div>
      <div class="participants">{#each group.participants as p (p.id)}{@const i=setup.participants.indexOf(p)}<article class="participant">
        {#if group.rotation}
          <div class="rotation-slot"><SimSymbol name="shuffle" size={21}/><strong>Random runner {group.participants.indexOf(p)+1}</strong>
            <MoodPicker bind:value={p.mood} bind:random={p.randomizeMood} allowRandom disabled={!!setup.moodOverride} disabledLabel={setup.moodOverride?.mode==='fixed'?'Fixed':'Random'}/>
            {#if !setup.shuffleGates}<label>Gate<select value={p.gate} onchange={e=>changeGate(i,Number(e.currentTarget.value))}>{#each setup.participants as _,j}<option value={j+1}>{j+1}</option>{/each}</select></label>{/if}
          </div>
        {:else}
        <div class="participant-head"><UmaPortrait uma={p.uma} size={36}/><button class="participant-name" onclick={()=>edit(i,p.uma)}><strong>{p.uma.name}</strong><small>{p.uma.skills.length} skills · {totalSkillCost(p.uma.skills).total} SP</small></button><button class="remove-participant" aria-label={`Remove participant ${i+1}`} onclick={()=>removeSlot(i)}>×</button></div>
        <div class="participant-build"><div class="mini-stats">{#each Object.entries(p.uma.stats) as [key,value]}<span style={`--stat:${statColors[key as keyof typeof statColors]}`} title={key}>{value??'—'}</span>{/each}</div><div class="aptitude-readouts">{#each [['surface','Surface'],['distance','Distance'],['strategyAptitude','Style']] as [key,label]}<div aria-label={`${label}: ${p[key as 'surface'|'distance'|'strategyAptitude']}`}><span>{label}</span><GameIcon name={`rank-${p[key as 'surface'|'distance'|'strategyAptitude']}`} size={21}/></div>{/each}</div></div>
        <div class="participant-settings"><RaceIconPicker kind="strategy" label="Strategy" value={p.strategy} onChange={strategy=>{editedTeam(p.team);p.strategy=Number(strategy);setup=setup;}}/><MoodPicker bind:value={p.mood} bind:random={p.randomizeMood} allowRandom disabled={!!setup.moodOverride} disabledLabel={setup.moodOverride?.mode==='fixed'?'Fixed':'Random'}/><label>Gate{#if setup.shuffleGates}<span class="random-gate"><SimSymbol name="shuffle" size={15}/>Random</span>{:else}<select value={p.gate} onchange={e=>changeGate(i,Number(e.currentTarget.value))}>{#each setup.participants as _,j}<option value={j+1}>{j+1}</option>{/each}</select>{/if}</label></div>
        <div class="participant-footer"><div class="participant-meta"><label>Team<select aria-label={`Slot ${i+1} team`} value={p.team??'solo'} onchange={e=>{
          const next=e.currentTarget.value==='solo'?null:Number(e.currentTarget.value);
          if(next!==null&&full.has(next))return;
          editedTeam(p.team);p.team=next;editedTeam(next);setup=setup;
        }}><option value="solo">No team</option>{#each teams.filter(t=>!t.rotation) as team}<option value={team.id} disabled={team.id!==p.team&&full.has(team.id)}>{team.name}{team.id!==p.team&&full.has(team.id)?' · Full':''}</option>{/each}</select></label></div><div class="toolbar"><button onclick={()=>edit(i,p.uma)}>Edit build</button><button disabled={setup.participants.length>=18||(p.team!==null&&full.has(p.team))} onclick={()=>{editedTeam(p.team);const copy=structuredClone(p);copy.id=uid();copy.gate=copy.popularity=setup.participants.length+1;setup.participants=[...setup.participants,copy];}}>Duplicate</button></div></div>
        {/if}
      </article>{/each}
      {#if !group.rotation&&setup.participants.length<18&&(group.id===null||!full.has(group.id))}<button class="empty-slot" onclick={()=>startTeamParticipant(group.id)}><span>＋</span><strong>Add participant</strong></button>{/if}</div></section>{/each}</div><button class="add-team" disabled={teams.length>=18} onclick={newTeam}>＋ Create team</button></section>
      <section class="panel sim-section run-controls">
        <h2 class="run-heading">Simulate Races</h2>
        <div class="race-count"><div class="race-slider"><div class="race-presets" role="group" aria-label="Race count presets">{#each [1,25,50,100,250,500,1000] as count}<button class:chosen={setup.count===count} aria-label={`${count} races`} aria-pressed={setup.count===count} onclick={()=>setup.count=count}>{count.toLocaleString()}</button>{/each}</div><input aria-label="Race count slider" type="range" min="1" max="1000" step="1" bind:value={setup.count}/></div><label for="race-count">Races{setup.variations?' per build':''}<input id="race-count" aria-label="Races" type="number" min="1" max="1000" step="1" bind:value={setup.count}/></label></div>
        <div class="seed-controls"><label>Starting seed<input type="number" min="-2147483648" max="2147483647" bind:value={setup.seed} oninput={()=>setup.keepSeed=true}/></label><button title="Pick a new starting seed" onclick={()=>{setup.seed=randomSeed();setup.keepSeed=true;}}><SimSymbol name="shuffle" size={17}/> Randomize seed</button><label class="check shuffle-seed" title="Generate a new starting seed each time you click Run races. Each race in a batch uses a distinct seed; turn this off to repeat the same sequence."><input type="checkbox" checked={!setup.keepSeed} onchange={e=>setup.keepSeed=!e.currentTarget.checked}/> Shuffle seed</label></div>
        <div class="toolbar run-action"><button class="primary run-button" disabled={busy||active||oversized||!setup.participants.length||!token||!Number.isInteger(setup.count)||setup.count<1||totalRuns>1000} onclick={run}><SimSymbol name={multiRun?'batch':'race'} size={22}/>{busy?'Starting…':totalRuns===1?'Run race':'Run '+totalRuns.toLocaleString()+' races'}</button></div>

      </section>
    {/if}
    {#if visibleHistory.length}<details class="sim-history"><summary>Simulation history · {visibleHistory.length}</summary><div class="history-list">{#each visibleHistory as h}<button onclick={()=>historyJob(h.id)}><strong>{(h as any).name??'Simulation'}</strong><small>{new Date(h.createdAt).toLocaleString()}</small><span>{h.completed}/{h.total} · {h.phase}</span></button>{/each}</div></details>{/if}
  {/if}
</div>
{#if target&&token}<SimulatorTeams {reference} {token} courseId={setup.courseId} {target} close={()=>target=null} choose={chooseTeam}/>{/if}
{#if actionNotice}<div class="added-toast" role="status" aria-atomic="true"><span class="added-check" aria-hidden="true">✓</span><span>{actionNotice}</span><button aria-label="Dismiss notification" onclick={()=>{actionNotice='';clearTimeout(actionTimer);}}>×</button></div>{:else if addedRacer&&mode==='umas'}<div class="added-toast" role="status" aria-atomic="true"><span class="added-check" aria-hidden="true">✓</span><span>Uma added to race as <strong>{racerOrdinal(addedRacer)} racer</strong></span><button aria-label="Dismiss Uma added message" onclick={dismissAdded}>×</button></div>{/if}
<UmaScreenshotImport bind:this={screenshotImporter} {reference} visible={screenshotImport} onClose={()=>screenshotImport=false} onImport={uma=>{screenshotImport=false;edit(null,uma);screenshotImportId=uma.id;}}/>
{#if editing}<UmaEditor participantMode={mode==='umas'?undefined:editingSlot===null?'add':'edit'} value={editing} {outfitDefaults} {reference} {library} onApply={apply} onDraft={checkpointEditor} onSave={saveUma} onTemplate={saveTemplate} onClose={()=>editing=null} applyLabel={mode==='umas'?'Save & close':'Use build'}/>{/if}
{#if saveSetupAs}<SaveAsDialog kind="Setup" current={setup} records={library.setups} onSave={saveSetup} onClose={()=>saveSetupAs=false}/>{/if}
<style>
  .participant-build{display:grid;grid-template-columns:minmax(0,1.28fr) minmax(120px,1fr);gap:10px;align-items:center}.aptitude-readouts{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}.aptitude-readouts>div{display:flex;flex-direction:column;gap:3px;align-items:center}.aptitude-readouts>div>span{font-size:10px;color:var(--muted)}.participant-footer{display:flex;gap:14px;align-items:end;flex-wrap:wrap}.participant-footer .participant-meta{flex:1;min-width:105px}.participant-footer .toolbar{gap:6px}.participant-footer .toolbar button{font-size:11px;padding:8px 10px;white-space:nowrap}.participant-head .remove-participant{padding:3px 8px;min-height:28px}.participant .mini-stats{font-size:13px;gap:6px}@media(max-width:480px){.participant-build{grid-template-columns:1fr}.aptitude-readouts>div{flex-direction:row;justify-content:center}.participant-footer .participant-meta{min-width:150px}}

  .team-bands{display:grid;gap:18px}.team-band{border:1px solid var(--border);border-left:4px solid var(--team-color);border-radius:10px;overflow:visible;background:var(--panel)}.team-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:6px 12px;min-height:42px;background:color-mix(in srgb,var(--team-color) 8%,var(--panel));border-bottom:1px solid var(--border)}.team-name,.team-name-input{font-size:14px;font-weight:650;line-height:20px;max-width:min(340px,65vw);padding:3px 8px;border:1px solid transparent;background:transparent;color:var(--team-color);border-radius:5px}.team-name{display:flex;align-items:center;gap:10px;text-align:left;overflow-wrap:anywhere}.team-name:hover{background:color-mix(in srgb,var(--team-color) 12%,transparent);border-color:color-mix(in srgb,var(--team-color) 40%,transparent)}.team-name span{font-size:12px;opacity:.55}.team-name-input{width:220px;border-color:var(--team-color)}.team-head>strong{font-size:14px;color:var(--team-color);padding:3px 8px}.team-count{margin-right:auto;color:var(--muted);font-size:11px}.delete-team{font-size:11px;padding:4px 8px}.team-band .participants{padding:16px}.team-band .empty-slot{min-height:120px}.team-band .empty-slot>span{font-size:22px}.participant-meta{display:flex;align-items:end;gap:14px;justify-content:space-between}.participant-meta label{flex:1}.add-team{justify-self:stretch;display:flex;align-items:center;justify-content:center;min-height:46px;font-size:14px;font-weight:650;color:var(--accent-text);background:var(--accent-soft);border:1px solid var(--accent);border-radius:8px}.add-team:hover{background:color-mix(in srgb,var(--accent) 22%,var(--panel))}

  .participant-head{gap:12px}.participant-head>button:last-child{flex-shrink:0}
  .added-toast{position:fixed;right:24px;bottom:24px;z-index:300;display:flex;align-items:center;gap:12px;max-width:calc(100vw - 48px);padding:13px 15px;border:1px solid color-mix(in srgb,var(--accent) 45%,var(--border));border-radius:10px;background:var(--panel-raised);box-shadow:0 6px 24px #0005;color:var(--text);font-size:13px}.added-check{color:#a6dbad;font-size:20px}.added-toast button{border:0;background:transparent;color:var(--muted);padding:2px 5px;font-size:20px;line-height:1}
 .preset-toolbar{align-items:flex-start;flex-wrap:wrap}.preset-toolbar>select{width:230px;height:36px;font-size:12px;padding:8px}.participant:focus-within{z-index:40}

  .sim-workspace{padding:28px;display:grid;gap:22px;max-width:1700px;width:100%;margin:0 auto}.sim-workspace[hidden]{display:none}.sim-title{display:flex;justify-content:space-between;align-items:center;gap:20px}h1{margin:6px 0;font-size:32px}h2{margin:0;font-size:18px}h2 small{font-size:13px;color:var(--muted);font-weight:400}.sim-section{overflow:visible;padding:22px;display:grid;gap:20px}.section-head{display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap}.section-head .toolbar{flex-wrap:wrap}label{display:flex;flex-direction:column;gap:6px;color:var(--muted);font-size:12px}.check{flex-direction:row;align-items:center;white-space:nowrap;gap:7px;color:var(--text)}input,select{min-width:0;padding:9px;border:1px solid var(--border);border-radius:6px;background:var(--bg);color:var(--text);font:inherit}input[type=checkbox]{accent-color:var(--accent)}.condition-presets summary,.sim-history summary{cursor:pointer;font-size:12px;color:var(--muted)}.condition-presets .toolbar{margin-top:14px;flex-wrap:wrap}.participants{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,max(304px,30%)),1fr));gap:14px}.participant{container-type:inline-size;position:relative;min-width:0;background:var(--bg);padding:12px;border:1px solid var(--border);border-radius:10px;display:grid;gap:10px}.participant-head{display:flex;justify-content:space-between;align-items:center;min-width:0}.participant-name{background:transparent;border:0;padding:0;text-align:left;min-width:0}.participant-name strong{display:block;font-size:15px;overflow:hidden;text-overflow:ellipsis}.participant-name small{font-size:10px;color:var(--muted);display:block;margin-top:3px}.mini-stats{display:grid;grid-template-columns:repeat(5,1fr);gap:5px;font-variant-numeric:tabular-nums;text-align:center;font-size:15px}.mini-stats span{border-bottom:2px solid var(--stat);padding-bottom:5px}.participant-settings{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}.participant-settings select{width:100%;padding:7px 4px}.participant .toolbar button{flex:1;font-size:12px}.empty-slot{min-height:300px;border:1px dashed var(--border);background:transparent;display:flex;flex-direction:column;justify-content:center;align-items:center;gap:12px;border-radius:10px}.empty-slot>span{font-size:28px;color:var(--accent-text)}.run-controls{grid-template-columns:1fr auto;align-items:end}.seed-controls{display:flex;align-items:end;gap:12px;flex-wrap:wrap}.seed-controls .check{height:38px}.run-controls .toolbar{align-items:end}.run-button{height:39px;min-width:130px}.sim-tabs{display:flex;gap:8px;align-items:center;border-bottom:1px solid var(--border);padding-bottom:12px}.sim-tabs button{border:0;background:transparent}.sim-tabs button.active{background:var(--accent-soft);color:var(--accent-text)}.sim-tabs span{margin-left:auto;font-size:12px}.job-progress{display:flex;flex-wrap:wrap;gap:12px;align-items:center;font-size:12px}.job-progress progress{flex:1;accent-color:var(--accent)}.job-progress p{width:100%;color:#efaa83}.sim-actions{display:flex;gap:8px}.participant-name{flex:1;display:flex;flex-direction:column;align-items:flex-start;gap:2px}.participant-name strong{white-space:normal;overflow-wrap:anywhere}.history-list{margin-top:14px;display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:8px}.history-list button{display:grid;gap:6px;text-align:left}.history-list small,.history-list span{color:var(--muted);font-size:11px}.import-warnings{border:1px solid #af8854;border-radius:8px;padding:14px;font-size:12px;color:#d9b478}.import-warnings summary{cursor:pointer}.import-warnings p{margin:6px 0}@media(max-width:1100px){.sim-workspace{padding:18px}.run-controls{grid-template-columns:1fr}.sim-title{align-items:flex-start}.sim-title .toolbar{flex-wrap:wrap}}

  .preset-toolbar{align-items:flex-start}
  .participant-heading h2{display:flex;align-items:baseline;gap:12px;font-size:24px}
  .participant-heading small{font-size:18px;font-weight:600;font-variant-numeric:tabular-nums}
  .shared-controls,.race-toggle,.fixed-mood label{display:flex;align-items:center;gap:9px}
  .shared-controls{flex-wrap:wrap}
  .race-toggle,.fixed-mood label{flex-direction:row;color:var(--text);font-size:13px;white-space:nowrap;cursor:pointer}
  .race-toggle{min-height:44px;padding:4px 12px;background:var(--bg);border:1px solid var(--border);border-radius:9px}
  .race-toggle:has(:checked){background:var(--accent-soft);border-color:color-mix(in srgb,var(--accent) 42%,var(--border))}
  .race-toggle input{width:16px;height:16px;margin:0;cursor:pointer}
  .fixed-mood{padding-right:5px;cursor:default}
  .fixed-mood :global(.mood-picker){width:96px}
  .shared-controls>button{min-height:44px;font-size:13px}
  @media(max-width:720px){.shared-controls{width:100%}.race-toggle{flex:auto}.fixed-mood{justify-content:space-between}}
  .random-gate{display:flex;align-items:center;gap:6px;min-height:33px;padding:6px;color:var(--muted);background:var(--panel);opacity:.6;border:1px solid var(--border);border-radius:6px;font-size:11px}.run-controls{--run-color:var(--accent);border-top:3px solid var(--run-color)}.run-heading{grid-column:1/-1}.race-count{grid-column:1/-1;display:flex;align-items:end;gap:18px;max-width:650px;width:100%}.race-slider{flex:1;min-width:0;display:grid;gap:10px}.race-presets{display:flex;justify-content:space-between;gap:3px}.race-presets button{padding:5px 6px;font-size:12px;background:transparent;border-color:transparent;font-variant-numeric:tabular-nums}.race-presets button.chosen{background:var(--accent-soft);border-color:var(--accent);color:var(--accent-text)}.race-count label{color:var(--text);font-weight:600}.race-count input[type=range]{width:100%;min-width:0;accent-color:var(--accent);padding:0;margin:0;height:20px}.race-count input[type=number]{width:90px}.run-button{display:flex;gap:10px;align-items:center;justify-content:center;background:var(--run-color);color:#15191c;border-color:var(--run-color);height:43px}.seed-controls>button{display:flex;gap:6px;align-items:center}.run-action{justify-content:flex-end}

  .source-team,.rotation-slot{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
  .source-team{color:var(--accent-text);background:var(--accent-soft);font-size:13px}
  .rotation-slot strong{margin-right:auto}
  .race-presets{flex-wrap:wrap}
  @container (max-width:310px){
    .participant .mini-stats{font-size:12px;gap:3px}
    .participant-build,.participant-footer{gap:8px}
    .participant-settings{gap:6px}
  }
  @media(max-width:600px){.race-count{flex-wrap:wrap}.race-slider{flex-basis:100%}}
</style>
