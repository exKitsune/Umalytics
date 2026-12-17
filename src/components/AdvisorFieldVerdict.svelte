<script lang="ts">
  import {fieldVerdict,type FieldVerdict} from '../data/advisor-solo';
  export let result:FieldVerdict;
  export let here:string;
  export let other:string;
  $: text=fieldVerdict(result,here,other);
</script>

<div class:close={result.edge==='close'||result.edge==='missing'} class="opinion" role="group"
  aria-label="Estimated performance in competition"
  title="The field model weighs these timed runs alongside likely triggers, positioning and stamina. It cannot predict a win rate.">
  <strong>{text.title}</strong>
  {#if text.note}<span>{text.note}</span>{/if}
</div>

<style>
  .opinion{display:grid;gap:2px;color:var(--text);line-height:1.45;margin-block:4px;
    border-left:3px solid var(--accent-text);background:var(--accent-soft);border-radius:0 8px 8px 0;padding:8px 11px}
  strong{font-size:var(--font-13);font-weight:660;color:var(--accent-text)}
  .close{border-left-color:var(--subtle);background:var(--panel-raised)}
  .close strong{color:var(--text)}
  span{color:var(--subtle);font-size:var(--font-12)}
</style>
