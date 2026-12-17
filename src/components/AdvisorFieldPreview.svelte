<script lang="ts">
  import {roleColors,roleLabels} from './AdvisorRole.svelte';
  import {fieldMix,strategyShares,type FieldPreview,type Pack} from '../data/advisor-solo';

  export let preview:FieldPreview;
  export let pack:Pack;
  export let slots:number[];
  export let allyCount:number;
  export let stress:number;
  export let debuffers:number|undefined;

  $: rivals=slots.length-allyCount;
  $: mix=fieldMix(preview,pack,slots);
  $: known=slots.filter(Boolean).length;
  $: exact=known===slots.length;
  $: shares=strategyShares(mix,known,slots.length+1);
  $: summary=[allyCount?allyCount+' teammate'+(allyCount>1?'s':''):'',rivals+' rival'+(rivals===1?'':'s')].filter(Boolean).join(' · ');
</script>

<div class="preview" aria-label="Other runners" role="group">
  <div class="total">
    <h3>Other runners</h3>
    <span>{summary}</span>
  </div>
  <div class="distribution" aria-hidden="true">
    {#each mix as share,i}
      {#if share>0}<span style:flex-grow={share} style:background={roleColors[i]}></span>{/if}
    {/each}
  </div>
  <div class="legend">
    {#each shares as share,i}
      <div class="entry" class:muted={mix[i]===0}>
        <img alt="" draggable="false" src={'./icons/strategy-'+(i+1)+'.webp'}/>
        {roleLabels[i+1]}
        <b>{share}</b>
      </div>
    {/each}
  </div>
  <div class="note">
    {#if !exact}
      {#if known}{known} set · {slots.length-known} Auto. {/if}
      {preview.outfits?'Estimates use '+preview.outfits+' outfits’ aptitudes.':'Auto starts from an even mix.'}
    {/if}
    {#if slots.includes(5)}Runaways count as Front Runners.{/if}
  </div>
  {#if stress}
    <div class="drain">
      <span>HP drain at halfway</span><b>−{stress}% max HP</b>
    </div>
    <div class="note">Finalists also run without the drain on the same seeds. Debuff timing can vary.</div>
  {:else if debuffers!=null}
    <div class="drain">
      <span>Rival debuffers</span><b>{debuffers} of {rivals}</b>
    </div>
    <div class="note">This changes the value of recovery. The timed runs have no fixed HP drain.</div>
  {/if}
</div>

<style>
  .preview{container-type:inline-size;font-size:var(--font-13);font-variant-numeric:tabular-nums}
  .total,.drain{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:3px 9px}
  h3{font-size:var(--font-15);font-weight:650;margin:0}
  .total span,.note{font-size:var(--font-12);color:var(--subtle)}
  .distribution{display:flex;gap:2px;height:7px;border-radius:5px;overflow:hidden;margin:13px 0}
  .distribution span{flex-basis:0;transition:flex-grow .16s}
  .legend{display:grid;gap:8px 20px;grid-template-columns:repeat(2,minmax(0,1fr))}
  .entry{display:flex;align-items:center;gap:6px}
  .entry b{margin-left:auto;font-weight:610}
  .muted{color:var(--subtle)}
  .muted img{filter:grayscale(1);opacity:.55}
  img{width:18px;height:18px}
  .note{margin-top:10px;line-height:1.45}
  .note:empty{display:none}
  .drain{border-top:1px solid var(--border);margin-top:14px;padding-top:12px}
  @container(min-width:490px){.legend{grid-template-columns:repeat(4,minmax(0,1fr))}}
  @container(max-width:216px){.legend{grid-template-columns:1fr}}
  @media(prefers-reduced-motion:reduce){.distribution span{transition:none}}
</style>
