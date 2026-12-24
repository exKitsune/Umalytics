<script lang="ts">
  import { onDestroy, tick, type Snippet } from 'svelte';
  export let heading:string;
  export let runner:string;
  export let rows:{name:string;source?:string;value:string}[];
  export let total:string;
  export let children:Snippet;
  let trigger:HTMLButtonElement,panel:HTMLDivElement;
  let timer:ReturnType<typeof setTimeout>|undefined;
  let open=false;
  const keep=()=>clearTimeout(timer);
  function close(){keep();panel?.hidePopover();open=false;}
  function leave(){keep();timer=setTimeout(close,160);}
  async function show(){
    keep();
    if(panel.matches(':popover-open'))return;
    panel.showPopover();
    open=true;
    await tick();
    if(!panel?.matches(':popover-open'))return;
    const anchor=trigger.getBoundingClientRect(),box=panel.getBoundingClientRect();
    const above=anchor.top-8-box.height,below=anchor.bottom+8;
    panel.style.left=Math.max(8,Math.min(innerWidth-box.width-8,anchor.left))+'px';
    panel.style.top=Math.max(8,below+box.height<=innerHeight-8?below:above)+'px';
  }
  onDestroy(keep);
</script>
<svelte:window onresize={close}/>
<button type="button" bind:this={trigger} aria-label={heading+' for '+runner+' · '+total}
  aria-expanded={open} onmouseenter={show} onmouseleave={leave} onfocus={show} onblur={leave}
  onclick={e=>{e.stopPropagation();show();}} onkeydown={e=>{if(e.key==='Escape'){e.stopPropagation();close();}}}>
  {@render children()}
</button>
<div bind:this={panel} popover="auto" role="region" aria-label={heading+' for '+runner}
  ontoggle={()=>open=panel.matches(':popover-open')} onmouseenter={keep} onmouseleave={leave}>
  {#if open}
    <header><strong>{heading}</strong><b>{total}</b></header>
    {#each rows as row}
      <div class="item">
        <span>{row.name}{#if row.source}<small>{row.source}</small>{/if}</span>
        <b>{row.value}</b>
      </div>
    {/each}
  {/if}
</div>
<style>
  button{display:block;cursor:help;color:inherit;background:transparent;border:0;padding:0;text-align:left;font:inherit}
  button:hover,button:focus-visible,button[aria-expanded=true]{color:var(--accent)}
  [popover]{position:fixed;inset:auto;margin:0;box-sizing:border-box;width:min(332px,calc(100vw - 16px));max-height:min(65vh,480px);overflow:auto;overscroll-behavior:contain;padding:0 14px 4px;border:1px solid var(--border);border-radius:10px;color:var(--text);background:var(--panel);box-shadow:0 8px 32px #0006;white-space:normal;font-weight:500;cursor:default;text-align:left}
  header,.item{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:8px 0;font-size:var(--font-12);line-height:1.35}
  header{position:sticky;top:0;background:var(--panel);padding:12px 0;color:var(--text)}
  .item{border-top:1px solid var(--border)}
  b{white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:600;color:#e28f7f}
  small{display:block;color:var(--muted);font-size:var(--font-10);margin-top:2px}
</style>
