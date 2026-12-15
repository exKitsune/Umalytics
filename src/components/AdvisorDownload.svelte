<script module lang="ts">
  export type Transfer={
    id:string;started:number;search:boolean;stopping:boolean;useSaved?:boolean;
    done?:number;total?:number;remaining?:number;
  };
</script>

<script lang="ts">
  import {opponentProvider} from '../data/advisor-download';
  import {onMount} from 'svelte';
  import {dismissDialog} from '../ui/dismiss-dialog';

  export let transfer:Transfer;
  export let source:string;
  export let cancel:()=>void;
  export let skip:(()=>void)|undefined=undefined;
  let modal:HTMLDialogElement;
  let hidden=false;
  let done:number,total:number,percent:number,status:string;
  onMount(()=>modal.showModal());

  $: done=transfer.done??0;
  $: total=transfer.total??0;
  $: percent=total?Math.floor(100*done/total):0;
  $: status=transfer.stopping?'Stopping…':!total?'Checking '+opponentProvider+'…':done>=total?'Preparing teams…':
    transfer.remaining==null?'Downloading teams…':transfer.remaining<60?'Less than a minute left':
    'About '+Math.ceil(transfer.remaining/60)+' min left';
</script>

{#snippet progress()}
  <div class="progress-line">
    <span role="status">{status}</span>
    {#if total}<strong>{percent}%</strong>{/if}
  </div>
  <progress value={total?done:undefined} max={total||1} aria-label="Opponent download"></progress>
{/snippet}

<dialog bind:this={modal} use:dismissDialog aria-labelledby="download-title" aria-describedby="download-info" onclose={()=>hidden=true}>
  <div class="heading">
    <div class="icon">
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M12 3v12m-5-5 5 5 5-5M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>
      </svg>
    </div>
    <div><small>{opponentProvider} · {source}</small><h2 id="download-title">Gathering opponent teams</h2></div>
  </div>
  <p id="download-info">This can take a few minutes. Automatic checks run at most once a day per dataset.{transfer.search?' Optimization will start automatically.':''}</p>
  {@render progress()}
  <div class="actions">
    <button disabled={transfer.stopping} onclick={cancel}>Cancel</button>
    {#if skip}<button disabled={transfer.stopping} onclick={skip}>Use saved teams</button>{/if}
    <button class="hide" onclick={()=>modal.close()}>Hide</button>
  </div>
</dialog>
{#if hidden}
  <div class="compact">
    <div>{@render progress()}</div>
    <button onclick={()=>{hidden=false;modal.showModal()}}>Details</button>
    <button disabled={transfer.stopping} onclick={cancel}>Cancel</button>
  </div>
{/if}

<style>
  dialog{background:var(--panel);color:var(--text);padding:24px;width:min(456px,92vw);border-radius:14px;border:1px solid var(--border);box-shadow:0 16px 60px #0006}
  dialog::backdrop{background:#080b10a8;backdrop-filter:blur(5px)}
  .heading,.icon,.progress-line,.actions,.compact{display:flex;align-items:center;gap:12px}
  .icon{flex:none;justify-content:center;width:44px;height:44px;border-radius:12px;background:var(--accent-soft);color:var(--accent-text)}
  h2{font-size:var(--font-18);line-height:1.3;margin:2px 0 0}
  small{color:var(--accent-text);font-weight:650;font-size:var(--font-12)}
  p{font-size:var(--font-13);line-height:1.55;color:var(--subtle);margin:16px 0}
  .progress-line{font-size:var(--font-12);justify-content:space-between;font-variant-numeric:tabular-nums}
  progress{width:100%;display:block;height:8px;border:0;accent-color:var(--accent);margin:8px 0 0}
  progress::-webkit-progress-bar{background:var(--border);border-radius:4px}
  progress::-webkit-progress-value{background:var(--accent);border-radius:4px}
  .actions{flex-wrap:wrap;justify-content:flex-end;margin-top:22px;gap:8px}
  .actions button{min-width:82px}
  .hide{background:var(--accent);color:#142009;border-color:transparent;font-weight:650}
  .compact{flex-wrap:wrap;padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--panel)}
  .compact>div{flex:1 1 200px}
</style>
