<script lang="ts">
  import {onMount} from 'svelte';
  import {api} from '../api';
  import {opponentProvider} from '../data/advisor-download';
  import {skillName,type ReferenceData} from '../data/reference';
  import {strategyNames,uid,type Team,type TeamFilters,type TeamRotation,type TeamMember} from '../sandbox/model';
  import {statColors} from '../sandbox/stat-colors';
  import AceRange,{type Distribution} from './AceRange.svelte';
  import Portrait from './SimulatorPortrait.svelte';
  import SimSymbol from './SimSymbol.svelte';

  export let reference:ReferenceData;
  export let token:string;
  export let courseId:number;
  export let target:Team;
  export let close:()=>void;
  export let choose:(team:Team,members:TeamMember[])=>void;
  type Trio={index:number;runners:TeamMember[];record?:number[]};
  type Source={event:string;course:number;label:string;saved:boolean};
  type Page={teams:Trio[];count:number;digest?:string;local?:boolean;snapshot?:string;hasRecords?:boolean;charts?:Record<string,Distribution>;skillIds?:number[]};
  const empty=():TeamFilters=>({style:0,skills:[],maximums:{}});
  const stats=['speed','stamina','power','guts','wisdom'] as const;
  const ranges=[...stats,'team','personal','races'] as const;
  const labels=['Speed','Stamina','Power','Guts','Wit','Team win %','Runner win %','Races'];
  const styles=['Any strategy',...strategyNames.slice(1),'Debuffer'];
  let dialog:HTMLDialogElement,sources:Source[]=[],event='',mode:TeamRotation['mode']=target.rotation?.mode??'mixed';
  let filters=structuredClone(target.rotation?.filters??empty()),query='',offset=0;
  let page:Page|undefined,charts:Page['charts'],skillIds:number[]=[],error='',waiting=true,transfer='',progress='';
  let delay:ReturnType<typeof setTimeout>,version=0,chartKey='',pending=Promise.resolve();
  $: source=sources.find(s=>s.event===event);
  $: options=skillIds.map(id=>({id,name:skillName(reference,id)})).sort((a,b)=>a.name.localeCompare(b.name));
  $: offered=options.filter(s=>!filters.skills.includes(s.id)&&s.name.toLowerCase().includes(query.trim().toLowerCase()));
  const name=(p:TeamMember)=>reference.metadata.characters[p.uma.charaId]??String(p.uma.charaId);
  const role=(p:TeamMember)=>styles[p.debuffer?6:p.strategy===1&&p.uma.skills.some(s=>s.id===202051)?5:p.strategy];
  const rate=(r:number[],col:number)=>(100*r[col]/r[0]).toFixed(1)+'%';
  function select(trio:Trio,rotate=false){
    if(!page?.digest||waiting)return;
    const data={event,digest:page.digest};
    const team={id:target.id,name:target.name};
    choose(rotate?{...team,rotation:{...data,mode,filters}}:{...team,pick:{...data,index:trio.index}},trio.runners);
  }
  async function poll(id:string,stop=false){
    try{
      const result=await api<{done?:number;total?:number}>('advisor/download',{id,stop},token);
      if(id===transfer&&result.total)progress=result.done+' / '+result.total+' pages';
    }catch{/* The main request reports download errors. */}
  }
  async function load(request:number,refresh=false,random=false){
    if(request!==version)return;
    const key=event+'-'+filters.style;
    const id=refresh?uid():'';
    transfer=id;progress='';
    const timer=id?setInterval(()=>void poll(id),1000):undefined;
    try{
      const next=await api<Page>(refresh?'advisor/simulator-refresh':'advisor/simulator-teams',
        {id,event,filters,mode,offset,random,charts:key!==chartKey||refresh,digest:page?.digest},token);
      if(request!==version)return;
      if(next.charts){charts=next.charts;skillIds=next.skillIds??[];chartKey=key;}
      waiting=false;
      if(random&&next.teams.length&&next.digest===page?.digest){select(next.teams[0]);return;}
      page=next;
      if(refresh)sources=sources.map(s=>s.event===event?{...s,saved:true}:s);
    }catch(e){if(request===version){error=String(e);if(!refresh&&page)page={...page,count:0,teams:[]};}}
    finally{clearInterval(timer);if(request===version){waiting=false;transfer='';}}
  }
  function search(start=0,refresh=false,random=false){
    const request=++version;
    clearTimeout(delay);offset=start;waiting=true;error='';
    // Serialize requests so a slider drag cannot contend for the Advisor lock.
    delay=setTimeout(()=>pending=pending.then(()=>load(request,refresh,random)),refresh||random?0:150);
  }
  function reset(){
    filters=empty();mode='mixed';query='';search();
  }
  function changeSource(){
    page=undefined;charts=undefined;chartKey='';skillIds=[];reset();
  }
  function bound(k:typeof ranges[number],upper:boolean,n:number|undefined){
    if(upper){if(n===undefined)delete filters.maximums[k];else filters.maximums[k]=n;}
    else filters[k]=n;
    search();
  }
  onMount(()=>{
    dialog.showModal();
    api<{sources:Source[]}>('advisor/simulator-teams',{},token).then(result=>{
      if(!dialog.open)return;
      sources=result.sources;
      event=target.rotation?.event??sources.find(s=>s.saved&&s.course===courseId)?.event??sources.find(s=>s.saved)?.event??sources.find(s=>s.course===courseId)?.event??sources[0].event;
      search();
    }).catch(e=>{error=String(e);waiting=false;});
    return ()=>{version++;clearTimeout(delay);if(transfer)void poll(transfer,true);};
  });
