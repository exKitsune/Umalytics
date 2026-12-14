<script module lang="ts">
  export type Ace={
    races?:number;wins?:number;teamWins?:number;key:string;cardId:number;charaId:number;score?:number;team?:number;running?:number;
    distance:string;surface:string;style:number;aptitude:string;skills:number;stats:Record<string,number>;
  };
</script>
<script lang="ts">
  import {opponentProvider} from '../data/advisor-download';
  import {dismissDialog} from '../ui/dismiss-dialog';
  import {rating} from '../data/career-display';
  import {skillName,type ReferenceData} from '../data/reference';
  import {api} from '../api';
  import Portrait from './SimulatorPortrait.svelte';
  import GameIcon from './GameIcon.svelte';
  export let reference:ReferenceData;
  export let token='';
  export let digest='';
  export let skillIds:number[]=[];
  export let hasRecords=false;
  export let roster:Ace[];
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
  const styles=['Any','Front','Pace','Late','End','Runaway','Debuffer'];
  const role=(v:Ace)=>v.style===6?'Debuffer · '+styles[v.running??0]:styles[v.style];
  const stats=['speed','stamina','power','guts','wisdom'];
  const colors=['#58b6ec','#fa8581','#eab65e','#e78bce','#80ce94'];
  const name=(v:Ace)=>reference.metadata.characters[v.charaId]??String(v.charaId);
  const outfit=(v:Ace)=>reference.metadata.outfits[v.cardId]??'';
  let dialog:HTMLDialogElement,slot=0,search='',strategy=0,source='mine',order='fit',limit=36;
  let preview:Ace|undefined;
  let count=0,waiting=false,drawError='',sequence=0,delay:number;
  type Limits=Record<string,number|undefined>;
  const previousFilters:Record<number,{style:number;skills:number[];minimums:Limits;digest:string}>={};
  let skills:number[]=[],skillQuery='',minimums:Limits={};
  const filterNames=['personal','team','races',...stats];
  const labels=['Runner WR %','Team WR %','Races','Speed','Stamina','Power','Guts','Wit'];
  const rate=(wins:number|undefined,n:number)=>((wins??0)*100/n).toFixed(1)+'%';
  $: catalog=skillIds.map(id=>({id,label:skillName(reference,id)})).sort((a,b)=>a.label.localeCompare(b.label));
  $: suggestions=catalog.filter(s=>!skills.includes(s.id)&&s.label.toLowerCase().includes(skillQuery.trim().toLowerCase()));
  $: selectedFilters={...minimums,skills,style:strategy};
  $: if(source==='guest'&&digest&&dialog?.open)requestDraw(selectedFilters,slot,digest);
  function resetFilters(){
    skills=[];minimums={};skillQuery='';
  }
  const fit=(v:Ace)=>Number('SA'.includes(v.distance))+Number('SA'.includes(v.surface));
  const origin=(v:Ace)=>v.team==null?v.score?.toLocaleString()+' rating':
    v.races?rate(v.wins,v.races)+' runner · '+rate(v.teamWins,v.races)+' team':dataset+' · Guest';
  $: pool=new Map([...roster,...guests].map(v=>[v.key,v]));
  $: lineup=[pool.get(allies[0]),pool.get(allies[1])];
  $: other=lineup[1-slot];
  $: eligible=(v:Ace)=>v.charaId!==runner&&v.charaId!==other?.charaId&&(v.team==null||v.team!==other?.team);
  $: options=roster.filter(v=>eligible(v)&&(!strategy||v.style===strategy)&&
    (name(v)+' '+outfit(v)+' '+(rating(v.score)?.label??'')).toLowerCase().includes(search.trim().toLowerCase()))
    .sort((a,b)=>(order==='fit'?fit(b)-fit(a):order==='name'?name(a).localeCompare(name(b)):0)||(b.score??0)-(a.score??0));
  $: if(!digest&&source==='guest'){preview=undefined;count=0;waiting=false}
  $: if(disabled&&dialog?.open)dialog.close();
  function open(i:number){
    slot=i;source=roster.length&&lineup[i]?.team==null?'mine':'guest';preview=undefined;
    search='';strategy=0;limit=36;order='fit';dialog.showModal();dialog.scrollTop=0;
    resetFilters();
    const saved=previousFilters[slot];
    if(saved&&saved.digest===digest){
      minimums={...saved.minimums};skills=saved.skills;
      if(source==='guest')strategy=saved.style;
    }
  }
  function choose(v:Ace){
    if(disabled||!eligible(v))return;
    if(v.team!=null){
      if(!pool.has(v.key))guests=[...guests,v];
      previousFilters[slot]={style:strategy,skills,minimums:{...minimums},digest};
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
    cancelDraw();
    const seq=sequence;
    drawError='';waiting=true;count=0;
    delay=window.setTimeout(async()=>{
      try{
        const response=await api<{count:number;guest?:Ace}>('advisor/guest',{
          field,filters,previous,other:allies[1-index]??''
        },token);
        if(seq!==sequence)return;
        preview=response.guest;count=response.count;
      }catch(e){if(seq===sequence)drawError=String(e)}
      finally{if(seq===sequence)waiting=false}
    },again?0:140);
  }
</script>

<section class="aces">
  <div class="line"><h3>{rotating?'Teammates':'Team aces'}</h3>
    {#if rotating}
      <small title="Open slots draw teammates from a different team than your rivals. Each build gets the same lineup per race.">Optional · Empty slots rotate each race</small>
    {:else}<small>{lineup.filter(Boolean).length} / 2</small>{/if}
  </div>
  {#each lineup as ace,i}
    <div class="seat">
    <button type="button" class="slot" {disabled} aria-label={'Choose ace '+(i+1)+(ace?' · '+name(ace):rotating?' · Rotating':'')} onclick={()=>open(i)}>
      {#if ace}
        <div class="portrait"><Portrait uma={ace} size={54}/><span class="position">{i+1}</span></div>
        <div class="copy"><b>{name(ace)}</b><small>{origin(ace)}</small>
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
      <button class:chosen={source==='mine'} onclick={()=>switchSource('mine')}>My veterans · {roster.length}</button>
      <button class:chosen={source==='guest'} onclick={()=>switchSource('guest')}>Random · {local?'Local import':opponentProvider}</button>
    </div>
    {#if source==='mine'}
      <div class="tools">
        <input type="search" aria-label="Search veterans" placeholder="Name, outfit or rank" bind:value={search} oninput={()=>limit=36}/>
        <select aria-label="Veteran strategy" bind:value={strategy} onchange={()=>limit=36}>
          {#each styles.slice(0,6) as text,i}<option value={i}>{i?text:'All strategies'}</option>{/each}
        </select>
        <select aria-label="Sort veterans" bind:value={order}><option value="fit">{distance} · {surface} fit</option><option value="rating">Rating</option><option value="name">Name</option></select>
      </div>
    {/if}
  </div>
  {#if source==='mine'}
    <div class="roster">
      {#each options.slice(0,limit) as v (v.key)}
        <button class="tile" class:chosen={allies[slot]===v.key} onclick={()=>choose(v)} title={outfit(v)}>
          <div class="identity"><Portrait uma={v} size={56}/><div class="copy">
            <b>{name(v)}</b><small>{outfit(v)}</small><strong>{rating(v.score)?.label??''} {v.score?.toLocaleString()}</strong> · {v.skills} skills
          </div></div>
          <div class="grades">
            {#each [[styles[v.style],v.aptitude],[distance,v.distance],[surface,v.surface]] as pair}
              <span>{pair[0]}<GameIcon name={'rank-'+pair[1]} size={18}/></span>
            {/each}
          </div>
          <div class="stats">{#each stats as key,i}<span style:color={colors[i]} title={key}><GameIcon name={'stat-'+key} size={15}/>{v.stats[key]}</span>{/each}</div>
        </button>
      {:else}<p>No eligible veterans match.</p>{/each}
    </div>
    {#if options.length>limit}<div class="more"><button onclick={()=>limit+=36}>Show more · {options.length-limit} left</button></div>{/if}
  {:else}
    <div class="random">
      <div class="line"><b>{dataset} · {waiting?'Searching…':count.toLocaleString()+' eligible runners'}</b>
        <button class="clear" onclick={()=>{strategy=0;resetFilters()}}>Reset filters</button>
      </div>
      <div class="tabs">
        {#each styles as text,i}<button class:chosen={strategy===i} aria-pressed={strategy===i}
          onclick={()=>strategy=i}>{text}</button>{/each}
      </div>
      <div class="thresholds">
        {#each filterNames as key,i}
          <label>{labels[i]}
            <input aria-label={'Minimum '+labels[i]} type="number" min="0" max={i<2?100:i===2?10000000:9999} step={i<2?0.1:1}
              placeholder="Min" disabled={i<3&&!hasRecords} bind:value={minimums[key]}/>
          </label>
        {/each}
      </div>
      {#if digest&&!hasRecords}<small>Win records are unavailable in this snapshot.</small>{/if}
      <div class="skill-picker">
        <label>Required skills
          <input type="search" aria-label="Find required skill" autocomplete="off" placeholder="Search skills" bind:value={skillQuery}/>
        </label>
        <select aria-label="Add required skill" value="" onchange={e=>{
          const id=Number(e.currentTarget.value);if(id&&!skills.includes(id))skills=[...skills,id];
          e.currentTarget.value='';skillQuery='';
        }}>
          <option value="" disabled>{suggestions.length?'Add skill · '+suggestions.length:'No matching skills'}</option>
          {#each suggestions as s}<option value={s.id}>{s.label}</option>{/each}
        </select>
        {#each skills as id}
          <button class="chosen" aria-label={'Remove '+skillName(reference,id)} onclick={()=>skills=skills.filter(i=>i!==id)}>{skillName(reference,id)} ×</button>
        {/each}
      </div>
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
        </div>
        <div class="stats">{#each stats as key,i}<span style:color={colors[i]} title={key}><GameIcon name={'stat-'+key} size={23}/>{v.stats[key]}</span>{/each}</div>
      {:else}
        <div class="no-result" role="status">{waiting?'Searching…':drawError||(!digest?'Choose Download now under Filters to load guest aces.':'No runners match. Try easing a minimum or removing a skill.')}</div>
      {/if}
      <div class="actions">
        <button disabled={waiting||count<2} onclick={()=>requestDraw(selectedFilters,slot,digest,true)}>Draw again</button>
        <button class="chosen" disabled={!preview} onclick={()=>preview&&choose(preview)}>Use as ace {slot+1}</button>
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
  .seat{display:flex;min-width:0;gap:4px;margin-top:9px}
  .slot{min-height:78px;justify-content:flex-start;padding:8px;gap:6px}
  .unpin{padding:5px 7px;color:var(--subtle);background:transparent}
  .unpin:hover{color:var(--text);background:var(--accent-soft)}
  .portrait{position:relative;line-height:0}.portrait .position{position:absolute;bottom:0;left:0;background:var(--accent);color:#152005;border-radius:6px;font:700 11px/18px system-ui;width:18px;height:18px;text-align:center}
  .slot-grades{display:flex;gap:2px 7px;flex-wrap:wrap}.slot-grades span{white-space:nowrap}
  .arrow{margin-left:auto;color:var(--subtle,var(--muted));width:15px;flex:none}
  .empty{width:46px;line-height:46px;text-align:center;border:1px dashed var(--border);border-radius:50%;color:var(--accent-text);font-size:22px}
  .copy{min-width:0;flex:1}.copy b{font-size:var(--font-13);display:block;overflow-wrap:anywhere}
  .copy small{margin:2px 0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  em,strong{color:var(--accent-text);font-style:normal;font-weight:650}
  button.chosen{border-color:var(--accent);background:var(--accent-soft);color:var(--accent-text)}
  button:hover:enabled{border-color:var(--accent)}
  dialog{width:min(916px,94vw);height:min(652px,86dvh);max-height:86dvh;overflow:auto;scrollbar-gutter:stable;overscroll-behavior:contain;padding:0;border-radius:14px;background:var(--bg);border:1px solid var(--border);box-shadow:0 20px 90px #0007}
  dialog::backdrop{background:#080b10a8;backdrop-filter:blur(5px)}
  .top{position:sticky;top:0;z-index:1;background:var(--panel);padding:18px 20px;border-bottom:1px solid var(--border)}
  .tools input,.tools select{min-width:0;color:var(--text);background:var(--bg);border:1px solid var(--border);border-radius:6px;padding:9px;font-size:var(--font-12)}
  .tools input{flex:1 1 155px}
  .roster{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(245px,100%),1fr));gap:10px;padding:16px}
  .tile{display:block;background:var(--panel);font-weight:400}
  .grades,.stats{margin-top:10px}.grades{font-size:var(--font-11);color:var(--subtle,var(--muted))}
  .grades span{gap:3px}
  .stats{display:grid;grid-template-columns:repeat(5,1fr);gap:3px;padding:8px 0 0;border-top:1px solid var(--border);font-weight:650}
  .stats span{display:grid;justify-items:center;gap:3px}
  .more{text-align:center;padding:0 16px 18px}
  .random{max-width:810px;margin:0 auto;padding:12px 20px}
  .clear{padding:3px 8px;font-size:var(--font-11)}
  .thresholds{display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:6px;margin:14px 0 8px}
  .random label{display:grid;gap:4px;color:var(--subtle,var(--muted));font-size:var(--font-11);min-width:0}
  .random input,.random select{font-size:var(--font-12);padding:7px;min-width:0;border:1px solid var(--border);border-radius:6px;color:var(--text);background-color:var(--panel)}
  .random select{padding-right:28px;max-width:100%}
  .random input:disabled{opacity:.45}
  .skill-picker,.record{display:flex;gap:6px;align-items:flex-end;flex-wrap:wrap}
  .skill-picker label{flex:1 1 135px}
  .skill-picker select{flex:1 1 175px}
  .skill-picker button{padding:7px;font-size:var(--font-12)}
  .record{gap:14px;margin-top:6px;color:var(--accent-text);align-items:center}
  .no-result{min-height:190px;display:grid;place-content:center;color:var(--subtle,var(--muted))}
  @media(max-width:820px){.thresholds{grid-template-columns:repeat(4,minmax(0,1fr))}}
  .random .tabs{display:grid;grid-template-columns:repeat(7,1fr);gap:5px}
  .random .tabs button{padding:9px 4px}
  .random .stats{margin:8px 0}
  .random .actions{padding-top:14px;border-top:1px solid var(--border)}
  .tools select{padding-right:30px}
  @media(max-width:740px){.random .tabs{grid-template-columns:repeat(4,1fr)}}
  .feature h2{line-height:1.28;margin:4px 0 10px;font-size:var(--font-20)}.feature{margin-top:14px;padding:12px 16px;min-height:124px;background:linear-gradient(105deg,var(--accent-soft),var(--panel));border-radius:10px;gap:20px}
  .random .stats{border:0;font-size:var(--font-16)}.actions{margin-top:12px;justify-content:flex-end}
</style>
