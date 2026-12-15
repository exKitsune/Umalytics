<script module lang="ts">
  // Keep the simulation codes and the opponent report palette independent of display order.
  export const roleOrder=[5,1,2,3,4,6];
  export const roleColors=['#58b6ec','#78ce71','#f5d445','#ff963f','#b18aff','#ff6666'];
  export const roleLabels=['Any','Front','Pace','Late','End','Runaway','Debuffer','Ace'];
  const glyphs=[
    'M8 6h12M8 12h12M8 18h12M3 6h.5M3 12h.5M3 18h.5',
    'm5 6 6 6-6 6m8-12 6 6-6 6',
    'M4 7h8M2 12h12M4 17h8m4-11 5 6-5 6',
    'M3 18h5L19 7M11 7h8v8',
    'M3 20h6l6-6M3 14h4L17 4M9 4h8v8',
    'm2 6 5 6-5 6m7-12 5 6-5 6m7-12 5 6-5 6',
    'm12 2 8 3v6q0 6-8 11-8-5-8-11V5zM12 7v9m-4-4 4 4 4-4',
    'm3 6 5 5 4-7 4 7 5-5-2 11H5zM6 21h12'
  ];
</script>
<script lang="ts">
  import GameIcon from './GameIcon.svelte';
  export let code:number;
  export let pressed:boolean;
  export let pick:()=>void;
  export let disabled=false;
  export let title:string|undefined=undefined;
  export let ariaLabel:string|undefined=undefined;
  export let grade:string|undefined=undefined;
  export let trialIcon=false;
</script>

<button type="button" {title} {disabled} aria-label={ariaLabel} aria-pressed={pressed} onclick={pick}
  style:--base={code===0?'var(--accent-text)':code===7?'#edb64a':roleColors[code-1]}>
  {#if trialIcon}
    <img src={'./icons/strategy-'+code+'.webp'} alt="" draggable="false"/>
  {:else}
    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"
      stroke-linecap="round" stroke-linejoin="round"><path d={glyphs[code]}/></svg>
  {/if}
  {roleLabels[code]}
  {#if grade}<GameIcon name={'rank-'+grade} size={16}/>{/if}
</button>

<style>
  button{--tone:var(--base);display:flex;align-items:center;justify-content:center;gap:.4em;min-width:0;
    font-size:var(--font-12);font-weight:600;padding:6px 4px;min-height:36px;border-radius:8px;
    color:var(--text);border:1px solid var(--border);background:var(--panel-raised)}
  svg{width:1.2em;height:1.2em;flex:none;color:var(--tone)}
  :global(:root[data-theme=light]) button{--tone:color-mix(in srgb,var(--base) 68%,#111827)}
  button:hover:enabled{background:color-mix(in srgb,var(--base) 9%,var(--panel));border-color:var(--tone)}
  button[aria-pressed=true],button[aria-pressed=true]:hover:enabled{
    background:color-mix(in srgb,var(--base) 16%,var(--panel));border-color:var(--tone);
    box-shadow:inset 0 -2px 0 var(--tone);color:color-mix(in srgb,var(--tone) 76%,var(--text))}
  :global(:root[data-theme=light]) button[aria-pressed=true]{color:color-mix(in srgb,var(--tone) 54%,var(--text))}
  img{width:1.5em;height:1.5em;flex:none;object-fit:contain}
  button:focus-visible{outline-color:var(--tone)}
  @container roles (min-width:66em){button{font-size:var(--font-13);padding:10px 6px;gap:8px}}
  @container roles (max-width:51em){button{font-size:var(--font-11);gap:4px}}
  @container roles (max-width:24em){button{gap:3px;padding-inline:2px}svg{width:1em}img{width:1.35em;height:1.35em}}
</style>
