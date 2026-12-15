<script module lang="ts">
  export type Ace={
    rank?:number|null;marker?:number|null;created?:string|null;
    races?:number;wins?:number;teamWins?:number;key:string;cardId:number;charaId:number;score?:number;team?:number;running?:number;
    distance:string;surface:string;style:number;aptitude:string;skills:number;stats:Record<string,number>;
  };
</script>
<script lang="ts">
  import {opponentProvider} from '../data/advisor-download';
  import {dismissDialog} from '../ui/dismiss-dialog';
  import {raceTimestamp} from '../data/race-time';
  import {veteranMarkers} from '../sandbox/veterans';
  import RatingBadge from './RatingBadge.svelte';
  import AdvisorMarkers from './AdvisorMarkers.svelte';
  import {rating} from '../data/career-display';
  import {skillName,type ReferenceData} from '../data/reference';
  import {api} from '../api';
  import Portrait from './SimulatorPortrait.svelte';
  import AceRange, {type Distribution} from './AceRange.svelte';
  import AdvisorRole,{roleLabels as styles,roleOrder} from './AdvisorRole.svelte';
  import {skillIconKey} from '../data/game-icons';
  import GameIcon from './GameIcon.svelte';
  export let reference:ReferenceData;
  export let token='';
  export let digest='';
  export let skillIds:number[]=[];
  export let hasRecords=false;
  export let roster:Ace[];
  export let rosterAt:string|null|undefined;
  export let refreshRoster:()=>Promise<void>;
  export let guests:Ace[];
  export let allies:string[];
  export let onPick:(slot:number,style:number|null|undefined)=>void;
  export let rotating=false;
  export let runner:number;
  export let dataset:string;
  export let disabled:boolean;
  export let distance:string;
  export let surface:string;
  export let local=false;
  const role=(v:Ace)=>v.style===6?'Debuffer · '+styles[v.running??0]:styles[v.style];
  const stats=['speed','stamina','power','guts','wisdom'];
  const colors=['#58b6ec','#fa8581','#eab65e','#e78bce','#80ce94'];
  const name=(v:Ace)=>reference.metadata.characters[v.charaId]??String(v.charaId);
  const outfit=(v:Ace)=>reference.metadata.outfits[v.cardId]??'';
  let dialog:HTMLDialogElement,slot=0,search='',strategy=0,source='mine',order='date',limit=36;
  let marker=0,checking=false,rosterError=false;
  const acquired=(v:Ace)=>v.created?raceTimestamp(v.created).getTime()||0:0;
  const day=new Intl.DateTimeFormat(undefined,{year:'numeric',month:'short',day:'numeric'});
  const stamp=new Intl.DateTimeFormat(undefined,{dateStyle:'medium',timeStyle:'short'});
  const rankOf=(v:Ace)=>rating(v.score,v.rank)?.label??'';
  const favorite=(v:Ace)=>v.marker?veteranMarkers[v.marker]??'Favorite':'';
  $: markers=[...new Set(roster.map(v=>v.marker??0).filter(i=>i>0&&veteranMarkers[i]))].sort((a,b)=>a-b);
  async function checkRoster(){
    if(checking)return;
    checking=true;rosterError=false;
    try{await refreshRoster()}
    catch{rosterError=true}
    finally{checking=false}
  }
  function resetPage(){limit=36;dialog.scrollTop=0}
  let preview:Ace|undefined;
  let count=0,waiting=false,drawError='',sequence=0,delay:number;
  type Limits=Record<string,number|undefined>;
  const previousFilters:Record<number,{style:number;skills:number[];minimums:Limits;maximums:Limits;digest:string}>={};
  let skills:number[]=[],skillQuery='',minimums:Limits={},maximums:Limits={};
  const recordKeys=['personal','team','races'];
  const recordLabels=['Runner WR %','Team WR %','Races'];
  const statLabels=['Speed','Stamina','Power','Guts','Wit'];
  type Charts=Record<string,Distribution>;
  let charts:Charts={};
  // Keep at most one event's seven strategy summaries. A drag only needs a new draw.
  const summaries=new Map<number,Charts>();
  let summaryField='';
  function setBound(key:string,upper:boolean,value:number|undefined){
    if((upper?maximums:minimums)[key]===value)return;
    if(upper)maximums={...maximums,[key]:value};
    else minimums={...minimums,[key]:value};
  }
  const rate=(wins:number|undefined,n:number)=>((wins??0)*100/n).toFixed(1)+'%';
  $: catalog=skillIds.map(id=>({id,label:skillName(reference,id)})).sort((a,b)=>a.label.localeCompare(b.label));
  $: suggestions=catalog.filter(s=>!skills.includes(s.id)&&s.label.toLowerCase().includes(skillQuery.trim().toLowerCase()));
  $: selectedFilters={...minimums,maximums,skills,style:strategy};
  $: if(source==='guest'&&digest&&dialog?.open)requestDraw(selectedFilters,slot,digest);
  function resetFilters(){
    skills=[];minimums={};maximums={};skillQuery='';
  }
  const fit=(v:Ace)=>Number('SA'.includes(v.distance))+Number('SA'.includes(v.surface));
  const origin=(v:Ace)=>v.team==null?rankOf(v)+' · '+v.score?.toLocaleString()+' · '+v.skills+' skills':
    v.races?rate(v.wins,v.races)+' runner · '+rate(v.teamWins,v.races)+' team':dataset+' · Guest';
  $: pool=new Map([...roster,...guests].map(v=>[v.key,v]));
  $: lineup=[pool.get(allies[0]),pool.get(allies[1])];
  $: other=lineup[1-slot];
  $: eligible=(v:Ace)=>v.charaId!==runner&&v.charaId!==other?.charaId&&(v.team==null||v.team!==other?.team);
  $: options=roster.filter(v=>eligible(v)&&(!strategy||v.style===strategy)&&
    (!marker||(marker===-1?!!v.marker:v.marker===marker))&&
    (name(v)+' '+outfit(v)+' '+rankOf(v)+' '+favorite(v)).toLowerCase().includes(search.trim().toLowerCase()))
    .sort((a,b)=>(order==='date'?acquired(b)-acquired(a):order==='fit'?fit(b)-fit(a):
      order==='name'?name(a).localeCompare(name(b)):0)||(b.score??0)-(a.score??0));
  $: if(!digest&&source==='guest'){
    cancelDraw();charts={};count=0;drawError='';
  }
  $: if(disabled&&dialog?.open)dialog.close();
  function open(i:number){
    slot=i;source=lineup[i]?.team==null?'mine':'guest';preview=undefined;
    search='';strategy=0;marker=0;order='date';dialog.showModal();resetPage();
    void checkRoster();
    resetFilters();
    const saved=previousFilters[slot];
    if(saved&&saved.digest===digest){
      minimums={...saved.minimums};maximums={...saved.maximums};skills=saved.skills;
      if(source==='guest')strategy=saved.style;
    }
  }
  function choose(v:Ace){
    if(disabled||waiting||!eligible(v))return;
    if(v.team!=null){
      if(!pool.has(v.key))guests=[...guests,v];
      previousFilters[slot]={style:strategy,skills,minimums:{...minimums},maximums:{...maximums},digest};
    }
    allies=[...allies];allies[slot]=v.key;onPick(slot,v.team==null?null:strategy);
    dialog.close();
  }
  function unpin(i:number){
    if(disabled||!rotating)return;
    allies=[...allies];allies[i]='';onPick(i,undefined);
  }
  function switchSource(next:string){
    if(source===next)return;
    cancelDraw();
    const saved=previousFilters[slot];
    source=next;strategy=source==='guest'&&saved?.digest===digest?saved.style:0;
    preview=undefined;limit=36;dialog.scrollTop=0;
    skillQuery='';
  }
  function cancelDraw(){
    sequence++;window.clearTimeout(delay);waiting=false;preview=undefined;
  }
  function requestDraw(filters:typeof selectedFilters,index:number,field:string,again=false){
    const previous=(preview??lineup[index])?.key;
    const seq=++sequence;
    window.clearTimeout(delay);
    if(summaryField!==field){summaries.clear();summaryField=field}
    const known=summaries.get(filters.style);
    charts=known??{};
    drawError='';waiting=true;
    delay=window.setTimeout(async()=>{
      try{
        const response=await api<{count:number;guest?:Ace;distributions?:Charts}>('advisor/guest',{
          field,filters,previous,other:allies[1-index]??'',distributions:!known
        },token);
        if(seq!==sequence)return;
        if(response.distributions){
          charts=response.distributions;
          summaries.set(filters.style,charts);
        }
        preview=response.guest;count=response.count;
      }catch(e){if(seq===sequence){preview=undefined;count=0;drawError=String(e)}}
      finally{if(seq===sequence)waiting=false}
    },again?0:140);
  }
