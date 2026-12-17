<script lang="ts">
  import AdvisorRole,{roleColors,roleLabels} from './AdvisorRole.svelte';
  import {packSlots} from '../data/advisor-solo';

  export let slots:number[];
  export let allyCount:number;
  export let strategy:number;
  export let disabled:boolean;
  const names=['Auto','Front Runner','Pace Chaser','Late Surger','End Closer','Runaway'];
  let current=0;
  $: rivals=slots.length-allyCount;
  $: trios=rivals%3===0&&allyCount===2;
  $: teams=[{label:allyCount?'Your team':'Your runner',start:-1,count:allyCount+1},
    ...Array.from({length:Math.ceil(rivals/3)},(_,j)=>({
      label:trios?'Rival team '+(j+1):rivals<=3?'Rivals':'Rivals '+(j*3+1)+(rivals>j*3+1?'–'+Math.min(j*3+3,rivals):''),
      start:allyCount+j*3,count:Math.min(3,rivals-j*3)
    }))];
  $: caption=(slot:number)=>slot<allyCount?'Teammate '+(slot+1):
    trios?'Rival team '+(Math.floor((slot-allyCount)/3)+1)+' · runner '+((slot-allyCount)%3+1):'Rival '+(slot-allyCount+1);
  $: fixed=slots.filter(Boolean).length;
  $: if(current>=slots.length)current=slots.length-1;

  function set(code:number){
    slots[current]=code;
    if(code) {
      const next=slots.findIndex((s,i)=>i>current&&s===0);
      if(next>=0)current=next;
    }
  }
</script>

<details>
  <summary>Set runner strategies <strong>{fixed?fixed+' of '+slots.length+' set':'Auto'}</strong></summary>
  <div class="layout">
    <div class="teams" class:two={teams.length===2}>
      {#each teams as team}
        <div class="trio" role="group" aria-label={team.label}>
          <span>{team.label}</span>
          {#each Array(team.count) as _,pos}
            {@const slot=team.start+pos}
            {@const code=slot<0?strategy:slots[slot]}
            <button type="button" disabled={disabled||slot<0} class:focal={slot<0}
              aria-label={(slot<0?'Your runner':caption(slot))+' · '+names[code]} title={names[code]}
              aria-pressed={slot>=0&&current===slot} onclick={()=>current=slot}>
              {#if code>0&&code<5}
                <img src={'./icons/strategy-'+code+'.webp'} alt="" draggable="false"/>
              {:else if code===5}
                <svg width="20" height="18" viewBox="0 0 24 24" fill="none" stroke={roleColors[4]} stroke-width="2.4"
                  stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="m2 6 5 6-5 6m7-12 5 6-5 6m7-12 5 6-5 6"/>
                </svg>
              {/if}
              {slot<0?'You':code?roleLabels[code]:'Auto'}
            </button>
          {/each}
        </div>
      {/each}
    </div>
    <div class="tools">
      <b aria-live="polite">{caption(current)}</b>
      <button class="reset" type="button" disabled={disabled||!fixed} onclick={()=>{slots=packSlots(null,slots.length+1);current=0}}>Reset to Auto</button>
    </div>
    <div class="picker" role="group" aria-label={'Choose strategy for '+caption(current)}>
      {#each [0,5,1,2,3,4] as code}
        {#if code===0}
          <button type="button" {disabled} aria-pressed={slots[current]===0} onclick={()=>set(0)}>Auto</button>
        {:else}
          <AdvisorRole {code} trialIcon={code!==5} title={names[code]} ariaLabel={'Set '+names[code]}
            pressed={slots[current]===code} pick={()=>set(code)} {disabled}/>
        {/if}
      {/each}
    </div>
  </div>
</details>

<style>
  details{margin:11px 0 2px;font-size:var(--font-12);container-type:inline-size}
  summary{padding:3px 0;color:var(--accent-text);cursor:pointer;font-weight:600}
  summary:hover,summary:focus-visible{text-decoration:underline}
  strong{font-weight:500;color:var(--subtle);margin-left:7px}
  .layout{padding:10px 13px;margin-top:6px;border:1px solid var(--border);border-radius:12px;background:var(--panel)}
  .teams{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
  .teams.two{grid-template-columns:repeat(2,minmax(0,1fr))}
  .trio{display:grid;gap:5px;grid-template-columns:repeat(3,minmax(0,1fr))}
  .trio span{color:var(--subtle);grid-column:1/-1;font-weight:550;margin:2px 0}
  .trio button,.picker>button{padding:6px 4px;gap:3px;display:flex;min-height:34px;font-size:var(--font-11);font-weight:600}
  .trio button{flex-direction:column;border-radius:9px;min-height:53px}
  .focal:disabled{background:var(--panel);opacity:1;color:var(--subtle);cursor:default}
  .trio img{width:19px;height:19px}
  .trio button[aria-pressed=true],.picker>button[aria-pressed=true]{background:var(--accent-soft);border-color:var(--accent-text);color:var(--accent-text)}
  .tools{display:flex;align-items:center;justify-content:space-between;margin-top:9px;gap:5px}
  .tools b{font-weight:580}
  .reset{color:var(--subtle);background:transparent;font-size:var(--font-11);border:none;padding:3px}
  .reset:hover:not(:disabled){color:var(--accent-text)}
  .picker{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:5px;margin-top:5px}
  @container(max-width:44em){
    .teams,.teams.two{grid-template-columns:1fr;gap:6px}
    .trio{grid-template-columns:1.3fr repeat(3,1fr);align-items:center}
    .trio span{grid-column:1}
    .trio button{min-height:34px;flex-direction:row}
    .picker{grid-template-columns:repeat(3,minmax(0,1fr))}
  }
  @container(max-width:27em){.trio{grid-template-columns:repeat(3,1fr)}.trio span{grid-column:1/-1}}
</style>
