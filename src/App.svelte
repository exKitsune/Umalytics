<script lang="ts">
  import BinRetention from './components/BinRetention.svelte';
  import RaceRecycleBin from './components/RaceRecycleBin.svelte';
  import LibraryIcon from './components/LibraryIcon.svelte';
  import {browserBinRetention,desktopEntry,recycleRace,restoreRace,type BinDays,type DesktopSummary} from './recycle-bin';
  import {newestLibraryFirst,raceIdentityColor} from './library';
  import SimulatorWorkspace from './components/SimulatorWorkspace.svelte';
  import {fromRace,type Setup,type UmaBuild,type Library as UmaLibraryData} from './sandbox/model';
  import {withOwnUnique} from './sandbox/editor';
  import SaveAsDialog from './components/SaveAsDialog.svelte';
  import RunnerSaveMenu from './components/RunnerSaveMenu.svelte';
  let savingRunner:UmaBuild|null=null;
  let runnerMenu:{x:number;y:number;id:string}|null=null;
  function openRunnerMenu(event:MouseEvent,id:string){event.preventDefault();runnerMenu={x:event.clientX,y:event.clientY,id};}
  function saveDashboardRunner(id:string){
    runnerMenu=null;
    const source=recordedRace??race,refs=simulatorReference??reference,r=source?.runners.find(r=>r.id===id);
    if(!source||!refs||!r)return;
    savingRunner=withOwnUnique(fromRace({...source,runners:[r]},refs).setup.participants[0].uma,refs);
  }
  async function saveDashboardBuild(name:string,id:string){
    if(!savingRunner)return;
    await api<UmaLibraryData>('simulator/library',{collection:'umas',record:{...savingRunner,name,id}},health?.csrfToken);
    await simulatorWorkspace?.refreshLibrary();message=`${name} saved to Dorm.`;
  }
  import {parseRoute,routeHash,type WorkspaceRoute} from './sandbox/navigation';
  import {clearBrowserLibrary} from './library';
  import {clearBrowserAnalysis} from './analysis/store';
  import {readWorkspaceSession,checkpointWorkspace,flushWorkspaceSession,discardWorkspaceSession} from './sandbox/session';
  import {loadSimulationDashboard} from './sandbox/dashboard';
  import {catalogReference,installCatalog,catalogRevision,type CatalogSnapshot} from './data/catalog';
  import {tick} from 'svelte';
  const restoredWorkspace=readWorkspaceSession();
  const initialRoute=location.hash.length>1?parseRoute(location.hash):restoredWorkspace.route??parseRoute('');
  if(location.hash.length<=1&&restoredWorkspace.route)history.replaceState({umalytics:true},'',routeHash(initialRoute));
  let workspaceMode:WorkspaceRoute['kind']=initialRoute.kind;
  let simulatorInput:{setup:Setup;warnings:string[]}|null=null;
  let simulatorWorkspace:{navigateTo:(view:'setup'|'results',jobId?:string)=>Promise<void>;cancelNavigation:()=>void;refreshLibrary:()=>Promise<void>}|null=null;
  let simulatorLocation:{view:'setup'|'results';jobId?:string}={view:restoredWorkspace.simulator?.view??'setup',jobId:restoredWorkspace.simulator?.jobId},lastCapturedId=restoredWorkspace.lastCapturedId??'';
  let navigationRequest=0,restoringRoute=false,simulationLoading=false,catalogVersion=catalogRevision,catalogChecking=false,catalogLoaded=false;
  let engineSkillIds:Set<string>|undefined;
  $: simulatorReference=reference?catalogReference(reference,catalogVersion,engineSkillIds):null;
  function writeRoute(route:WorkspaceRoute,replace=false){checkpointWorkspace({route});const hash=routeHash(route);if(location.hash===hash)return;window.history[replace?'replaceState':'pushState']({umalytics:true},'',hash);}
  function simulatorNavigated(view:'setup'|'results',jobId?:string){simulatorLocation={view,jobId};if(workspaceMode==='simulator'&&!restoringRoute)writeRoute({kind:'simulator',...simulatorLocation});}
  async function refreshCatalog(){
    if(dataDeleted)return;
    if(catalogChecking)return;catalogChecking=true;
    try{const status=await api<{revision:string|null}>('catalog?status=1');if(status.revision&&(!catalogLoaded||status.revision!==catalogRevision)){const response=await fetch('/api/catalog',{signal:AbortSignal.timeout(5000)});if(response.ok){const changed=installCatalog(await response.json() as CatalogSnapshot);catalogLoaded=changed||catalogLoaded;if(changed){const capabilities=await api<{available:boolean;skillIds:string[]}>('simulator/capabilities');if(capabilities.available)engineSkillIds=new Set(capabilities.skillIds);}}}catalogVersion=catalogRevision+':'+new Date().toISOString().slice(0,10);}
    catch{/* Use bundled/last-good catalog offline. */}finally{catalogChecking=false;}
  }
  async function navigate(route:WorkspaceRoute,record=true){
    checkpointWorkspace({route});
    const request=++navigationRequest;simulatorWorkspace?.cancelNavigation();playing=false;skillDetail=null;restoringRoute=true;simulationLoading=false;error='';
    if(record)writeRoute(route);
    try{
      workspaceMode=route.kind;
      if(route.kind==='simulation'){
        if(race?.sandbox?.jobId===route.jobId&&race.sandbox.runIndex===route.index)return;
        clearRace();simulationLoading=true;
        const {value,refs}=await loadSimulationDashboard(route.jobId,route.index);
        if(request===navigationRequest)openSimulated(value,refs,false);
      }else if(route.kind==='simulator'){
        simulatorLocation={view:route.view,jobId:route.jobId};await tick();
        await simulatorWorkspace?.navigateTo(route.view,route.jobId);
      }else if(route.kind==='races'){
        const entry=library.find(e=>e.id===(route.id??lastCapturedId))??(!route.id?library[0]:undefined);
        if(entry)await selectEntry(entry,false,false);else if(race?.sandbox)clearRace();
      }
    }catch(e){if(request===navigationRequest)error=String(e);}finally{if(request===navigationRequest){restoringRoute=false;simulationLoading=false;}}
  }
  function switchWorkspace(mode:'races'|'simulator'|'umas'|'advisor'){void navigate(mode==='simulator'?{kind:mode,...simulatorLocation}:mode==='races'?{kind:mode,...(lastCapturedId?{id:lastCapturedId}:{})}:{kind:mode});}
  async function loadSimulator(){if(!reference||!race)return;const draft=fromRace(recordedRace??race,reference),id=library.find(entry=>entry.id===activeId)?.remoteId??activeId;try{simulatorInput=race.sandbox?draft:await api<typeof draft>('simulator/from-race',{raceId:id,draft:draft.setup,warnings:draft.warnings},health?.csrfToken);simulatorLocation={view:'setup'};switchWorkspace('simulator');}catch(e){error=String(e);}}
  function openSimulated(value:PreparedRace,refs:ReferenceData,record=true){++selectionRequest;openingId='';activeId=value.race.id;race=value.race;recordedRace=null;reference=refs;analysis=value.analysis;historical=null;analysisGate=null;runnerSelectionTouched=false;time=0;selectDefaultRunner(race);playing=false;skillDetail=null;analysisState={...analysisState,busy:false};workspaceMode='simulation';if(record&&race.sandbox)writeRoute({kind:'simulation',jobId:race.sandbox.jobId,index:race.sandbox.runIndex});}
  import { onMount } from 'svelte';
  import {collectorStatus} from './collector-status';
  import {formatRaceTime} from './data/race-time';
  import { importRace, parseRaceJson, sampleAt } from './data';
  import type { Race } from './data/types';
  import { loadReferenceData, loadInstalledRaceLookup, getCourse, runnerName, runnerOutfit, skillName, type ReferenceData } from './data/reference';
  import { buildUmalatorExport, jsonDownloadName, umaDownloadName } from './data/umalator';
  import { categories, captureFacet, facetInfo, libraryFacets, runnerColors, saveRace, savedRaces, createLibraryCaptionHydrator, type LibraryEntry } from './library';
  import { api, saveDesktopExport, revealDesktop, defaultSettings, type Health, type CollectionSettings, type CertificateStatus, type Preferences } from './api';
  import { browserPreferences, migrateBrowserStorage, saveDesktopRace, raceSourceForExport, THEME_KEY } from './desktop-storage';
  import AnalysisDetails from './components/AnalysisDetails.svelte';
  import AppUpdates from './components/AppUpdates.svelte';
  import CollectorUpdatePrompt from './components/CollectorUpdatePrompt.svelte';
  import { rankSamples, runnerGap } from './view-model';
  import RaceTrack from './components/RaceTrack.svelte';
  import RaceConditions from './components/RaceConditions.svelte';
  import Telemetry from './components/Telemetry.svelte';
  import CurveReplay from './components/CurveReplay.svelte';
  import ReplaySeek from './components/ReplaySeek.svelte';
  import RunnerPanel from './components/RunnerPanel.svelte';
  import FieldStats from './components/FieldStats.svelte';
  import CareerSplits from './components/CareerSplits.svelte';
  import {installedCareer} from './data/installed-master';
  import RaceTeams from './components/RaceTeams.svelte';
  import SkillMatrix from './components/SkillMatrix.svelte';
  import SkillDetails from './components/SkillDetails.svelte';
  import AnalysisFaq from './components/AnalysisFaq.svelte';
  import { FONT_SCALE_KEY, MIN_FONT_SCALE, MAX_FONT_SCALE, normalizeFontScale } from './typography';
  let faqOpen=false;
  import type { RaceAnalysis } from './data/analytics';
  import { AnalysisClient, type AnalysisState } from './analysis/client';
  import { preparedFor } from './analysis/prepared';
  import {watchServiceEvents} from './analysis/service-events';
  import { AnalysisStore, defaultCachePolicy, type CacheStatus } from './analysis/store';
  import CareerAdvisor from './components/CareerAdvisor.svelte';
  import ResponseArchive from './components/ResponseArchive.svelte';
  import CacheSettings from './components/CacheSettings.svelte';
  import DeferredPanel from './components/DeferredPanel.svelte';
  import AnalysisSkeleton from './components/AnalysisSkeleton.svelte';
  import { normalizeTags, withinDateRange, readRaceTags, type RaceTags } from './library-filters';
  import { courseCaption, conditionsCaption, captionInference } from './race-display';
  import { inferCourse } from './data/course-inference';
  import { sampleRecordedAt } from './data/observational-sample';
  import {analysisNotice} from './simulation/presentation';
  import {recordedDashboard} from './analysis/recorded';
  import SidebarUpdate from './components/SidebarUpdate.svelte';
  import type { AnalysisGateReportSummary } from './simulation/contracts';
  import type { PreparedRace } from './analysis/prepared';
  import { resolveCourseIdentity, withRaceLookup } from './data/course-detection';
  let skillDetail:number|null=null;
  let skillDetailRunner:string|null=null;
  function openSkill(id:number,runnerId=selected){playing=false;skillDetailRunner=runnerId;skillDetail=id;}
  const browserSettings=browserPreferences();
  let desktopSession=location.port==='4317'||'__TAURI_INTERNALS__' in window||(['127.0.0.1','localhost'].includes(location.hostname)&&new URLSearchParams(location.search).get('desktop')==='1');
  let storageReady=!desktopSession;
  let preferencesLoading=false,preferencesAttemptAt=0;
  let migrationRunning=false,migrationChecked=false;
  let migrationAttemptAt=0;
  let migrationError='';
  let reference: ReferenceData|null = null;
  let bundledRaceLookup: ReferenceData|null = null;
  let raceLookup: ReferenceData|null = null;
  let library: LibraryEntry[] = [];
  let race: Race|null = null;
  let recordedRace:Race|null=null;
  let activeId = '',openingId='';
  let pendingRemoval = '';
  let pendingCertRemoval = false;
  let deleteDataConfirm=false,dataDeleted=false;
  let downloadPromptOpen = false;
  let dropActive = false;
  let dragDepth = 0;
  const DOWNLOAD_URL = 'https://github.com/exKitsune/Umalytics/releases/latest';
  let selected = '';
  let runnerSelectionTouched=false;
  function selectRunner(id:string){selected=id;runnerSelectionTouched=true;}
  function selectDefaultRunner(value:Race){
    const saved=restoredWorkspace.race;
    if(!restoredRunner&&saved?.id===activeId&&value.runners.some(r=>r.id===saved.selected)){selected=saved.selected;runnerSelectionTouched=true;time=Math.min(saved.time,value.duration);playbackSpeed=saved.speed;restoredRunner=true;}
    if(!runnerSelectionTouched||!value.runners.some(r=>r.id===selected))selected=((value.category==='career'?value.runners.find(r=>r.isNpc===false):null)??value.runners.find(r=>r.finishOrder===1)??value.runners[0])?.id??'';
  }
  let time = 0;
  let playing = false;
  let playbackSpeed = 1;
  let restoredRunner=false;
  $: if(race&&selected)checkpointWorkspace({race:{id:activeId,selected,time,speed:playbackSpeed}});
  let sidebarCollapsed=localStorage.getItem('umalytics.library-collapsed')==='true';
  function toggleLibrary(){sidebarCollapsed=!sidebarCollapsed;localStorage.setItem('umalytics.library-collapsed',String(sidebarCollapsed));}
  let search = '';
  let filter = 'all';
  let theme = browserSettings.theme;
  let fontScale = browserSettings.fontScale;
  let health: Health|null = null;
  let healthReconnecting=false;
  let settings = defaultSettings();
  let certificate: CertificateStatus|null = null;
  let settingsOpen = false;
  let settingsCategory='collection';
  const settingsCategories=[{id:'collection',label:'Collection & Certificate'},{id:'appearance',label:'Appearance'},{id:'updates',label:'Updates'},{id:'storage',label:'Storage & cache'},{id:'diagnostics',label:'Diagnostics'},{id:'about',label:'About & uninstall'}];
  let debugChallenge='',debugPhrase='',debugReadyAt=0,debugNow=Date.now(),debugWarning=false,clearLogsConfirm=false;
  let debugAcks=[false,false,false];
  async function requestDebug(enabled:boolean){
    if(!health?.csrfToken)return;error='';
    if(!enabled){debugWarning=true;return;}
    try{const result=await api<{challenge:string;waitSeconds:number}>('debug-capture/prepare',{},health.csrfToken);clearLogsConfirm=false;debugChallenge=result.challenge;debugReadyAt=Date.now()+result.waitSeconds*1000;debugPhrase='';debugAcks=[false,false,false];debugWarning=true;}catch(e){error=String(e)}
  }
  async function stopDebug(){if(!health?.csrfToken)return;try{await api('debug-capture',{enabled:false},health.csrfToken);debugWarning=false;await pollHealth();}catch(e){error=String(e)}}
  async function enableDebug(duration:'permanent'|'30m'='permanent'){if(!health?.csrfToken)return;busy=true;try{await api('debug-capture',{enabled:true,duration,challenge:debugChallenge,phrase:debugPhrase,acknowledgements:debugAcks.every(Boolean)?['secrets','all-api','private-files']:[]},health.csrfToken);debugWarning=false;await pollHealth();}catch(e){error=String(e)}finally{busy=false}}
  async function clearLogs(){if(!health?.csrfToken)return;busy=true;try{const result=await api<{deletedFiles:number}>('logs/clear',{confirm:'DELETE LOGS'},health.csrfToken);clearLogsConfirm=false;debugWarning=false;await pollHealth();tell(`Deleted ${result.deletedFiles} log files. Debug capture is off.`);}catch(e){error=String(e)}finally{busy=false}}

  let following = true;
  let message = '';
  let error = '';
  let busy = false;
  let importing = false;
  let removingId = '';
  let libraryRevision = 0;
  let input: HTMLInputElement;
  let polling = false;
  let nextOffset: number|null = null;
  let totalRemote = 0;
  let detailTab = 'skills';
  let exportDraft = '';
  let previousFocus: HTMLElement|null = null;
  let selectionRequest = 0;
  let analysis:RaceAnalysis|null=null;
  let analysisGate:AnalysisGateReportSummary|null=null;
  function analysisReason(gate:AnalysisGateReportSummary|null){
    const simulation=gate?.simulation;
    const first=(simulation?.comparison?.frames as {firstDivergence?:{field:string;t:number;frameOrder:number}})?.firstDivergence;
    if(first)return 'First difference · '+first.field+' at '+first.t.toFixed(2)+' s, gate '+first.frameOrder;
    const cause=simulation?.error?.message??gate?.error?.message;
    if(cause)return cause.slice(0,175);
    return 'Estimates may differ from the recorded race.';
  }
  let historical:PreparedRace|null=null;
  let analysisState:AnalysisState={busy:false,background:false,done:0,total:0,message:'Ready'};
  let cacheStatus:CacheStatus={policy:defaultCachePolicy(),entries:[],bytes:0};
  let raceTags:RaceTags=readRaceTags(),tagDraft='',tagFilter='',dateFrom='',dateTo='';
  let referenceReady=false,historyLoading=false,historyLoaded=false,disposed=false;
  const analysisClient=new AnalysisClient(new AnalysisStore(()=>desktopSession,()=>health?.csrfToken),{
    token:()=>health?.csrfToken,
    gate:(value,id)=>{if(activeId===id)analysisGate=value;},
    recorded:id=>{if(activeId===id){analysis=null;historical=null;race=recordedRace;}},
    historical:(value,id)=>{if(activeId===id)historical=value;},
    reference:value=>{if(!race?.sandbox)reference=withRaceLookup(value,raceLookup);},
    parsed:(value,id)=>{if(activeId!==id)return;race=value;recordedRace=value;selectDefaultRunner(value);},
    base:(value,result,id)=>{if(activeId!==id)return;race=value;analysis=result;},
    ready:(value,id)=>{if(activeId!==id)return;race=value.race;analysis=value.analysis;selectDefaultRunner(race);},
    state:value=>analysisState=value,cache:value=>cacheStatus=value,error:value=>error=value,
  });
  $: analysisClient.useService(health?.analysisService===true);
  $: analysisClient.setLibrary(library,{});
  $: if(race&&!analysis&&!analysisState.busy){const value=recordedDashboard(race);race=value.race;analysis=value.analysis;}
  $: analysisClient.setPaused(playing);
  $: selectedReady=!!analysis&&!!preparedFor(analysis)?.runners[selected];
  $: allTags=[...new Set(Object.values(raceTags).flat())].sort((a,b)=>a.localeCompare(b));
  $: tagDraft=(raceTags[activeId]??[]).join(', ');
  $: if(settingsOpen)void analysisClient.refresh().catch(e=>error=String(e));
  const hydrateCaptions=createLibraryCaptionHydrator((id,caption)=>{
    const old=library.find(e=>e.id===id);if(!old||old.race)return;
    if(old.courseId===caption.courseId&&old.distance===caption.distance&&old.courseInference===caption.courseInference&&old.courseIdentity?.source===caption.courseIdentity?.source)return;
    library=library.map(e=>e.id===id?{...e,...caption}:e);
  });
  $: collecting = !healthReconnecting && health?.proxy?.state==='running' && settings.collectionEnabled && certificate?.trusted;
  $: gameConnected=!healthReconnecting&&health?.proxy?.gameConnected===true;
  $: setupSettled=totalRemote>0||library.some(e=>!e.synthetic&&(!!e.remoteId||e.id.startsWith('capture-')));
  $: setupAttention=desktopSession&&!setupSettled;
  $: collectorLabel=collectorStatus(health,desktopSession,healthReconnecting,settings,certificate);
  function modalFocus(node:HTMLElement) {
    previousFocus=document.activeElement as HTMLElement;node.focus();
    const handler=(e:KeyboardEvent)=>{if(e.key==='Escape'){closeSettings();return;}if(e.key!=='Tab')return;const elements=Array.from(node.querySelectorAll<HTMLElement>('button:not(:disabled),a[href],input:not(:disabled),select:not(:disabled),[tabindex="0"]'));const first=elements[0],last=elements.at(-1);if(e.shiftKey&&(document.activeElement===first||document.activeElement===node)){e.preventDefault();last?.focus()}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus()}};
    node.addEventListener('keydown',handler);return {destroy(){node.removeEventListener('keydown',handler);previousFocus?.focus()}};
  }
  $: document.documentElement.dataset.theme = theme;
  $: document.documentElement.style.setProperty('--font-scale',String(fontScale/100));
  $: orderedLibrary = newestLibraryFirst(library);
  $: visible = orderedLibrary.filter(entry => (filter==='all'||captureFacet(entry)===filter) && withinDateRange(entry.race?.racedAt??entry.racedAt??entry.receivedAt,dateFrom,dateTo) && (!tagFilter||(raceTags[entry.id]??[]).includes(tagFilter)) && search.toLowerCase().trim().split(/\s+/).every(term=>`${courseCaption(entry.race??entry,reference)} ${conditionsCaption(entry.race??entry)} ${facetInfo(captureFacet(entry)).label} ${(raceTags[entry.id]??[]).join(' ')}`.toLowerCase().includes(term)));
  $: identityRace = race ? resolveCourseIdentity(race,reference) : null;
  $: inferredCourse = analysis && analysis.source!=='simulation' && analysis.source!=='recorded' && identityRace ? inferCourse(identityRace,reference) : null;
  $: candidateCourse = getCourse(reference,identityRace?.courseId??inferredCourse?.courseId??null);
  $: course = candidateCourse && race?.distance && candidateCourse.distance!==race.distance ? null : candidateCourse;
  $: analysisRace = race;
  $: samples = analysisRace ? (analysis ? sampleAt(analysisRace,time,reference) : sampleRecordedAt(analysisRace,time)) : [];
  $: ranks = race ? rankSamples(race,samples,time) : new Map<string,number>();
  $: runner = race?.runners.find(r=>r.id===selected) ?? null;
  $: selectedSample = samples.find(s=>s.runnerId===selected);
  $: selectedGap = analysisRace ? runnerGap(analysisRace,samples,selected) : null;
  $: selectedEvents = race?.events.filter(e=>e.runnerId===selected) ?? [];
  $: uma = analysis && runner && analysisRace ? buildUmalatorExport(runner,analysisRace,reference) : null;
  const fmt = (n:number|null|undefined, decimals=0) => n==null?'—':n.toFixed(decimals);
  const date = formatRaceTime;
  const tell = (text:string) => {undoRemoval=null;message=text;error='';};
  function merge(entries:LibraryEntry[]) {const byId=new Map(library.map(e=>[e.id,e]));for(const e of entries)byId.set(e.id,e);library=[...byId.values()];}
  function setRace(value:Race,id:string) {const entry=library.find(e=>e.id===id)??{id,title:value.title,receivedAt:value.capturedAt??new Date().toISOString(),race:value};if(!library.some(e=>e.id===id)&&id==='demo')merge([entry]);void selectEntry(entry);}
  function clearRace() {
    ++selectionRequest;openingId='';activeId='';race=null;recordedRace=null;analysis=null;analysisGate=null;historical=null;selected='';
    time=0;playing=false;skillDetail=null;runnerSelectionTouched=false;analysisClient.clearSelection();
  }
  let binOpen=false;
  let browserBinDays:BinDays=0;
  $: binDays=desktopSession?settings.recycleBinDays??0:browserBinDays;
  async function setBinDays(days:BinDays){
    if(desktopSession){
      if(!health?.csrfToken)throw new Error('Reconnect to the desktop library and try again.');
      settings=await api<CollectionSettings>('settings',{recycleBinDays:days},health.csrfToken);
    }else browserBinDays=await browserBinRetention(days);
  }
  async function maintainBrowserBin(){
    if(desktopSession||dataDeleted)return;
    try{browserBinDays=await browserBinRetention();}
    catch(e){error=`Recycle Bin unavailable: ${e}`;}
  }
  let undoRemoval:{key:string;selected:boolean}|null=null;
  function binSession(){return desktopSession?{csrfToken:health?.csrfToken}:null;}
  function forgetRemoval(key?:string){
    if(undoRemoval&&(!key||key===undoRemoval.key)){undoRemoval=null;message='';}
  }
  async function removeRace(entry:LibraryEntry) {
    if(importing||removingId)return;
    pendingRemoval='';removingId=entry.id;++libraryRevision;
    const wasSelected=openingId===entry.id||activeId===entry.id||activeId.startsWith(`${entry.id}:`);
    if(wasSelected)clearRace();
    try {
      if(entry.remoteId||entry.id.startsWith('local-')){
        const key=await recycleRace(entry,binSession());
        if(entry.remoteId)totalRemote=Math.max(0,totalRemote-1);
        tell('Race moved to the Recycle Bin.');
        undoRemoval={key,selected:wasSelected};
      }
      library=library.filter(item=>item.id!==entry.id&&!item.id.startsWith(`${entry.id}:`));
      analysisClient.forget(entry.id);analysisClient.setLibrary(library,{});
      if(wasSelected&&workspaceMode==='races'&&!activeId&&!openingId){
        lastCapturedId='';
        checkpointWorkspace({lastCapturedId});
        writeRoute({kind:'races'},true);
      }
    } catch(e){removingId='';if(wasSelected&&!activeId)void selectEntry(entry,true);error=String(e);}
    finally{removingId='';++libraryRevision;}
  }
  async function restoreRemoved(key:string,undo=false){
    if(importing||removingId)throw new Error('Wait for the library update to finish.');
    removingId=key;++libraryRevision;
    try{
      const entry=await restoreRace(key,binSession());
      if(entry.remoteId&&!library.some(row=>row.id===entry.id))totalRemote++;
      merge([entry]);
      void hydrateCaptions(library,reference);
      const reopen=undo&&undoRemoval?.key===key&&undoRemoval.selected;
      forgetRemoval(key);
      if(workspaceMode==='races'&&(reopen||(!openingId&&!activeId)))void selectEntry(entry);
    }finally{removingId='';++libraryRevision;}
  }
  async function undoMove(){
    if(!undoRemoval)return;
    try{await restoreRemoved(undoRemoval.key,true);}
    catch(e){error=String(e);}
  }
  async function selectEntry(entry:LibraryEntry,force=false,record=true) {
    workspaceMode='races';
    if(removingId===entry.id||(!force&&entry.id===(openingId||activeId)))return;
    lastCapturedId=entry.id;
    checkpointWorkspace({lastCapturedId});
    if(record&&!restoringRoute)writeRoute({kind:'races',id:entry.id},!location.hash);
    const request=++selectionRequest;
    error='';playing=false;skillDetail=null;openingId=entry.id;
    const activate=()=>{
      if(request!==selectionRequest)return;
      activeId=entry.id;race=entry.race??null;recordedRace=race;
      analysis=null;analysisGate=null;historical=null;selected='';runnerSelectionTouched=false;time=0;
      if(bundledRaceLookup)reference=withRaceLookup(bundledRaceLookup,raceLookup);
      analysisState={busy:true,background:false,done:0,total:0,message:'Opening race…'};
    };
    if(!referenceReady){activate();return;}
    try {
      if(bundledRaceLookup&&(!raceLookup||health?.installedRaceRevision!==raceLookup.metadata.installedGameRaceSource?.sha256)){
        const lookup=await loadInstalledRaceLookup(bundledRaceLookup);
        if(request!==selectionRequest)return;
        raceLookup=lookup;
        await analysisClient.configure(lookup);
      }
      if(request!==selectionRequest)return;
      await analysisClient.open(entry,undefined,activate);
    }catch(e){
      if(request===selectionRequest){analysisState={...analysisState,busy:false,background:false};error=String(e);}
    }finally{
      if(request===selectionRequest)openingId='';
    }
  }
  async function saveTags(){
    const tags=normalizeTags(tagDraft),next={...raceTags};if(tags.length)next[activeId]=tags;else delete next[activeId];
    try{if(desktopSession){if(!health?.csrfToken)throw new Error('Desktop settings are unavailable.');await api('preferences',{raceTags:next},health.csrfToken);}else localStorage.setItem('umalytics-race-tags',JSON.stringify(next));raceTags=next;tagDraft=tags.join(', ');}catch(e){error=String(e);}
  }
  function careerLabel(instance:number|undefined,refs:ReferenceData|null){
    if(!instance)return '';
    const key=Object.keys(refs?.metadata.racePrograms??{}).find(k=>refs?.metadata.racePrograms?.[k]===instance);
    return key?(installedCareer.programs as Record<string,{name:string}>)[key]?.name??'':'';
  }
  function sidebarCourse(entry:LibraryEntry){const caption=courseCaption(entry.race??entry,reference);return caption.replace(/\s*[·]?\s*\d[\d,]*\s*m\b/i,'').replace(/^[\s·]+|[\s·]+$/g,'');}
  function sidebarDistance(entry:LibraryEntry){const id=entry.race?.courseId??entry.courseId;return (id?reference?.courses[id]?.distance:null)??entry.race?.distance??entry.distance;}
  async function importFiles(files:FileList|File[]|null) {
    if(importing||removingId||!files||!files.length)return;
    const picked=Array.from(files).filter(file=>/\.(json|jsonl|msgpack|mpk|har)$/i.test(file.name));
    if(!picked.length){error='Drop a race JSON file.';return;}
    importing=true;++libraryRevision;error='';let count=0;
    try {if(desktopSession&&(!storageReady||!health?.csrfToken))throw new Error('Desktop library is unavailable. Your file has not been imported; try again when it reconnects.');for(const file of picked){if(file.size>64*1024*1024)throw new Error(`${file.name} exceeds 64 MB.`);const parsed=await importRace(await file.arrayBuffer(),file.name);for(const r of parsed){const entry=desktopSession?await saveDesktopRace(r,health!.csrfToken!):await saveRace(r);merge([entry]);setRace(r,entry.id);count++;}}tell(`Imported ${count} race${count===1?'':'s'}.`);}catch(e){error=String(e)}finally{importing=false;++libraryRevision;if(input)input.value='';}
  }
  function isFileDrag(e:DragEvent){return !!e.dataTransfer&&[...e.dataTransfer.types].includes('Files');}
  function onDragEnter(e:DragEvent){if(!isFileDrag(e))return;e.preventDefault();dragDepth++;dropActive=true;}
  function onDragOver(e:DragEvent){if(!isFileDrag(e))return;e.preventDefault();e.dataTransfer!.dropEffect='copy';dropActive=true;}
  function onDragLeave(e:DragEvent){if(!isFileDrag(e))return;dragDepth=Math.max(0,dragDepth-1);if(!dragDepth)dropActive=false;}
  function onDrop(e:DragEvent){e.preventDefault();dragDepth=0;dropActive=false;void importFiles(e.dataTransfer?.files??null);}
  function download(text:string,name:string) {const url=URL.createObjectURL(new Blob([text],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  async function saveJsonFile(filename:string,content:string,label:string) {
    try {if(health?.mode==='desktop'&&health.csrfToken){const saved=await saveDesktopExport(filename,content,health.csrfToken);tell(saved.revealed?`${label} saved · shown in Explorer.`: `${label} saved: ${saved.path}`);}else{download(content,filename);tell(`${label} downloaded.`);}}catch(e){error=String(e)}
  }
  async function exportRace() {
    const recorded=recordedRace??analysisRace;if(!recorded)return;
    const entry=library.find(item=>item.id===activeId);
    try{
      const content=await raceSourceForExport(entry,recorded);
      const filename=jsonDownloadName(courseCaption(recorded,reference),(recorded.capturedAt??'').replace(/[:.]/g,'-')||'race');
      await saveJsonFile(filename,content,'Race JSON');
    }catch(e){error=String(e);}
  }
  async function exportAnalysis() {
    const gate=analysisGate;
    if(!gate)return;
    try{
      const simulationDetail=gate.mode==='verified_simulation'?await analysisClient.simulatedDetails():null;
      if(analysisGate!==gate||(gate.mode==='verified_simulation'&&!simulationDetail)){error='Simulation authorization changed. Reopen this race before exporting.';return;}
      await saveJsonFile('versioned-analysis.json',JSON.stringify({schemaVersion:1,source:gate.mode==='inference_plan'?'Inferred':gate.mode==='verified_simulation'?'Simulated':'Recorded diagnostics',
        notice:analysisNotice(gate),gate:simulationDetail??gate,analysis:historical??(analysis?preparedFor(analysis):null)},null,2),'Versioned analysis');
    }catch{error='Analysis export is no longer authorized. Reopen this race.';}
  }
  async function downloadUmaJson() {
    if(!runner||!analysisRace)return;
    if(!uma?.json){error=uma?.missing.length?`Uma JSON needs ${uma.missing.join(', ')}.`:'Uma JSON is unavailable.';return;}
    await saveJsonFile(umaDownloadName(runner,analysisRace,reference),uma.json,'Uma JSON');
  }
  function openSettings(){settingsCategory='collection';exportDraft=settings.exportDirectory??'';pendingCertRemoval=false;message='';settingsOpen=true;}
  function closeSettings(){settingsOpen=false;pendingCertRemoval=false;}
  function requestAutoCollection(){if(desktopSession)openSettings();else downloadPromptOpen=true;}
  async function revealFolder(target:'data'|'exports'|'diagnostics') {
    if(!health?.csrfToken)return;
    try{const saved=await revealDesktop(target,health.csrfToken);tell(saved.revealed?'Opened in Explorer.':saved.path);}catch(e){error=String(e)}
  }
  async function saveExportFolder(path:string|null) {
    await updateSettings({exportDirectory:path});
    exportDraft=settings.exportDirectory??'';
  }
  async function prepareCertificate(){if(!health?.csrfToken)return;busy=true;try{await api('certificate/prepare',{},health.csrfToken);await refreshCertificate();}catch(e){error=String(e)}finally{busy=false}}
  async function deleteAllData(){if(!health?.csrfToken)return;busy=true;try{await api('data/delete',{confirm:'DELETE ALL DATA'},health.csrfToken);dataDeleted=true;deleteDataConfirm=false;playing=false;discardWorkspaceSession();await Promise.allSettled([clearBrowserLibrary(),clearBrowserAnalysis()]);for(const key of Object.keys(localStorage))if(key.startsWith('umalytics')||key.startsWith('umatrace'))localStorage.removeItem(key);history.replaceState(null,'',location.pathname);settingsOpen=false;}catch(e){error=String(e)}finally{busy=false}}
  async function uninstallCertificate() {if(!certificate?.sha256||!health?.csrfToken)return;busy=true;try{await api('certificate/uninstall',{sha256:certificate.sha256},health.csrfToken);pendingCertRemoval=false;await refreshCertificate();tell('Capture certificate and key removed.');}catch(e){error=String(e)}finally{busy=false}}
  async function installAvailableUpdate() {
    flushWorkspaceSession();
    const current=health;if(!current?.csrfToken)return;busy=true;
    try{health={...current,update:await api('update/install',{},current.csrfToken)};}catch(e){error=String(e)}finally{busy=false}
  }
  async function setTheme(value:'dark'|'light') {try{if(desktopSession){if(!storageReady||!health?.csrfToken)throw new Error('Desktop preferences are unavailable. Try again when it reconnects.');const result=await api<{theme:'dark'|'light'}>('preferences',{theme:value},health.csrfToken);theme=result.theme;}else{localStorage.setItem(THEME_KEY,value);theme=value;}}catch(e){error=String(e);}}
  async function saveFontScale(value=fontScale) {
    fontScale=normalizeFontScale(value);
    try {
      if(desktopSession){
        if(!storageReady||!health?.csrfToken)throw new Error('Desktop preferences are unavailable. Try again when it reconnects.');
        await api('preferences',{fontScale},health.csrfToken);
      }else localStorage.setItem(FONT_SCALE_KEY,String(fontScale));
    }catch(e){error=String(e);}
  }
  async function copy(text:string,success:string) {try{await navigator.clipboard.writeText(text);tell(success)}catch{error='Clipboard is unavailable. Use the download button instead.'}}
  async function loadPage(offset=0) {
    const revision=libraryRevision;
    const page=await api<{races:DesktopSummary[];total:number;nextOffset:number|null}>(`races?summary=1&limit=200&offset=${offset}`);
    if(disposed||importing||removingId||revision!==libraryRevision)return false;
    const entries=page.races.map(desktopEntry);
    const newest=entries[0], isNew=newest&&!library.some(e=>e.id===newest.id);
    merge(entries.map(e=>{const old=library.find(old=>old.id===e.id);return {...hydrateCaptions.cached(e,reference),...(old?.race?{race:old.race,title:old.race.title,category:old.race.category}:{})}}));totalRemote=page.total;
    void hydrateCaptions(library,reference);
    if(offset>0 || !historyLoaded) nextOffset=page.nextOffset;
    const wanted=parseRoute(location.hash),requested=wanted.kind==='races'&&wanted.id?library.find(e=>e.id===wanted.id):null;
    if(workspaceMode==='races'&&requested&&requested.id!==activeId)await selectEntry(requested,false,false);
    else if(workspaceMode==='races'&&wanted.kind==='races'&&offset===0&&newest&&((!wanted.id&&!activeId)||(following&&isNew&&!!activeId&&!playing&&!restoringRoute)))await selectEntry(newest);
    if(offset===0&&!historyLoaded&&!historyLoading)void loadHistory();
    return true;
  }
  async function loadHistory(){historyLoading=true;try{while(nextOffset!==null&&!disposed){const offset=nextOffset;if(!await loadPage(offset))return;await new Promise(resolve=>setTimeout(resolve,30));}historyLoaded=true;}catch(e){error=`History could not be loaded: ${e}`;}finally{historyLoading=false;}}
  let healthPolling=false;
  function applyDesktopPreferences(preferences:Preferences){theme=preferences.theme;fontScale=normalizeFontScale(preferences.fontScale);raceTags=preferences.raceTags??{};}
  async function importLegacyBrowserData(){
    if(migrationChecked||migrationRunning||importing||!health?.csrfToken||Date.now()-migrationAttemptAt<5000)return;
    migrationRunning=true;migrationAttemptAt=Date.now();
    try{
      const preferences=await migrateBrowserStorage(health.csrfToken);
      if(preferences&&!disposed){applyDesktopPreferences(preferences);library=library.filter(entry=>!entry.id.startsWith('local-')||entry.remoteId);await loadPage();}
      migrationChecked=true;migrationError='';
    }catch{migrationError='Older browser data could not be imported. Originals are saved; retrying shortly.';}
    finally{migrationRunning=false;}
  }
  async function prepareDesktopStorage(){
    if(!health?.csrfToken)return;
    if(!storageReady){
      if(preferencesLoading||Date.now()-preferencesAttemptAt<5000)return;
      preferencesLoading=true;preferencesAttemptAt=Date.now();
      try{const preferences=await api<Preferences>('preferences');if(disposed)return;applyDesktopPreferences(preferences);storageReady=true;migrationError='';}
      catch{migrationError='Desktop preferences are unavailable. Retrying shortly.';return;}
      finally{preferencesLoading=false;}
    }
    void importLegacyBrowserData();
  }
  let advisorRevision='',advisorOpened='',splitsFor='';
  function openFinalShop(signal:Health['advisorOpen']){
    if(settingsOpen||downloadPromptOpen||restoringRoute)return;
    if(!signal){
      if(advisorRevision&&workspaceMode==='advisor')advisorRevision='';
      return;
    }
    if(signal.career===advisorOpened){
      if(workspaceMode==='advisor')advisorRevision=signal.revision;
      return;
    }
    advisorOpened=signal.career;
    advisorRevision=signal.revision;
    if(signal.openAdvisor!==false&&workspaceMode!=='advisor')switchWorkspace('advisor');
  }
  async function pollHealth(){if(dataDeleted)return;debugNow=Date.now();if(!['localhost','127.0.0.1'].includes(location.hostname)||healthPolling)return;healthPolling=true;try{health=await api<Health>('health');healthReconnecting=false;certificate=health.certificate??null;if(health.mode==='desktop'){if(!desktopSession)storageReady=false;desktopSession=true;await prepareDesktopStorage();if(storageReady)openFinalShop(health.advisorOpen);}}catch{healthReconnecting=true;}finally{healthPolling=false;}}
  async function poll() {
    if(dataDeleted)return;
    if(!['localhost','127.0.0.1'].includes(location.hostname))return;
    if(polling)return;polling=true;
    try {await pollHealth();if(!healthReconnecting&&health?.mode==='desktop'){settings=await api<CollectionSettings>('settings');if(storageReady)await loadPage();}}catch{/* A library/settings failure does not invalidate collector health. */}finally{polling=false;}
  }
  async function updateSettings(patch:Partial<CollectionSettings>) {if(!health?.csrfToken)return;busy=true;try{const result=await api<CollectionSettings>('settings',patch,health.csrfToken);settings=result;tell('Collection settings saved.');await poll();}catch(e){error=String(e)}finally{busy=false}}
  async function refreshCertificate() {try{certificate=await api<CertificateStatus>('certificate');tell(certificate.trusted?'Certificate is trusted for your Windows user.':'Certificate is not trusted.');}catch(e){error=String(e)}}
  async function installCertificate() {if(!certificate?.sha256||!health?.csrfToken)return;busy=true;try{await api('certificate/install',{sha256:certificate.sha256},health.csrfToken);await refreshCertificate();}catch(e){error=String(e)}finally{busy=false}}
  function seek(t:number) {time=Math.max(0,Math.min(race?.duration??0,t));}
  function togglePlay(){if(!race)return;if(time>=race.duration)time=0;playing=!playing;}
  function keydown(e:KeyboardEvent){if(workspaceMode!=='races'&&workspaceMode!=='simulation')return;if(downloadPromptOpen){if(e.key==='Escape')downloadPromptOpen=false;return;}if(e.defaultPrevented||binOpen||settingsOpen||skillDetail!==null||(e.target instanceof HTMLElement&&['INPUT','SELECT','TEXTAREA','BUTTON'].includes(e.target.tagName)))return;if(e.code==='Space'){e.preventDefault();togglePlay();}else if(e.code==='ArrowRight'){seek(time+1)}else if(e.code==='ArrowLeft'){seek(time-1)}}
  function dismissPopups(event:PointerEvent){analysisClient.interacting();const node=event.target as HTMLElement|null;if(!node)return;if(pendingRemoval&&!node.closest('.race-delete'))pendingRemoval='';}
  onMount(()=>{
    const saveSession=()=>flushWorkspaceSession();
    window.addEventListener('pagehide',saveSession);
    document.addEventListener('visibilitychange',saveSession);
    let cancelled=false;
    const stopEvents=desktopSession?watchServiceEvents(event=>{
      if(event.analysis)analysisClient.notifyService();
      if(event.library&&storageReady&&!importing&&!removingId)void loadPage();
    }):()=>{};
    loadReferenceData().then(async data=>{if(!cancelled){bundledRaceLookup=data;raceLookup=await loadInstalledRaceLookup(data);if(cancelled)return;reference=raceLookup;await analysisClient.configure(raceLookup);if(cancelled)return;referenceReady=true;void refreshCatalog();void api<{available:boolean;skillIds:string[]}>('simulator/capabilities').then(v=>{if(v.available)engineSkillIds=new Set(v.skillIds);}).catch(()=>{});const pending=library.find(e=>e.id===openingId);
      if(pending)await selectEntry(pending,true,false);
      else if(initialRoute.kind!=='races'||initialRoute.id)await navigate(initialRoute,false);
      void hydrateCaptions(library,reference);}}).catch(e=>error=String(e));
    if(!desktopSession)savedRaces().then(entries=>{if(cancelled||desktopSession)return;entries=entries.map(entry=>{if(!entry.race||entry.race.distance)return entry;try{return {...entry,race:parseRaceJson(entry.race)[0]}}catch{return entry}});merge(entries);if(!race&&entries.length)selectEntry(entries.sort((a,b)=>b.receivedAt.localeCompare(a.receivedAt))[0]);}).catch(e=>error=`Local library unavailable: ${e}`);
    void maintainBrowserBin();
    const binTimer=setInterval(maintainBrowserBin,60*60*1000);
    const syncBin=()=>{if(!document.hidden)void maintainBrowserBin();};
    document.addEventListener('visibilitychange',syncBin);
    poll();const catalogTimer=setInterval(refreshCatalog,60000);const healthTimer=setInterval(pollHealth,1000);const timer=setInterval(poll,5000);let previous=performance.now(),animation=0;
    const step=(now:number)=>{if(playing&&race){time=Math.min(race.duration,time+Math.min(.15,(now-previous)/1000)*playbackSpeed);if(time>=race.duration)playing=false;}previous=now;animation=requestAnimationFrame(step)};animation=requestAnimationFrame(step);
    return()=>{clearInterval(binTimer);document.removeEventListener('visibilitychange',syncBin);
      saveSession();window.removeEventListener('pagehide',saveSession);document.removeEventListener('visibilitychange',saveSession);cancelled=true;disposed=true;stopEvents();analysisClient.dispose();clearInterval(timer);clearInterval(healthTimer);clearInterval(catalogTimer);cancelAnimationFrame(animation);hydrateCaptions.dispose()};
  });
</script>
{#if runnerMenu}<RunnerSaveMenu {...runnerMenu} onSave={()=>{if(runnerMenu)saveDashboardRunner(runnerMenu.id);}} onClose={()=>runnerMenu=null}/>{/if}
{#if savingRunner}<SaveAsDialog kind="Uma" current={savingRunner} records={[]} allowDuplicateNames onSave={saveDashboardBuild} onClose={()=>savingRunner=null}/>{/if}
<svelte:window onpopstate={()=>{void navigate(parseRoute(location.hash),false);}} onkeydown={keydown} onpointerdown={dismissPopups} onpointermove={e=>{if(e.buttons)analysisClient.interacting();}} onwheel={()=>analysisClient.interacting()} ondragenter={onDragEnter} ondragover={onDragOver} ondragleave={onDragLeave} ondrop={onDrop}/>
<input class="file-input" bind:this={input} type="file" accept=".json,.jsonl,.msgpack,.mpk,.har" multiple onchange={e=>importFiles(e.currentTarget.files)}/>
<svelte:head><title>Umalytics — {collectorLabel}</title></svelte:head>
<div class="app-shell" class:library-collapsed={sidebarCollapsed}>
  {#if dropActive}<div class="drop-overlay" aria-hidden="true"><strong>Drop race JSON</strong><span>It will be imported into this library</span></div>{/if}
  <aside class="sidebar">
    <div class="sidebar-brand"><div class="brand"><span class="brand-mark">u<span>↗</span></span>{#if !sidebarCollapsed}<div>Umalytics<small>RACE WORKSPACE</small></div>{/if}</div><button class="library-collapse" aria-label={sidebarCollapsed?'Expand race library':'Collapse race library'} title={sidebarCollapsed?'Expand race library':'Collapse race library'} aria-expanded={!sidebarCollapsed} onclick={toggleLibrary}>{sidebarCollapsed?'›':'‹'}</button></div>
    <nav class="workspace-nav" aria-label="Workspace">{#each [['races','Races','▤'],['simulator','Simulator','▷'],['umas','Umas','♙'],['advisor','Advisor','✧']] as [id,label,icon]}<button class:active={workspaceMode===id||(workspaceMode==='simulation'&&id==='simulator')} title={label} aria-label={label} onclick={()=>switchWorkspace(id as 'races'|'simulator'|'umas'|'advisor')}><span>{icon}</span>{#if !sidebarCollapsed}{label}{/if}</button>{/each}</nav>
    {#if workspaceMode==='races'}
    <button class="primary import-button" onclick={()=>input.click()} disabled={importing||!!removingId} aria-label="Import race JSON" title="Import race JSON">＋{#if !sidebarCollapsed} Import race JSON{/if}</button>
    {#if !sidebarCollapsed}
    <p class="import-hint">or drop a race JSON anywhere in this window</p>
    <div class="library-heading"><span>RACE LIBRARY</span><span>{visible.length} / {Math.max(library.length,totalRemote)}</span></div>
    <input class="search" type="search" placeholder="Search races…" aria-label="Search races" bind:value={search}/>
    <div class="filter-chips"><button class:active={filter==='all'} onclick={()=>filter='all'}>All</button>{#each libraryFacets as c}<button class:active={filter===c.id} title={c.label} onclick={()=>filter=c.id}><i style={`background:${c.color}`}></i>{c.short}</button>{/each}</div>
    <details class="library-filters"><summary>Date &amp; tags{dateFrom||dateTo||tagFilter?' · filtered':''}</summary><label>From<input type="date" aria-label="Race date from" bind:value={dateFrom} max={dateTo||undefined}/></label><label>To<input type="date" aria-label="Race date to" bind:value={dateTo} min={dateFrom||undefined}/></label><label>Tag<select aria-label="Filter by tag" bind:value={tagFilter}><option value="">All tags</option>{#each allTags as tag}<option value={tag}>{tag}</option>{/each}</select></label><button onclick={()=>{dateFrom='';dateTo='';tagFilter='';}}>Clear filters</button></details>
    {/if}
    <div class="race-list">
      {#each (sidebarCollapsed?orderedLibrary:visible) as entry (entry.id)}
        {@const category=facetInfo(captureFacet(entry))}
        {@const inference=captionInference(entry.race??entry,reference)}
        {@const manuallySelected=(entry.race?.courseIdentity??entry.courseIdentity)?.source==='manual'}
        {@const entryInferred=!manuallySelected&&((entry.race?.courseIdentity??entry.courseIdentity)?.source==='skill-conditions'||!!inference?.trackId||!!inference?.courseId)}
        {#if sidebarCollapsed}<button class="race-mini" class:chosen={(openingId||activeId)===entry.id} aria-current={activeId===entry.id?'true':undefined} aria-label={`${courseCaption(entry.race??entry,reference)} · ${date(entry.race?.racedAt??entry.racedAt??entry.receivedAt)}`} title={`${courseCaption(entry.race??entry,reference)}
${date(entry.race?.racedAt??entry.racedAt??entry.receivedAt)}`} style={`--category:${category.color};--race-color:${raceIdentityColor(entry.id)}`} onpointerenter={()=>analysisClient.preview(entry)} onpointerleave={()=>analysisClient.cancelPreview()} onfocus={()=>analysisClient.preview(entry)} onblur={()=>analysisClient.cancelPreview()} onclick={()=>selectEntry(entry)}><svg viewBox="0 0 32 20" aria-hidden="true"><rect x="2" y="3" width="28" height="14" rx="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="M22 2v16" stroke="currentColor" stroke-dasharray="2 2"/></svg><small>{entry.synthetic?'Demo':category.id==='room'?'Room':category.short}</small></button>{:else}
        <div class="race-row"><button class="race-card" class:chosen={(openingId||activeId)===entry.id} aria-current={activeId===entry.id?'true':undefined} style={`--category:${category.color};--race-color:${raceIdentityColor(entry.id)}`} onpointerenter={()=>analysisClient.preview(entry)} onpointerleave={()=>analysisClient.cancelPreview()} onfocus={()=>analysisClient.preview(entry)} onblur={()=>analysisClient.cancelPreview()} onclick={()=>selectEntry(entry)}><span class="race-card-top"><span class="category-label">{entry.synthetic?'Demo':category.short}</span><span title="Race time in your local timezone">{date(entry.race?.racedAt??entry.racedAt??entry.receivedAt)}</span></span><strong>{sidebarCourse(entry)}</strong>{#if entry.category==='career'}<small>{careerLabel(entry.raceInstanceId??entry.race?.courseIdentity?.raceInstanceId,reference)}</small>{/if}<span class="race-distance">{sidebarDistance(entry)?.toLocaleString()??'Unknown'} m</span>{#if raceTags[entry.id]?.length}<span class="race-tags">{#each raceTags[entry.id] as tag}<span>{tag}</span>{/each}</span>{/if}<small>{conditionsCaption(entry.race??entry)||'Conditions unknown'}</small>{#if entryInferred}<small title="Course identified from equipped skills.">Inferred from skills</small>{:else if manuallySelected}<small>Course selected</small>{/if}{#if entry.race}<small class="race-card-count">{entry.race.runners.length} runners</small>{/if}</button>{#if pendingRemoval===entry.id}<button class="race-delete confirm" disabled={importing||!!removingId} onclick={()=>removeRace(entry)}>{entry.id==='demo'?'Remove':'Move to bin'}</button>{:else}<button class="race-delete" disabled={importing||!!removingId} title={entry.id==='demo'?'Remove':'Move to Recycle Bin'} aria-label={`Remove ${courseCaption(entry.race??entry,reference)}`} onclick={()=>pendingRemoval=entry.id}>×</button>{/if}</div>{/if}
      {/each}
      {#if !(sidebarCollapsed ? orderedLibrary : visible).length}<div class="library-empty">Your races will appear here.<br/>Import JSON, drop a file, or enable collection.</div>{/if}
      {#if historyLoading}<small role="status">Loading history…</small>{:else if nextOffset!==null}<button class="load-more" onclick={loadHistory}>Load older races</button>{/if}
    </div>
    {:else if workspaceMode==='simulation'}<div class="simulation-sidebar"><div class="simulation-badge" title="Simulated race"><span>▷</span>{#if !sidebarCollapsed}<strong>Simulated race</strong>{/if}</div>{#if !sidebarCollapsed}<strong>{race?courseCaption(race,reference):'Opening simulation…'}</strong>{#if race?.sandbox}<small>Seed {race.sandbox.seed}</small>{/if}{/if}<button title="Back to simulation results" aria-label="Back to simulation results" onclick={()=>navigate({kind:'simulator',view:'results',jobId:race?.sandbox?.jobId??simulatorLocation.jobId})}><span aria-hidden="true">←</span>{#if !sidebarCollapsed}<span>Results</span>{/if}</button><button title="Race setup" aria-label="Back to race setup" onclick={()=>navigate({kind:'simulator',view:'setup',jobId:race?.sandbox?.jobId??simulatorLocation.jobId})}><span aria-hidden="true">⚙</span>{#if !sidebarCollapsed}<span>Race setup</span>{/if}</button></div>{:else}<div class="sim-sidebar-note"></div>{/if}
    <div class="sidebar-bottom">{#if !sidebarCollapsed}{#if workspaceMode==='races'}<label class="check"><input type="checkbox" bind:checked={following}/> Follow new races</label>{/if}
      {#if health?.update?.availableVersion}<SidebarUpdate status={health.update} disabled={!health.csrfToken||busy} onInstall={installAvailableUpdate}/>{/if}
      {/if}
      {#if workspaceMode==='races'}
        <button aria-label="Recycle Bin" title="Recycle Bin" disabled={importing||!!removingId} onclick={()=>{playing=false;binOpen=true;}}>
          <LibraryIcon name="trash" size={sidebarCollapsed?20:16}/>{#if !sidebarCollapsed}Recycle Bin{/if}
        </button>
      {/if}
      <button onclick={openSettings} aria-label="Settings" title="Settings"><span>⚙</span>{#if !sidebarCollapsed} Settings{/if}</button>
    </div>
  </aside>
  <main>
    <header class="topbar"><div><span class="breadcrumb">Workspace</span><span class="slash">/</span><strong>{workspaceMode==='advisor'?'Career advisor':workspaceMode==='simulator'?'Race simulator':workspaceMode==='umas'?'Uma library':workspaceMode==='simulation'?'Simulation analysis':'Race analysis'}</strong>{#if workspaceMode==='simulation'&&race?.sandbox}<small class="analysis-source">Simulated race · Seed {race.sandbox.seed}</small>{:else if workspaceMode==='races'&&analysisGate?.mode==='verified_simulation'}<small class="analysis-source" title={analysis?.source==='simulation'?'All supported recorded fields match.':'Analysis estimated from the recorded race.'}>Simulation matched</small>{/if}{#if (workspaceMode==='races'||workspaceMode==='simulation')&&race&&reference}<button class="load-simulator" onclick={loadSimulator}>Load race into simulator</button>{/if}</div><div class="toolbar"><button onclick={()=>faqOpen=true}>FAQ</button><span class="connection" title={health?.proxy?.gameRunning&&!gameConnected?(health.proxy.lastGameTrafficAt?'Last game traffic · '+new Date(health.proxy.lastGameTrafficAt).toLocaleString():'No game traffic observed yet. Check the Steam launch option in Settings.'):undefined}><i class="status-dot" class:live={gameConnected} class:ready={collecting&&!gameConnected}></i>{collectorLabel}</span><button class="icon-button" aria-label={`Switch to ${theme==='dark'?'light':'dark'} mode`} title="Toggle theme" onclick={()=>setTheme(theme==='dark'?'light':'dark')}>{theme==='dark'?'☀':'☾'}</button></div></header>
    {#if migrationError}<div class="notice" role="status">{migrationError}</div>{/if}
    {#if error||message}<div class="notice" class:error={!!error} role="status"><span>{error||message}</span>
      {#if undoRemoval&&!error}<button class="undo-race" disabled={importing||!!removingId} onclick={undoMove}>Undo</button>{/if}
      <button aria-label="Dismiss message" onclick={()=>{forgetRemoval();message='';error=''}}>×</button></div>{/if}
    {#if workspaceMode==='races'&&race&&analysis&&(!analysisState.busy||analysisState.background)&&analysis.source!=='simulation'}
      <div class="analysis-fallback-banner" role="status"><div>
        <strong>
          {#if analysis.source==='recorded'}Analysis unavailable · recorded data only
          {:else if analysisGate?.simulation?.status==='mismatch'}Inferred analysis · simulation did not match
          {:else}Inferred analysis · simulation unavailable{/if}
        </strong>
        <span>{analysisReason(analysisGate)}</span>
      </div><a class="button" href="https://github.com/exKitsune/Umalytics/issues" target="_blank" rel="noreferrer">Report issue ↗</a></div>
    {/if}
    {#if workspaceMode==='advisor'}
      {#if simulatorReference&&health?.csrfToken}<CareerAdvisor reference={simulatorReference} token={health.csrfToken} revision={advisorRevision}
        captureEnabled={settings.collectionEnabled}
        openCollection={()=>{openSettings();settingsCategory='collection'}}/>
      {:else}<div class="workspace">{health?.csrfToken?'Loading race data…':'Open the desktop collector to compare career purchases.'}</div>{/if}
    {/if}
    {#if simulatorReference}<SimulatorWorkspace bind:this={simulatorWorkspace} mode={workspaceMode==='simulation'||workspaceMode==='advisor'?'races':workspaceMode} reference={simulatorReference} token={health?.csrfToken} incoming={simulatorInput} onOpen={openSimulated} onMode={switchWorkspace} onNavigate={simulatorNavigated}/>{/if}
    {#if workspaceMode==='races'||workspaceMode==='simulation'}
    {#if simulationLoading}<div class="workspace"><AnalysisSkeleton message="Opening simulation…"/></div>
    {:else if activeId && analysisState.busy && !analysisState.background && !analysis}
      <div class="workspace"><AnalysisSkeleton title={courseCaption(race??library.find(e=>e.id===activeId)??{},reference)} conditions={race?.conditions??library.find(e=>e.id===activeId)?.conditions} runners={race?.runners.length??9} message={analysisState.message}/></div>
    {:else if race && analysisRace}
      <div class="workspace">
        {#if analysis?.source==='recorded'}<p class="muted">Recorded data · unavailable analysis fields are left blank.</p>{/if}
        {#if analysis}<div class="analysis-layout"><div class="analysis-main">
        <div class="race-heading"><div class="race-heading-meta"><div class="eyebrow"><i style={`background:${facetInfo(captureFacet(race)).color}`}></i>{race.sandbox?'SIMULATED RACE':race.synthetic?'SAMPLE RACE':facetInfo(captureFacet(race)).label.toUpperCase()}<span>·</span>{race.runners.length} RUNNERS<span>·</span>{race.duration.toFixed(2)} S</div><h1>{courseCaption(analysisRace,reference)}</h1><RaceConditions conditions={race.conditions}/><div class="race-datetimes">{#if analysisRace.racedAt??analysisRace.capturedAt}<span>Recorded at <time>{date(analysisRace.racedAt??analysisRace.capturedAt??'')}</time></span>{/if}{#if library.find(e=>e.id===activeId)?.receivedAt&&date(library.find(e=>e.id===activeId)?.receivedAt??'')!==date(analysisRace.racedAt??analysisRace.capturedAt??'')}<span>Saved at <time>{date(library.find(e=>e.id===activeId)?.receivedAt??'')}</time></span>{/if}</div></div><RaceTeams race={analysisRace} {reference} {selected} onSelect={selectRunner} onRunnerMenu={openRunnerMenu}/></div>{#if !race.sandbox}<form class="race-tag-editor" onsubmit={e=>{e.preventDefault();void saveTags();}}>{#if race.category==='career'}<button type="button" aria-expanded={splitsFor===race.id} onclick={()=>splitsFor=splitsFor===race?.id?'':race?.id??''}>{splitsFor===race.id?'Hide splits':'Position splits'}</button>{/if}<label for="race-tags">Tags</label><input id="race-tags" aria-label="Race tags" placeholder="Add tags, separated by commas" bind:value={tagDraft}/><button type="submit">Save tags</button><button type="button" class="export-race" onclick={exportRace}>Export race JSON</button></form>{#if race.category==='career'&&splitsFor===race.id}<CareerSplits race={recordedRace??race} {reference} {selected} {time} {seek} title={careerLabel(race.courseIdentity?.raceInstanceId??library.find(e=>e.id===activeId)?.raceInstanceId,reference)}/>{/if}{/if}
        <FieldStats race={analysisRace} {reference} {analysis} {selected} compact onSelect={selectRunner} onSave={saveDashboardRunner} onRunnerMenu={openRunnerMenu}/>
        <div class="primary-replay">
          <CurveReplay race={analysisRace} {course} {reference} {selected} {time} {analysis} {fontScale} onSelect={selectRunner} onSeek={seek}>
            <div slot="minimap" aria-label="Course minimap"><RaceTrack race={analysisRace} {samples} {course} {reference} {selected} compact onSelect={selectRunner}/></div>
            <div class="transport main-transport"><button class="play-button" aria-label={playing?'Pause replay':'Play replay'} onclick={togglePlay}>{playing?'Ⅱ':'▶'}</button><button class="icon-button" aria-label="Restart replay" onclick={()=>{time=0;playing=false}}>↺</button><span class="time">{time.toFixed(1)}<small> / {race.duration.toFixed(1)}s</small></span><ReplaySeek race={analysisRace} {selected} distance={analysisRace.distance??course?.distance??null} bind:time/><select aria-label="Playback speed" bind:value={playbackSpeed}><option value={.25}>¼×</option><option value={.5}>½×</option><option value={1}>1×</option><option value={2}>2×</option><option value={4}>4×</option></select></div>
          </CurveReplay>
        </div>
          {#if selectedReady}<DeferredPanel identity={activeId} label="Telemetry"><Telemetry race={analysisRace} {course} {reference} {analysis} {selected} {time} sample={selectedSample} gap={selectedGap} onSeek={seek}/></DeferredPanel>
          <DeferredPanel identity={activeId} label="Runner skills"><SkillMatrix race={analysisRace} {reference} {analysis} {selected} onSeek={seek} onSkill={openSkill}/></DeferredPanel>{:else}<AnalysisSkeleton part="details" message={analysisState.message}/>{/if}
          {#if race.warnings.length||inferredCourse||['manual','skill-conditions'].includes(analysisRace.courseIdentity?.source??'')}<details class="panel race-data-notes"><summary>Race data notes · {race.frames.length} frames · {race.events.length} events</summary>{#each race.warnings as warning}<p>{warning}</p>{/each}<p>{analysisRace.courseIdentity?.source==='manual'?'Course selected manually.':analysisRace.courseIdentity?.source==='skill-conditions'?'Course inferred from recorded skill activations.':`Course source: ${analysisRace.courseIdentity?.source??(race.courseId?'recorded':'unknown')}.`}</p>{#if inferredCourse}<p>{inferredCourse.courseId?'Skill evidence identifies one compatible course.':inferredCourse.trackId?'Skill evidence identifies the venue. The surface is still unassigned.':'Course candidates from recorded skill evidence.'}</p>{#each inferredCourse.evidence as evidence}<p>{evidence}</p>{/each}{#if inferredCourse.candidateCourseIds.length}<p>Compatible candidates:</p><ul>{#each inferredCourse.candidateCourseIds as id}<li>{reference?.courses[id]?.name??`Course ${id}`}</li>{/each}</ul>{/if}{/if}</details>{/if}
          {#if analysisGate}<AnalysisDetails report={analysisGate} frames={race.frames.length} events={race.events.length} courseSource={analysisRace.courseIdentity?.source??(race.courseId?'recorded':'unknown')} onExport={exportAnalysis}/>{/if}
        </div>
        {#if runner&&selectedReady}<div class="analysis-side"><RunnerPanel {runner} race={analysisRace} {course} {reference} {analysis} {time} sample={selectedSample} gap={selectedGap} onSkill={id=>openSkill(id)} onSeek={seek} onDownload={()=>void downloadUmaJson()}/></div>{:else}<div class="analysis-side"><AnalysisSkeleton part="runner" message="Preparing runner…"/></div>{/if}
        </div>{/if}
        {#if analysisGate&&!analysis}<AnalysisDetails report={analysisGate} frames={race.frames.length} events={race.events.length} courseSource={analysisRace.courseIdentity?.source??(race.courseId?'recorded':'unknown')} onExport={exportAnalysis}/>{/if}
      </div>
    {:else if activeId}<div class="workspace">{#if analysisState.busy&&!analysisState.background}<AnalysisSkeleton title={courseCaption(library.find(e=>e.id===activeId)??{},reference)} conditions={library.find(e=>e.id===activeId)?.conditions} message="Opening race…"/>{:else}<section class="panel"><h2>Recorded replay unavailable</h2><p>{error||'This file could not be decoded. Select another race or import a supported replay.'}</p></section>{/if}</div>{:else}<div class="empty-workspace"><span class="empty-symbol">↗</span><div class="eyebrow">RACE ANALYSIS</div><h1>Explore your races.</h1><p>Collect races as you play, or drop a race JSON anywhere in this window.<br/>View stats, skills, and replay data.</p><div class="toolbar"><button class="primary" onclick={()=>input.click()}>Import race JSON</button></div><button class="setup-cta" onclick={requestAutoCollection}>Set up auto collection</button><div class="empty-features"><span>LOCAL COLLECTION</span><span>PORTABLE JSON</span><span>RUNNER COMPARISON</span></div></div>{/if}
    {/if}
    <footer><span>Umalytics <span class="muted">/ Steam Global</span></span><span>Race data stays on this computer · <a href="data/NOTICE.txt" target="_blank">Data sources</a></span></footer>
  </main>
</div>
<CollectorUpdatePrompt status={health?.update}/>
{#if health?.debugCapture?.enabled&&!settingsOpen}<div class="notice error" role="alert" style="position:fixed;bottom:12px;left:12px;right:12px;z-index:2000;display:flex;justify-content:space-between"><strong>Raw API capture is ON — logs contain secrets.{health?.debugCapture?.mode==='permanent'?' Until turned off.':''}</strong> <button onclick={stopDebug}>Stop debug capture</button></div>{/if}
{#if settingsOpen}<div class="modal-backdrop" role="presentation" onkeydown={e=>{if(e.key==='Escape')closeSettings();}} onclick={event=>{if(event.target===event.currentTarget)closeSettings();}}><div class="settings-modal settings-window" use:modalFocus role="dialog" aria-modal="true" aria-label="Settings" tabindex="-1">
<div class="modal-title"><h2>Settings</h2><button class="icon-button" aria-label="Close settings" onclick={closeSettings}>×</button></div>
<div class="settings-layout">
<nav class="settings-nav" aria-label="Settings categories">
{#each settingsCategories as category}<button class:active={settingsCategory===category.id} aria-current={settingsCategory===category.id?'page':undefined} onclick={()=>settingsCategory=category.id}>{category.label}</button>{/each}
</nav>
<div class="settings-body settings-content">
{#if error||(message&&settingsOpen)}<div class="notice" class:error={!!error} role="status">{error||message}</div>{/if}
{#snippet certSection()}
      <section class:setup-attention={setupAttention}>
        <div class="certificate-warning" role="note"><strong>Unexpected certificate trust prompt? Choose No.</strong><p>Only approve after you click Install certificate here. If you didn’t request it, do not trust it—even if it says Umalytics.</p></div>
        <div class="setting-row"><h3>Capture certificate</h3><span class="tag" class:trusted={certificate?.trusted}>{certificate?.trusted?'Trusted':certificate?.exists?'Not trusted':'Unavailable'}</span></div>
        <p>{certificate?.replacedLegacy&&!certificate.trusted?'Old certificate retired. Click Install certificate to resume capture.':'Approve the Windows prompt once to enable capture. The certificate is trusted by apps under your Windows user; Umalytics only inspects the game API.'}</p>
        {#if certificate?.identityMode==='hostname-only'}<div class="setting-row"><span>Game API only</span><span class="tag trusted" title="The CA signing key has been deleted. The server key is encrypted for your Windows account.">Protected key</span></div>{/if}
        {#if certificate?.sha1}<code class="fingerprint">SHA-1 {certificate.sha1}</code>{/if}
        <div class="toolbar">
          <button onclick={refreshCertificate} disabled={!health}>Check installation</button>
          {#if certificate?.exists}
            {#if pendingCertRemoval}
              <button class="danger" onclick={uninstallCertificate} disabled={busy||!health?.csrfToken}>{busy?'Waiting for Windows…':'Confirm remove'}</button>
              <button onclick={()=>pendingCertRemoval=false}>Cancel</button>
            {:else}
              <button class="danger" onclick={()=>pendingCertRemoval=true} disabled={busy||!health?.csrfToken}>Remove certificate</button>
            {/if}
          {/if}
          {#if !certificate?.exists}<button class="primary" onclick={prepareCertificate} disabled={busy||!health?.csrfToken}>Create certificate</button>{:else if !certificate.trusted}
            <button class="primary" onclick={installCertificate} disabled={!certificate?.exists||busy||!health?.csrfToken}>{busy?'Waiting for Windows…':'Install certificate'}</button>
          {/if}
        </div>
      </section>
      {/snippet}
{#snippet steamSection()}
      <section class:setup-attention={setupAttention}>
        <h3>Steam setup</h3>
        <p>Paste this into the game’s Steam Launch Options. The game will use the proxy without a console window.</p>
        {#if health?.launchOption}<code class="launch-option">{health.launchOption}</code><button onclick={()=>copy(health!.launchOption!,'Steam launch option copied.')}>Copy launch option</button>{:else}<p class="muted">Open the desktop app to get the launch option.</p>{/if}
        <small>The launcher starts collection. Clear this option to launch normally.</small>
      </section>
      {/snippet}
<div class="settings-page" hidden={settingsCategory!=='collection'}>
{#if desktopSession}<section>
          <h3>Background collection</h3>
          <p>Closing the window keeps collecting. Use Exit in the tray menu to stop Umalytics.</p>
          <div class="setting-row"><div><strong>Collect races</strong><small>Only game API traffic is inspected.</small></div><input aria-label="Enable background collection" type="checkbox" checked={settings.collectionEnabled} disabled={!health?.csrfToken||busy} onchange={e=>updateSettings({collectionEnabled:e.currentTarget.checked})}/></div>
          {#each categories as c}<label class="setting-row"><span><i style={`background:${c.color}`}></i>{c.label}</span><input type="checkbox" checked={settings.categories[c.id]} disabled={!health?.csrfToken||busy} onchange={e=>updateSettings({categories:{...settings.categories,[c.id]:e.currentTarget.checked}})}/></label>{/each}
          <small>Changes apply to new captures.</small>
        </section>
        <section>
          <h3>At career end</h3>
          <label class="setting-row"><span>Open the Advisor tab</span><input type="checkbox" checked={settings.openAdvisor??true} disabled={!health?.csrfToken||busy} onchange={e=>updateSettings({openAdvisor:e.currentTarget.checked})}/></label>
          <label class="setting-row"><span>Bring Umalytics to the foreground</span><input type="checkbox" checked={settings.focusOnCareerEnd??false} disabled={!health?.csrfToken||busy} onchange={e=>updateSettings({focusOnCareerEnd:e.currentTarget.checked})}/></label>
        </section>{@render certSection()}{@render steamSection()}{:else}<section><h3>Collection</h3><p>Open the desktop app to collect races.</p></section>{/if}
</div>
<div class="settings-page" hidden={settingsCategory!=='appearance'}><section>
        <h3>Appearance</h3>
        <div class="theme-switch" role="group" aria-label="Appearance">
          <button type="button" class:active={theme==='dark'} onclick={()=>setTheme('dark')}><span class="theme-icon" aria-hidden="true">☾</span>Dark</button>
          <button type="button" class:active={theme==='light'} onclick={()=>setTheme('light')}><span class="theme-icon" aria-hidden="true">☀</span>Light</button>
        </div>
        <div class="font-scale-setting"><label for="font-scale">Text size <output for="font-scale">{fontScale}%</output></label><div class="font-scale-control"><input id="font-scale" type="range" min={MIN_FONT_SCALE} max={MAX_FONT_SCALE} step="5" aria-label="Text size" aria-valuetext={`${fontScale}%`} bind:value={fontScale} onchange={()=>saveFontScale()}/><button onclick={()=>saveFontScale(100)}>Reset</button></div><small>Telemetry graph text stays the same size.</small></div>
      </section></div>
<div class="settings-page" hidden={settingsCategory!=='updates'}>{#if desktopSession}<AppUpdates csrfToken={health?.csrfToken} beforeInstall={flushWorkspaceSession}/>{:else}<section><h3>Reference data</h3><p>Game names, course paths and skill data are included with this viewer.</p><a href="data/NOTICE.txt" target="_blank" rel="noreferrer">Sources and licenses ↗</a></section>{/if}</div>
<div class="settings-page" hidden={settingsCategory!=='storage'}>
        <section><h3>Recycle Bin</h3>
          <BinRetention days={binDays} save={setBinDays} disabled={desktopSession&&!health?.csrfToken}/>
        </section>
        {#if desktopSession}<section>
          <h3>Downloads</h3>
          <label class="setting-row"><span>Anonymize trainer names and IDs on export</span><input type="checkbox" role="switch" checked={settings.anonymizeExports??true} disabled={!health?.csrfToken||busy} onchange={e=>updateSettings({anonymizeExports:e.currentTarget.checked})}/></label>
          <p>Race JSON and Uma JSON are saved here, then shown in Explorer.</p>
          <label class="export-folder"><span class="muted">Folder</span><input aria-label="JSON download folder" bind:value={exportDraft} disabled={!health?.csrfToken||busy}/></label>
          <div class="toolbar"><button onclick={()=>saveExportFolder(exportDraft)} disabled={!health?.csrfToken||busy||!exportDraft.trim()}>Save folder</button><button onclick={()=>saveExportFolder(null)} disabled={!health?.csrfToken||busy}>Use Downloads folder</button><button onclick={()=>revealFolder('exports')} disabled={!health?.csrfToken}>Open folder</button></div>
          <small>{settings.downloadsDirectory?`Downloads folder: ${settings.downloadsDirectory}`:'Uses your Windows Downloads folder unless you choose another path.'}</small>
        </section>{#if health?.dataDirectory}<section><h3>Saved data</h3><button class="saved-data-path" onclick={()=>revealFolder('data')} disabled={!health?.csrfToken}><code class="launch-option">{health.dataDirectory}</code></button><small>Click to open this folder in Explorer. Race imports, preferences, certificates and collection history are saved here.</small></section>{/if}{#if health?.csrfToken}<ResponseArchive token={health.csrfToken}/>{/if}<CacheSettings serviceStatus={health?.analysisBackground} storageStatus={health?.storageOptimization} client={analysisClient} status={cacheStatus} state={analysisState} onError={value=>error=value}/>{:else}<section><h3>Storage</h3><p>Imported files are stored in your browser.</p></section>{/if}</div>
<div class="settings-page" hidden={settingsCategory!=='diagnostics'}>{#if desktopSession}<section><h3>Diagnostics</h3>
          <div class="setting-row" style={health?.debugCapture?.enabled?'color:#ff6868;background:#8b202033;border:1px solid #d44;padding:10px;border-radius:6px':''}><span>Raw API debug capture</span><button type="button" class="debug-switch" class:debug-active={health?.debugCapture?.enabled??false} role="switch" aria-label="Raw API debug capture" aria-checked={health?.debugCapture?.enabled??false} title={health?.debugCapture?.mode==='permanent'?'On until you turn it off':health?.debugCapture?.enabled?'Timed capture':'Configure raw API capture'} disabled={!health?.csrfToken||busy} onclick={()=>requestDebug(!(health?.debugCapture?.enabled??false)).catch(e=>error=String(e))}><span aria-hidden="true"></span></button></div>
        </section>{:else}<section><h3>Diagnostics</h3><p>Diagnostics are available in the desktop app.</p></section>{/if}</div>
<div class="settings-page" hidden={settingsCategory!=='about'}>      <section><h3>License</h3><p>© 2026 Umalytics contributors. AGPL-3.0-only; redistribution and modification permitted under its terms. No warranty.</p><div class="toolbar"><a href="LICENSE.txt" target="_blank" rel="noreferrer">AGPL license ↗</a><a href="https://github.com/exKitsune/Umalytics" target="_blank" rel="noreferrer">Source repository ↗</a>{#if health?.mode==='desktop'}<a href="/api/licenses" target="_blank" rel="noreferrer">Third-party notices ↗</a><a href={health.version&&health.version!=="0.2.0"?`https://github.com/exKitsune/Umalytics/releases/tag/v${health.version}`:"https://github.com/exKitsune/Umalytics/releases"} target="_blank" rel="noreferrer">Release source ↗</a>{/if}</div></section><section>
        <h3>About</h3>
        <a href="https://github.com/exKitsune/Umalytics" target="_blank" rel="noreferrer">GitHub ↗</a>
      </section>{#if desktopSession}<section>
          <h3>Uninstall</h3>
          <ol><li>Open <strong>Collection &amp; Certificate → Remove certificate</strong>. Approve the Windows prompt. This also deletes the capture key.</li><li>Clear the game’s Steam Launch Options.</li><li>Optional: use <strong>Delete all saved data</strong> below.</li><li>Choose <strong>Exit Umalytics and stop collection</strong> in the tray menu.</li><li>Delete <code>Umalytics.exe</code>.</li></ol>
          <button class="danger" onclick={()=>deleteDataConfirm=true} disabled={busy||!health?.csrfToken}>Delete all saved data</button>
        </section>{/if}</div>
</div></div>
<div class="modal-footer"><span class="muted">{health?.mode==='desktop'?'Background collector connected':'Static viewer · import / export available'}</span><button onclick={closeSettings}>Done</button></div>
</div></div>{/if}
{#if downloadPromptOpen}<div class="modal-backdrop" role="presentation" onclick={(event)=>{if(event.target===event.currentTarget)downloadPromptOpen=false;}}><div class="download-prompt" role="dialog" aria-modal="true" aria-label="Download Umalytics" tabindex="-1"><h2>Auto collection needs the desktop app</h2><p>This website can open race JSON, including files you drop here. Capturing races from the game only works if you download the Windows app.</p><div class="toolbar"><a class="button primary" href={DOWNLOAD_URL} target="_blank" rel="noreferrer">Download Umalytics</a><button onclick={()=>downloadPromptOpen=false}>Close</button></div></div></div>{/if}

{#if faqOpen}<AnalysisFaq onClose={()=>faqOpen=false}/>{/if}
{#if skillDetail!==null&&analysisRace&&analysis}<SkillDetails onFaq={()=>{skillDetail=null;faqOpen=true}} skillId={skillDetail} {reference} race={analysisRace} {analysis} runner={analysisRace.runners.find(r=>r.id===(skillDetailRunner??selected))??null} onClose={()=>skillDetail=null} onSeek={seek}/>{/if}

<style>
  .notice button.undo-race{margin-left:auto;font-size:var(--font-12);font-weight:700;text-decoration:underline;text-underline-offset:3px;padding:3px 7px}
  .settings-window{width:min(1120px,96vw);height:min(820px,90vh);max-height:90vh}
  .settings-window>.modal-title{display:flex;align-items:center;justify-content:space-between;flex:none}
  .settings-layout{display:grid;grid-template-columns:215px minmax(0,1fr);flex:1;min-height:0}
  .settings-nav{padding:18px 12px;background:var(--sidebar);border-right:1px solid var(--border);display:flex;flex-direction:column;gap:6px;overflow:auto}
  .settings-nav button{justify-content:flex-start;text-align:left;white-space:normal;border-color:transparent;background:transparent;padding:12px}
  .settings-nav button.active{color:var(--accent);background:var(--accent-soft);border-color:var(--accent)}
  .settings-content{padding:0 28px;min-width:0;min-height:0}
  .settings-page[hidden]{display:none}
  .settings-content .settings-page>section:last-child{border-bottom:0}
  .certificate-warning{padding:18px;margin-bottom:20px;border:2px solid #ed5050;border-radius:8px;background:#9d171722;color:#ff6868}
  .certificate-warning strong{display:block;font-size:1.2em}
  .certificate-warning p{margin:10px 0 0;color:inherit}
  .debug-confirm{display:grid;gap:8px;min-width:0}
  .debug-confirm input{width:100%;min-width:0}
  .debug-switch{position:relative;width:48px;height:28px;padding:3px;border-radius:20px;background:var(--border);border:1px solid var(--muted);flex:none}
  .debug-switch span{display:block;width:20px;height:20px;border-radius:50%;background:#fff;position:absolute;left:3px;top:3px;transition:transform .12s}
  .debug-switch.debug-active{background:#bb2733;border-color:#ff6b76}
  .debug-switch.debug-active span{transform:translateX(20px)}
  @media(max-width:760px){.settings-layout{grid-template-columns:165px minmax(0,1fr)}.settings-content{padding:0 16px}.settings-nav{padding:12px 6px}.settings-nav button{padding:10px 8px}}

  .simulation-sidebar button{display:flex;align-items:center;gap:9px}

  .analysis-source{font-size:var(--font-10);color:var(--muted);font-weight:400;margin-left:16px;white-space:nowrap}
  .analysis-fallback-banner{display:flex;align-items:center;justify-content:space-between;gap:20px;padding:18px 28px;background:#991b1b;color:#fff;border-bottom:2px solid #ef4444}
  .analysis-fallback-banner>div{display:grid;gap:4px}.analysis-fallback-banner strong{font-size:var(--font-16)}.analysis-fallback-banner span{font-size:var(--font-12);color:#fee2e2}
  .analysis-fallback-banner .button{flex-shrink:0;background:#fff;color:#991b1b;border-color:#fff;font-weight:700}
  @media(max-width:650px){.analysis-fallback-banner{padding:16px;flex-wrap:wrap;gap:12px}}
</style>

{#if debugWarning}<div class="modal-backdrop" style="z-index:1500" role="presentation" onclick={e=>{if(e.target===e.currentTarget)debugWarning=false;}} onkeydown={e=>{if(e.key==='Escape')debugWarning=false;}}><div class="settings-modal" use:modalFocus role="dialog" aria-modal="true" aria-label="Raw API debug capture" tabindex="-1"><div class="modal-title" style="display:flex;align-items:center;justify-content:space-between"><h2>Raw API debug capture</h2><button aria-label="Close debug capture" onclick={()=>debugWarning=false}>×</button></div><div class="settings-body" style="display:grid;gap:12px;padding:24px">{#if error}<p class="notice error" role="alert">{error}</p>{/if}          {#if !health?.debugCapture?.enabled}
            <div class="notice error" style="display:block" role="alert"><strong>Raw capture can expose your account.</strong><p>Records all game API requests and responses, not just races. Includes headers, bodies, tokens and personal data.</p></div>
            <label class="setting-row"><span>I understand these files contain secrets.</span><input type="checkbox" bind:checked={debugAcks[0]}/></label>
            <label class="setting-row"><span>I understand this records all game API traffic.</span><input type="checkbox" bind:checked={debugAcks[1]}/></label>
            <label class="setting-row"><span>I will keep these files private and never share them unredacted.</span><input type="checkbox" bind:checked={debugAcks[2]}/></label>
            <label class="debug-confirm"><span>Type CAPTURE SECRETS</span><input aria-label="Debug capture confirmation" bind:value={debugPhrase} autocomplete="off" spellcheck="false"/></label>
            <div class="toolbar"><button class="danger" title="Stays enabled across restarts until you turn it off" onclick={()=>enableDebug('permanent')} disabled={busy||!debugAcks.every(Boolean)||debugPhrase!=='CAPTURE SECRETS'||debugNow<debugReadyAt}>{debugNow<debugReadyAt?`Wait ${Math.ceil((debugReadyAt-debugNow)/1000)}s`:'Enable'}</button><button title="Stops after 30 minutes or service restart" onclick={()=>enableDebug('30m')} disabled={busy||!debugAcks.every(Boolean)||debugPhrase!=='CAPTURE SECRETS'||debugNow<debugReadyAt}>Enable for 30 minutes</button><button onclick={()=>debugWarning=false}>Cancel</button></div>
          {:else}<p class="notice error" role="alert">Raw capture is on. Logs contain secrets. {health?.debugCapture?.mode==='permanent'?'Stays on until you turn it off.':'Stops after 30 minutes or service restart.'}</p><button onclick={stopDebug}>Stop debug capture</button>{/if}
          <div class="toolbar"><button class="danger" onclick={()=>clearLogsConfirm=true} disabled={!health?.csrfToken||busy}>Delete all logs and debug captures</button></div>
          {#if clearLogsConfirm}<p role="alert">Permanently delete local diagnostics and raw captures? Debug capture turns off. Races and certificates stay saved. Routine diagnostics may appear again.</p><div class="toolbar"><button class="danger" onclick={clearLogs} disabled={busy}>Confirm delete logs</button><button onclick={()=>clearLogsConfirm=false}>Cancel</button></div>{/if}
          <button onclick={()=>revealFolder('diagnostics')} disabled={!health?.csrfToken}>Open diagnostics folder</button></div></div></div>{/if}

{#if deleteDataConfirm}<div class="modal-backdrop" role="presentation"><div class="settings-modal download-prompt" use:modalFocus role="dialog" aria-modal="true" aria-label="Delete all saved data" tabindex="-1"><h2>Delete all saved data?</h2><p>Deletes races, saved builds, settings, caches, logs, and the capture certificate and key. Stops collection. This cannot be undone.</p><p>Close the game first. Downloaded runtime files and files exported elsewhere stay.</p><div class="toolbar"><button class="danger" disabled={busy} onclick={deleteAllData}>{busy?'Deleting…':'Delete all saved data'}</button><button disabled={busy} onclick={()=>deleteDataConfirm=false}>Cancel</button></div>{#if error}<p role="alert">{error}</p>{/if}</div></div>{/if}
{#if dataDeleted}<div class="modal-backdrop" role="presentation"><div class="settings-modal download-prompt" role="alertdialog" aria-modal="true" aria-label="Saved data deleted" tabindex="-1"><h2>Saved data deleted</h2><p>Collection has stopped. Close Umalytics. Open it again for a fresh setup.</p></div></div>{/if}
{#if binOpen}
  <RaceRecycleBin session={desktopSession?{csrfToken:health?.csrfToken}:null} {reference} tags={raceTags}
    days={binDays} saveDays={setBinDays} onRestore={restoreRemoved} onDiscard={forgetRemoval} onClose={()=>binOpen=false}/>
{/if}
