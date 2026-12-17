<script lang="ts">
  import {packChoices,riskChoices,strengthChoices,type Strength,resizeSlots,defaultAllies,minField,maxField,type Pack,type Risk} from '../data/advisor-solo';
  import AdvisorSoloLineup from './AdvisorSoloLineup.svelte';
  export let slots:number[];
  export let allyCount:number;
  export let strategy:number;
  export let pack:Pack;
  export let risk:Risk;
  export let strength:Strength;
  export let disabled:boolean;
  $: size=slots.length+1;
  $: assigned=slots.every(Boolean);
  $: options=assigned?packChoices.slice(0,1):packChoices;
  $: permitted=defaultAllies(size);

  function resize(next:number,allies=Math.min(allyCount,defaultAllies(next))){
    if(!Number.isInteger(next)||next<minField||next>maxField||allies>defaultAllies(next))return;
    slots=resizeSlots(slots,allyCount,next,allies);
    allyCount=allies;
  }
</script>

<div class="solo-options">
  <div role="group" aria-label="Expected field size">
    <span title="Includes your runner, your teammates and every rival.">Expected field size <small>Including you</small></span>
    <div class="field">
      <nav aria-label="Common field sizes">
        {#each [6,9,12,18] as n}
          <button type="button" {disabled} aria-pressed={size===n} aria-label={n+' runners'} onclick={()=>resize(n)}>{n}</button>
        {/each}
      </nav>
      <div class="count">
        <button type="button" aria-label="Remove a runner" disabled={disabled||size<=minField} onclick={()=>resize(size-1)}>−</button>
        <input type="number" min={minField} max={maxField} step="1" {disabled} aria-label="Total runners"
          value={size} onchange={e=>{resize(e.currentTarget.valueAsNumber);e.currentTarget.value=String(slots.length+1)}}
          onkeydown={e=>{if(e.key==='Enter'){e.preventDefault();e.currentTarget.blur()}}}/>
        <button type="button" aria-label="Add a runner" disabled={disabled||size>=maxField} onclick={()=>resize(size+1)}>+</button>
      </div>
    </div>
  </div>
  <div role="group" aria-label="Teammates">
    <span>Teammates <small>{size-1-allyCount} {size-1-allyCount===1?'rival':'rivals'}</small></span>
    <nav aria-label="Number of teammates">
      {#each [0,1,2] as n}
        <button type="button" disabled={disabled||n>permitted} aria-pressed={n===allyCount}
          aria-label={n+' teammate'+(n===1?'':'s')} onclick={()=>resize(size,n)}>{n===0?'None':n}</button>
      {/each}
    </nav>
  </div>
  <div role="group" aria-label="Expected pack">
    <span>{!assigned&&slots.some(Boolean)?'Auto strategy mix':'Expected pack'}</span>
    <nav aria-label="Pack assumptions">
      {#each options as [key,label,help],i}
        <button type="button" {disabled} aria-pressed={assigned||pack===key}
          title={assigned?'Using your selected strategies.':help} onclick={()=>{if(!assigned)pack=key}}>
          <svg width="18" height="16" viewBox="0 0 18 16" aria-hidden="true">
            {#each [0,1,2] as j}
              <path d={'M'+[[4,8,1],[9,6,10],[1,5,2]][i][j]+' '+(3+5*j)+'h6'} stroke-width="2.4"/>
            {/each}
          </svg>
          {assigned?'Your lineup':label}
        </button>
      {/each}
    </nav>
  </div>
  <div role="group" aria-label="Field strength">
    <span title="Estimates how the other runners’ stats, skills and evolutions change your opportunities to lead, pass or find space.">Field strength <small>Compared with you</small></span>
    <nav aria-label="Field strength choices">
      {#each strengthChoices as [key,label,help],i}
        <button type="button" {disabled} aria-pressed={strength===key} title={help} onclick={()=>strength=key}>
          <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
            {#each [0,1,2] as j}
              <path d={'M'+(3+5*j)+' 13V'+(10-4*j)} stroke-width="2.8" opacity={j>i ? .27 : 1}/>
            {/each}
          </svg>
          {label}
        </button>
      {/each}
    </nav>
  </div>
  <div role="group" aria-label="Risk preference">
    <span>Priority</span>
    <nav aria-label="Build priorities">
      {#each riskChoices as [key,label,help],i}
        <button type="button" {disabled} aria-pressed={risk===key} title={help} onclick={()=>risk=key}>
          <svg width="18" height="16" viewBox="0 0 18 16" aria-hidden="true">
            {#if i===0}<path d="M2 12V8m5 4V4m5 8V6m4 6V9"/>
            {:else if i===1}<path d="M9 1l6 2v4q0 5-6 8-6-3-6-8V3Z M6 7l2 2 4-4"/>
            {:else}<path d="m2 13 5-5 3 2 6-8m-5 0h5v5"/>{/if}
          </svg>
          {label}
        </button>
      {/each}
    </nav>
  </div>
</div>
<AdvisorSoloLineup {disabled} {strategy} bind:slots {allyCount}/>
{#if risk!=='balanced'}<small class="solo-note">{riskChoices.find(([key])=>key===risk)?.[2]}</small>{/if}

<style>
  .solo-options{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);align-items:start;gap:10px 21px;margin-top:14px}
  .solo-options>div{display:grid;gap:6px;min-width:0}
  span{color:var(--subtle);font-size:var(--font-12);font-weight:600}
  span small{float:right;font-weight:500;font-size:var(--font-11);color:var(--subtle)}
  .field{display:grid;gap:9px;grid-template-columns:minmax(0,1fr) auto}
  .count{display:flex;align-items:center;background:var(--panel);border:1px solid var(--border);border-radius:11px;padding:3px}
  .count button{font-size:var(--font-16);width:30px;padding:0}
  .count input{width:37px;padding:3px 0;text-align:center;border-radius:6px;background:var(--panel-raised);
    appearance:textfield;font-size:var(--font-14);font-weight:680;color:var(--text);font-variant-numeric:tabular-nums}
  input::-webkit-inner-spin-button,input::-webkit-outer-spin-button{appearance:none;margin:0}
  nav{display:flex;border-radius:11px;padding:3px;gap:3px;background:var(--panel);border:1px solid var(--border)}
  svg{fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;flex:none}
  button{flex:1 0 auto;padding:6px;min-height:34px;display:flex;align-items:center;justify-content:center;gap:5px;
    border-radius:8px;border:1px solid transparent;background:transparent;color:var(--subtle);font-size:var(--font-12)}
  button:hover{color:var(--text);background:var(--panel-raised)}
  button[aria-pressed=true]{color:var(--accent-text);font-weight:650;border-color:color-mix(in srgb,var(--accent-text) 42%,transparent);background:color-mix(in srgb,var(--accent-text) 11%,var(--panel-raised))}
  .solo-note{display:block;color:var(--subtle);font-size:var(--font-12);margin-top:8px;line-height:1.45}
  .solo-options>div:nth-child(3){grid-column:1/-1}
  @container (max-width:56em){
    .solo-options{grid-template-columns:minmax(292px,1.5fr) minmax(0,1fr);gap:10px 14px}
    .solo-options>div:nth-child(n+3){grid-column:1/-1}
  }
  @container (max-width:34em){.solo-options{grid-template-columns:1fr}}
  @container (max-width:30em){nav:not(.field nav){flex-wrap:wrap}.solo-options>div>nav button{flex-basis:43%}}
  @container (max-width:21em){.field{grid-template-columns:1fr}.count{justify-content:center}}
</style>