</script>

<section class="aces">
  <div class="line"><h3>{rotating?'Teammates':'Team aces'}</h3>
    {#if rotating}
      <small title="Open slots draw teammates from a different team than your rivals. Each build gets the same lineup per race.">Empty slots rotate each race</small>
    {:else}<small>{lineup.filter(Boolean).length} / 2</small>{/if}
  </div>
  {#each lineup as ace,i}
    <div class="seat" class:pinned={rotating&&!!ace}>
    <button type="button" class="slot" {disabled} aria-label={'Choose ace '+(i+1)+(ace?' · '+name(ace):rotating?' · Rotating':'')} onclick={()=>open(i)}>
      {#if ace}
        <div class="portrait"><Portrait uma={ace} size={54}/>{#if ace.marker&&veteranMarkers[ace.marker]}<img class="marker" src={'./veterans/marker-'+ace.marker+'.png'} alt={favorite(ace)}/>{:else}<span class="position">{i+1}</span>{/if}</div>
        <div class="copy"><b title={name(ace)}>{name(ace)}</b><small>{origin(ace)}</small>
          <div class="traits slot-grades">
            <span>{role(ace)} <em>{ace.aptitude}</em></span>
            <span>{ace.team==null?distance:'Dist.'} <em>{ace.distance}</em></span>
            <span>{ace.team==null?surface:'Surface'} <em>{ace.surface}</em></span>
          </div>
        </div>
      {:else if rotating}
        <span class="empty" aria-hidden="true">+</span>
        <div class="copy"><b>Rotating teammate</b><small>{dataset} · {local?'Local import':opponentProvider}</small></div>
      {:else}<span class="empty">+</span><b>Choose ace {i+1}</b>{/if}
      <svg class="arrow" viewBox="0 0 16 16" aria-hidden="true"><path d="m6 3 5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>
    </button>
    {#if rotating&&ace}
      <button type="button" class="unpin" {disabled} aria-label={'Unpin '+name(ace)+' from slot '+(i+1)} title="Rotate this teammate each race" onclick={()=>unpin(i)}>✕</button>
    {/if}
    </div>
  {/each}
</section>

<dialog use:dismissDialog bind:this={dialog} aria-label="Choose an ace" onclose={cancelDraw}>
  <div class="top">
    <div class="line"><h2>Choose ace {slot+1}</h2><button aria-label="Close picker" onclick={()=>dialog.close()}>✕</button></div>
    <div class="tabs">
      <button aria-pressed={source==='mine'} class:chosen={source==='mine'} onclick={()=>switchSource('mine')}>My veterans · {roster.length}</button>
      <button aria-pressed={source==='guest'} class:chosen={source==='guest'} onclick={()=>switchSource('guest')}>Random · {local?'Local import':opponentProvider}</button>
      {#if source==='mine'}
        <button class="sync" disabled={checking} onclick={checkRoster} aria-label="Refresh local roster" title="Open Veterans in game with collection enabled, then check the local copy.">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2 7M20 4v7h-7"/></svg>
          {checking?'Checking…':rosterError?'Retry local refresh':rosterAt?'Captured '+stamp.format(new Date(rosterAt)):'Check local roster'}
        </button>
      {/if}
    </div>
    {#if source==='mine'}
      <div class="tools">
        <input type="search" aria-label="Search veterans" placeholder="Name, outfit or rank" bind:value={search} oninput={resetPage}/>
        <select aria-label="Veteran strategy" bind:value={strategy} onchange={resetPage}>
          <option value={0}>All strategies</option>
          {#each roleOrder.filter(i=>i!==6) as i}<option value={i}>{styles[i]}</option>{/each}
        </select>
        <AdvisorMarkers {markers} value={marker} pick={id=>{marker=id;resetPage()}}/>
        <select aria-label="Sort veterans" bind:value={order} onchange={resetPage}><option value="date">Date acquired ↓</option><option value="fit">{distance} · {surface} fit</option><option value="rating">Rating</option><option value="name">Name</option></select>
      </div>
    {/if}
  </div>
  {#if source==='mine'}
    <div class="roster">
      {#each options.slice(0,limit) as v (v.key)}
        <button class="tile" class:chosen={allies[slot]===v.key} aria-pressed={allies[slot]===v.key} onclick={()=>choose(v)} title={name(v)+' · '+outfit(v)}>
          <div class="identity">
            <div class="portrait"><Portrait uma={v} size={62}/>
              {#if v.marker&&veteranMarkers[v.marker]}<img class="marker" src={'./veterans/marker-'+v.marker+'.png'} alt={favorite(v)} title={favorite(v)}/>{/if}
            </div>
            <div class="copy"><b>{name(v)}</b><small>{outfit(v)}</small></div>
          </div>
          <div class="rating-row">
            <RatingBadge score={v.score} rank={v.rank}/>
            <div class="history"><span>{v.skills} skills</span><small title={acquired(v)?stamp.format(acquired(v)):undefined}>{acquired(v)?day.format(acquired(v)):'Date unknown'}</small></div>
          </div>
          <div class="grades">
            {#each [[styles[v.style],v.aptitude],[distance,v.distance],[surface,v.surface]] as pair}
              <span>{pair[0]}<GameIcon name={'rank-'+pair[1]} label={String(pair[1])} size={19}/></span>
            {/each}
          </div>
          <div class="stats">{#each stats as key,i}<span style:--stat={colors[i]} title={key}><GameIcon name={'stat-'+key} label={key} size={19}/>{v.stats[key]}</span>{/each}</div>
        </button>
      {:else}<p class="empty-result">{checking?'Checking local roster…':roster.length?'No eligible veterans match.':'Open Veterans in game with collection enabled.'}</p>{/each}
    </div>
    {#if options.length>limit}<div class="more"><button onclick={()=>limit+=36}>Show more · {options.length-limit} left</button></div>{/if}
  {:else}
    <div class="random">
      <div class="line">
        <div class="match-count" role="status">
          <b>{dataset}</b>
          <span>{waiting?'Searching…':count.toLocaleString()+(count===1?' eligible runner':' eligible runners')}</span>
        </div>
        <button class="clear" onclick={()=>{strategy=0;resetFilters()}}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 4v6h6M4 10a8.5 8.5 0 1 1 .5 6"/></svg>
          Reset filters
        </button>
      </div>
      <div class="role-filter" role="group" aria-label="Teammate strategy or role">
        {#each [0,...roleOrder] as i}
          <AdvisorRole code={i} pressed={strategy===i} pick={()=>strategy=i}/>
        {/each}
      </div>
      <div class="thresholds">
        <section class="group">
          <div class="header">
            <h3>Stats <span class="info" title="Bars show runners in the selected strategy before other filters. Color marks your chosen range.">i</span></h3>
            <span>Min</span><span>Max</span>
          </div>
          {#each stats as key,i}
            <AceRange label={statLabels[i]} icon={key} color={colors[i]} distribution={charts[key]}
              low={minimums[key]} high={maximums[key]} change={(upper,n)=>setBound(key,upper,n)}/>
          {/each}
        </section>
        <section class="group">
          <div class="header">
            <h3>Race record <span class="info" title="Win rates and race counts for the selected strategy before other filters.">i</span></h3>
            <span>Min</span><span>Max</span>
          </div>
          {#each recordKeys as key,i}
            <AceRange label={recordLabels[i]} color={i===0?'var(--accent)':i===1?'#6bc6bb':'#ab9def'}
              percent={i<2} disabled={!hasRecords} distribution={charts[key]} low={minimums[key]} high={maximums[key]}
              change={(upper,n)=>setBound(key,upper,n)}/>
          {/each}
          {#if digest&&!hasRecords}<small>Win records are unavailable in this snapshot.</small>{/if}
          <div class="skill-picker">
            <h3>Required skills</h3>
            <input type="search" aria-label="Find required skill" autocomplete="off" placeholder="Search skills" bind:value={skillQuery}/>
            <select aria-label="Add required skill" value="" onchange={e=>{
              const id=Number(e.currentTarget.value);if(id&&!skills.includes(id))skills=[...skills,id];
              e.currentTarget.value='';skillQuery='';
            }}>
              <option value="" disabled>{suggestions.length?'Add skill · '+suggestions.length:'No matching skills'}</option>
              {#each suggestions as s}<option value={s.id}>{s.label}</option>{/each}
            </select>
          </div>
          {#if skills.length}
            <div class="picked">
              {#each skills as id}
                <button class="chosen" aria-label={'Remove '+skillName(reference,id)} onclick={()=>skills=skills.filter(i=>i!==id)}>
                  <GameIcon name={skillIconKey(reference,id)} size={19}/>{skillName(reference,id)} ×
                </button>
              {/each}
            </div>
          {/if}
        </section>
      </div>
      <div class="result" aria-busy={waiting}>
        {#if preview}
          {@const v=preview}
          <div class="feature">
            <Portrait uma={v} size={100}/>
            <div class="copy"><small>{outfit(v)}</small><h2>{name(v)}</h2>
              <div class="traits">{role(v)} <em>{v.aptitude}</em> · Distance <em>{v.distance}</em> · Surface <em>{v.surface}</em> · {v.skills} skills</div>
              {#if v.races}
                <div class="record"><b>{rate(v.wins,v.races)} runner</b><b>{rate(v.teamWins,v.races)} team</b><small>{v.races.toLocaleString()} races</small></div>
              {/if}
            </div>
            <div class="stats">{#each stats as key,i}<span style:--stat={colors[i]} title={statLabels[i]}><GameIcon name={'stat-'+key} label={statLabels[i]} size={23}/>{v.stats[key]}</span>{/each}</div>
          </div>
        {:else}
          <div class="no-result" role="status">{waiting?'Searching…':drawError||(!digest?'Choose Download now under Filters to load guest aces.':'No runners match. Try widening a range or removing a skill.')}</div>
        {/if}
        <div class="actions">
          <button disabled={waiting||count<2} onclick={()=>requestDraw(selectedFilters,slot,digest,true)}>
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h3c5 0 7 12 12 12h3m-3-3 3 3-3 3M3 18h3q2 0 4-3m4-6q2-3 4-3h3m-3-3 3 3-3 3"/></svg>
            Draw again
          </button>
          <button class="confirm" disabled={waiting||!preview} onclick={()=>preview&&choose(preview)}>Use as ace {slot+1}</button>
        </div>
      </div>
    </div>
  {/if}
</dialog>
<style>

  .aces,dialog{font-size:var(--font-13);font-variant-numeric:tabular-nums;color:var(--text)}
  .aces{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:10px;padding:14px;background:var(--panel);border:1px solid var(--border);border-radius:10px;min-width:0}
  h2,h3{margin:0}h2{font-size:var(--font-20)}h3{font-size:var(--font-15);font-weight:650}
  small,.traits,p{display:block;color:var(--subtle,var(--muted));font-size:var(--font-11);font-weight:400}
  .line,.identity,.slot,.tabs,.tools,.actions,.feature,.grades,.grades span,.stats{display:flex;align-items:center;gap:8px}
  .line,.grades{justify-content:space-between}.tabs,.tools{flex-wrap:wrap;margin-top:12px}
  .slot,.tile{width:100%;min-width:0;text-align:left;white-space:normal;background:var(--panel-raised);border:1px solid var(--border);border-radius:9px;padding:10px;font-size:var(--font-12)}
  @container (max-width:540px){.aces{grid-template-columns:minmax(0,1fr)}}
  .aces>.line{grid-column:1/-1}
  .seat{position:relative;display:flex;min-width:0;gap:4px;margin-top:11px}
  .slot{min-height:84px;justify-content:flex-start;padding:10px;gap:12px;border-radius:10px}
  .seat.pinned .slot{padding-right:34px}
  .seat.pinned .arrow{display:none}
  .slot .copy small,.slot .traits{font-size:var(--font-12)}
  .slot .traits{gap:3px 9px}
  .seat .unpin{position:absolute;top:8px;right:7px;border-color:transparent}
  .aces .line small{font-size:var(--font-12)}
  .aces .line{flex-wrap:wrap}
  .seat .empty{flex:none;background:var(--accent-soft);border-color:color-mix(in srgb,var(--accent) 42%,transparent)}
  @container advisor-layout (min-width:841px) and (max-width:980px){.aces{grid-template-columns:minmax(0,1fr)}}
  .unpin{padding:5px 7px;color:var(--subtle);background:transparent}
  .unpin:hover{color:var(--text);background:var(--accent-soft)}
  .portrait{position:relative;line-height:0}.portrait .position{position:absolute;bottom:0;left:0;background:var(--accent);color:#152005;border-radius:6px;font:700 11px/18px system-ui;width:18px;height:18px;text-align:center}
  .slot-grades{display:flex;gap:2px 7px;flex-wrap:wrap}.slot-grades span{white-space:nowrap}
  .arrow{margin-left:auto;color:var(--subtle,var(--muted));width:15px;flex:none}
  .empty{width:46px;line-height:46px;text-align:center;border:1px dashed var(--border);border-radius:50%;color:var(--accent-text);font-size:22px}
  .copy{min-width:0;flex:1}.copy b{font-size:var(--font-13);display:block;overflow-wrap:anywhere}
  .copy small{margin:2px 0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  em{color:var(--accent-text);font-style:normal;font-weight:650}
  button.chosen{border-color:var(--accent);background:var(--accent-soft);color:var(--accent-text)}
  button:hover:enabled{border-color:var(--accent)}
  dialog{width:min(1390px,95vw);height:min(980px,91dvh);max-height:91dvh;max-width:95vw;overflow:auto;scrollbar-gutter:stable;overscroll-behavior:contain;padding:0;border-radius:14px;background:var(--bg);border:1px solid var(--border);box-shadow:0 20px 90px #0007}
  dialog::backdrop{background:#080b10a8;backdrop-filter:blur(5px)}
  .top{position:sticky;top:0;background:var(--panel);border-bottom:1px solid var(--border);padding:18px 22px 16px;z-index:2}
  .tools input,.tools select{min-width:0;color:var(--text);background-color:var(--bg);border:1px solid var(--border);border-radius:8px;padding:10px;font-size:var(--font-13)}
  .roster{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(max(306px,21em),100%),1fr));gap:14px;padding:18px 20px}
  .tabs>button{min-height:36px;font-size:var(--font-13)}
  .tabs .sync{margin-left:auto;display:inline-flex;align-items:center;gap:7px;background:transparent;border-color:transparent;color:var(--subtle);font-size:var(--font-12)}
  .tools input{flex:1 1 210px}
  .tools select{flex:0 1 auto}
  .identity{gap:13px}
  .identity .copy b{font-size:var(--font-15);letter-spacing:-.012em}
  .slot b,.identity b{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .identity .copy small,.history small{font-size:var(--font-12)}
  .marker{position:absolute;top:-7px;left:-8px;width:28px;height:28px;object-fit:contain;filter:drop-shadow(0px 1px 2px #0007)}
  .rating-row{display:flex;justify-content:space-between;align-items:center;gap:10px;margin:9px 0}
  .history{text-align:right;line-height:1.5;font-variant-numeric:tabular-nums;color:var(--text)}
  .empty-result{grid-column:1/-1;text-align:center;margin:36px auto;font-size:var(--font-14)}
  @media(max-width:800px){
    .tools{display:grid;grid-template-columns:repeat(3,minmax(0,1fr))}
    .tools input{grid-column:1/-1}
    .tabs .sync{margin-left:0}
  }
  @media(max-width:550px){
    .tools{grid-template-columns:1fr 1fr}
    .tools select:last-child{grid-column:1/-1}
    .top{position:static;padding:12px}
    .roster{padding:12px}
    .tabs .sync{padding:3px}
  }
  .tile{display:block;background:var(--panel);font-weight:400;padding:14px 16px 16px;border-radius:14px;box-shadow:0 3px 10px #00000008}
  .tile:hover{background:color-mix(in srgb,var(--accent) 4%,var(--panel))}
  .tile .grades{font-size:var(--font-12);padding:9px 0;border-top:1px solid var(--border)}
  .tile .grades span{white-space:nowrap;gap:5px}
  .tile .stats{margin-top:0;padding-top:11px;font-size:var(--font-14);gap:6px}
  .tile .stats span{gap:5px}
  .grades,.stats{margin-top:10px}.grades{font-size:var(--font-11);color:var(--subtle,var(--muted))}
  .grades span{gap:3px}
  .stats{display:grid;grid-template-columns:repeat(5,1fr);gap:3px;padding:8px 0 0;border-top:1px solid var(--border);font-weight:650}
  .stats span{display:grid;justify-items:center;gap:3px;color:var(--stat)}
  :global(:root[data-theme=light]) .stats span{color:color-mix(in srgb,var(--stat) 50%,#081729)}
  .more{text-align:center;padding:0 16px 18px}
  .slot .marker{width:25px;height:25px;top:-5px;left:-5px}
  .tools select{padding-right:30px}
  .random{max-width:1280px;margin:0 auto;padding:20px 26px 26px}
  .match-count,.picked,.record{display:flex;align-items:center;flex-wrap:wrap;gap:10px}
  .match-count b{font-size:var(--font-15)}
  .match-count span{padding:4px 10px;background:var(--accent-soft);color:var(--accent-text);border-radius:20px;font-size:var(--font-12);font-weight:550}
  .clear{padding:7px 10px;font-size:var(--font-12);background:transparent;border-color:transparent;color:var(--subtle,var(--muted))}
  .role-filter{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:6px;container:roles / inline-size;margin-top:12px}
  .header{display:grid;grid-template-columns:1fr repeat(2,calc((var(--bounds) - 6px)/2));align-items:center;gap:6px;margin-bottom:8px}
  .header>span{text-align:center;font-weight:600;font-size:var(--font-11);color:var(--subtle,var(--muted))}
  .group .header h3{margin-bottom:0}
  .thresholds{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px;margin:18px 0}
  .group{--bounds:8em;min-width:0;background:var(--panel);border-radius:14px;border:1px solid var(--border);padding:17px 22px 20px}
  .group h3{display:flex;align-items:center;gap:8px;margin-bottom:9px;letter-spacing:-.015em}
  .info{font:600 12px/16px system-ui;width:18px;text-align:center;color:var(--muted);border:1px solid var(--border);border-radius:50%;cursor:help}
  .skill-picker{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px;margin-top:10px;padding-top:14px;border-top:1px solid var(--border)}
  .skill-picker h3{grid-column:1/-1;margin-bottom:0}
  .skill-picker input,.skill-picker select{min-width:0;font-size:var(--font-12);padding:9px 11px;border:1px solid var(--border);border-radius:8px;background-color:var(--bg);color:var(--text)}
  .skill-picker select{padding-right:30px}
  .picked{gap:6px;margin-top:9px}
  .picked button{white-space:normal;padding:5px 9px;font-size:var(--font-12)}
  .result{min-height:144px;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:16px;align-items:center;
    background:linear-gradient(105deg,var(--accent-soft),var(--panel) 52%);border:1px solid var(--border);padding:16px 20px;border-radius:14px}
  .feature{min-width:0;gap:18px}
  .result[aria-busy=true] .feature{opacity:.58}
  .feature h2{line-height:1.28;margin:3px 0 6px;font-size:var(--font-20)}
  .feature small,.feature .traits{font-size:var(--font-12)}
  .record{gap:4px 12px;margin-top:7px;color:var(--accent-text);font-size:var(--font-12)}
  .no-result{padding:12px;color:var(--subtle,var(--muted))}
  .random .stats{flex:0 1 38%;padding:0 18px;border-top:0;border-inline:1px solid var(--border);font-size:var(--font-15);gap:10px;margin:0}
  .random .stats span{gap:7px}
  .actions{flex-direction:column-reverse;align-items:stretch;gap:8px}
  .actions button{min-width:145px;padding:10px 15px;border-radius:8px;font-size:var(--font-13)}
  .confirm{background:var(--accent);color:#162506;border:1px solid var(--accent);font-weight:700}
  .confirm:enabled:hover{background:color-mix(in srgb,var(--accent) 85%,white)}
  @media(min-height:980px) and (min-width:1050px){
    .random{padding-block:28px}
    .thresholds{margin-block:24px}
    .group{padding-block:24px}
    .skill-picker{padding-top:20px;margin-top:18px}
    .result{min-height:164px}
  }
  @media(max-width:1170px){
    .random{padding:16px 20px}
    .thresholds{gap:12px;margin:14px 0}
    .group{padding:14px 16px}
    .feature{gap:12px}
    .random .stats{gap:5px;padding:0 10px}
    .result{padding:13px;gap:12px}
  }
  @media(max-width:1010px){
    .group{--bounds:7em}
    .result{grid-template-columns:minmax(0,1fr)}
    .actions{flex-direction:row;justify-content:flex-end}
    .random .stats{border-right:0;flex-basis:40%}
    .group{padding:12px}
    .random{padding:12px}
  }
  @media(max-width:850px){
    .thresholds{grid-template-columns:minmax(0,1fr)}
    .role-filter{grid-template-columns:repeat(4,minmax(0,1fr))}
    .feature{flex-wrap:wrap}
    .random .stats{border:0;flex:1 0 100%;padding:8px 0}
    .actions{display:grid;grid-template-columns:1fr 1fr}
    .actions button{min-width:0;padding:9px 4px}
  }
  @media(max-height:820px){
    .random{padding-block:10px}
    .role-filter{margin-top:6px}
    .header{margin-bottom:3px}
    .thresholds{margin:10px 0}
    .group{padding-block:10px}
    .group h3{margin-bottom:3px}
    .skill-picker{padding-top:9px;margin-top:7px}
    .result{min-height:126px;padding-block:10px}
  }
</style>