</script>

<dialog bind:this={dialog} aria-label="Add opponent team" onclose={close}>
  <header><h2>{opponentProvider} <span>· {target.name}</span></h2><button aria-label="Close team picker" onclick={close}>×</button></header>
  <div class="source">
    <select aria-label="Opponent event" bind:value={event} disabled={!!transfer} onchange={changeSource}>
      {#each sources as s}<option value={s.event}>{s.event.toUpperCase()} · {s.label}{s.saved?' · Saved':''}</option>{/each}
    </select>
    {#if transfer}<button onclick={()=>poll(transfer,true)}>Cancel download</button><small>{progress}</small>
    {:else}<button disabled={waiting||!event} onclick={()=>search(0,true)}>{page?.digest?'Refresh':'Download teams'}</button>{/if}
    {#if page?.snapshot}<small>{page.local?'Local import · ':''}{page.snapshot}</small>{/if}
  </div>
  {#if source&&source.course!==courseId}<small class="note">Different course · Runners keep their original distance, surface and strategy grades.</small>{/if}
  {#if error}<p role="alert">{error}</p>{/if}
  {#if page?.digest}
  <div class="body">
    <fieldset disabled={!!transfer}>
      <div class="row"><b>Filters</b><button onclick={reset}>Reset</button></div>
      <div class="pair">
        <select aria-label="Rank band" bind:value={mode} onchange={()=>search()}><option value="mixed">All ranks</option><option value="strong">Upper half</option><option value="reserve">Lower half</option></select>
        <select aria-label="Strategy or role" bind:value={filters.style} onchange={()=>search()}>{#each styles as style,i}<option value={i}>{style}</option>{/each}</select>
      </div>
      <small>One runner must match all runner filters.</small>
      <div class="bounds"><span>Stats &amp; record</span><span>Min</span><span>Max</span></div>
      {#each ranges as k,i}
        <AceRange label={labels[i]} icon={i<5?k:''} color={statColors[k as keyof typeof statColors]??'#72c9c0'}
          percent={i===5||i===6} disabled={i>=5&&!page.hasRecords} distribution={charts?.[k]}
          low={filters[k]} high={filters.maximums[k]} change={(upper,n)=>bound(k,upper,n)}/>
      {/each}
      <h3>Required skills</h3>
      <div class="pair"><input type="search" aria-label="Find skill" placeholder="Find skill" bind:value={query}/>
      <select disabled={filters.skills.length>=50} aria-label="Require skill" value="" onchange={e=>{const id=Number(e.currentTarget.value);if(id){filters.skills=[...filters.skills,id];query='';search();}e.currentTarget.value='';}}>
        <option value="">Add skill…</option>{#each offered as s}<option value={s.id}>{s.name}</option>{/each}
      </select></div>
      {#each filters.skills as id}<button class="chip" onclick={()=>{filters.skills=filters.skills.filter(x=>x!==id);search();}}>{skillName(reference,id)} ×</button>{/each}
    </fieldset>
    <section>
      <div class="row"><b aria-live="polite">{waiting?'Searching…':page.count.toLocaleString()+' teams'}</b>
        <button disabled={waiting||offset===0} onclick={()=>search(offset-8)}>Previous</button>
        <span>{offset/8+1} / {Math.max(1,Math.ceil(page.count/8))}</span>
        <button disabled={waiting||offset+8>=page.count} onclick={()=>search(offset+8)}>Next</button>
      </div>
      {#if !page.count&&!waiting}<p>No teams match. Try a wider range.</p>{/if}
      <div class="list">
        {#each page.teams as trio}
          {@const record=trio.record}
          <button class="trio" disabled={waiting} onclick={()=>select(trio)}>
            <span class="line"><b>Team #{(trio.index+1).toLocaleString()}</b>{#if record}<small>{rate(record,1)} wins · {record[0].toLocaleString()} races</small>{/if}<strong>Pick team →</strong></span>
            {#each trio.runners as p,i}
              <span class="runner" title={reference.metadata.outfits[p.uma.cardId]+' · '+p.uma.skills.map(s=>skillName(reference,s.id)).join(', ')}>
                <Portrait uma={p.uma} size={34}/>
                <span class="name">{name(p)}<small>{role(p)}{record?' · '+rate(record,2+i):''} · {p.uma.skills.length} skills</small></span>
                <span class="stats">{#each stats as k}<span title={k} style:color={statColors[k]}>{p.uma.stats[k]}</span>{/each}</span>
              </span>
            {/each}
          </button>
        {/each}
      </div>
    </section>
  </div>
  <footer>
    <button disabled={waiting||!page.count} onclick={()=>search(0,false,true)}><SimSymbol name="shuffle" size={17}/> Random once</button>
    <button class="primary" disabled={waiting||!page.count} onclick={()=>page&&select(page.teams[0],true)}><SimSymbol name="shuffle" size={17}/> Random each race</button>
  </footer>
  {:else if !error}<p role="status">{transfer?'Downloading teams…':waiting?'Loading teams…':'No saved teams for this event.'}</p>{/if}
</dialog>
<style>
  dialog{width:min(1090px,96vw);max-width:none;max-height:94dvh;padding:0;border:1px solid var(--border);border-radius:16px;background:var(--panel);color:var(--text);box-shadow:0 24px 76px #0006;--bounds:126px}
  dialog[open]{display:flex;flex-direction:column}
  dialog::backdrop{background:#060a12b8;backdrop-filter:blur(4px)}
  header,footer,.source,.row,.line,.runner,footer button{display:flex;align-items:center;gap:10px}
  header,footer,.source{padding:12px 20px;flex-wrap:wrap}
  header,.source{border-bottom:1px solid var(--border)}
  header button{font-size:21px;padding:2px 10px}
  h2{font-size:20px;margin:0 auto 0 0}h3{font-size:14px;margin:16px 0 8px}
  small,h2 span,.bounds{color:var(--muted);font-size:12px}
  h2 span{font-size:16px}
  .note{padding:8px 20px;background:var(--accent-soft);color:var(--accent-text)}
  p{padding:12px 20px}p[role=alert]{color:#ee887a;margin:0}
  input,select{min-width:0;max-width:100%;width:100%;font-size:13px;padding:8px}
  .source select{width:auto}
  .body{display:grid;grid-template-columns:minmax(350px,.9fr) minmax(430px,1.1fr);min-height:0}
  fieldset,section{overflow:auto;min-width:0;padding:0 16px 16px;margin:0;border:0}
  fieldset{border-right:1px solid var(--border)}
  .pair{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:6px}
  .row{position:sticky;top:0;z-index:3;background:var(--panel);padding:12px 0;font-size:13px}
  .row button,.chip{font-size:12px;padding:5px 9px}
  .row b,.line b{margin-right:auto;font-size:15px}
  .bounds{display:grid;grid-template-columns:1fr 66px 60px;text-align:center;padding-top:16px}
  .bounds span:first-child{text-align:left;font-weight:bold}
  .list{display:grid;gap:10px}
  .trio{display:grid;justify-content:stretch;justify-items:stretch;gap:3px;text-align:left;padding:10px 13px;font-size:13px;background:var(--bg)}
  .trio>*{width:100%}
  .trio:hover{border-color:var(--accent);background:var(--accent-soft)}
  .line{border-bottom:1px solid var(--border);padding-bottom:7px;margin-bottom:3px;flex-wrap:wrap}
  .line strong{color:var(--accent-text)}
  .name{flex:1;min-width:0}.name small{display:block;font-weight:400}
  .stats{display:grid;grid-template-columns:repeat(5,1fr);text-align:right;font-variant-numeric:tabular-nums;gap:9px}
  footer{justify-content:flex-end;border-top:1px solid var(--border)}
  @media(max-width:850px){
    .body{display:block;overflow:auto}
    fieldset,section{overflow:visible}
    .runner{flex-wrap:wrap}.stats{width:100%;text-align:center}
    header,footer,.source{padding:8px 10px}
    footer button{font-size:12px;padding:8px;gap:4px}
  }
</style>
