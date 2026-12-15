<script lang="ts">
  import {tick} from 'svelte';
  import {veteranMarkers} from '../sandbox/veterans';

  export let markers:number[];
  export let value:number;
  export let pick:(id:number)=>void;

  let root:HTMLDivElement,trigger:HTMLButtonElement,menu:HTMLDivElement;
  let open=false;
  const label=(id:number)=>id===0?'All markers':id===-1?'Favorites only':veteranMarkers[id];
  $: options=[0,-1,...markers];

  function focusItem(index:number){
    const item=menu?.querySelectorAll('button')[index];
    if(item)item.focus({preventScroll:true});
  }
  async function show(){
    open=true;
    await tick();
    focusItem(Math.max(0,options.indexOf(value)));
  }
  function close(){
    open=false;
    trigger.focus({preventScroll:true});
  }
  function navigate(event:KeyboardEvent,index:number){
    const offsets:Record<string,number>={ArrowRight:1,ArrowLeft:-1,ArrowDown:4,ArrowUp:-4};
    const key=event.key;
    if(key==='Escape'){
      event.preventDefault();
      close();
    }else if(key==='Home'||key==='End'||key in offsets){
      event.preventDefault();
      focusItem(key==='Home'?0:key==='End'?options.length-1:Math.max(0,Math.min(options.length-1,index+offsets[key])));
    }
  }
</script>

<svelte:window onpointerdown={e=>{if(open&&!root.contains(e.target as Node))open=false}}/>

{#snippet icon(id:number)}
  {#if id===0}
    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
      <rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/>
      <rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>
    </svg>
  {:else if id===-1}
    <svg aria-hidden="true" class="star" viewBox="0 0 24 24" stroke="currentColor" stroke-linejoin="round" stroke-width="1.5" fill="currentColor">
      <path d="M12 2 15 8.6 22 9.3 16.8 14.2 18.1 21.1 12 17.7 5.9 21.1 7.2 14.2 2 9.3 9 8.6Z"/>
    </svg>
  {:else}
    <img src={'./veterans/marker-'+id+'.png'} alt="" draggable="false"/>
  {/if}
{/snippet}

<div class="markers" bind:this={root} onfocusout={e=>{if(!root.contains(e.relatedTarget as Node|null))open=false}}>
  <button type="button" class="trigger" class:filtered={value!==0} bind:this={trigger}
    aria-label={'Favorite marker · '+label(value)} title={label(value)} aria-haspopup="menu" aria-expanded={open}
    onclick={()=>open?close():show()} onkeydown={e=>{
      if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();void show()}
    }}>
    {#if value===0}
      <span class="stack" aria-hidden="true">{@render icon(1)}{@render icon(8)}{@render icon(12)}</span>
    {:else}
      {@render icon(value)}
    {/if}
    <svg class="chevron" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m3 6 5 5 5-5"/></svg>
  </button>
  {#if open}
    <div class="menu" role="menu" aria-label="Favorite markers" bind:this={menu}>
      {#each options as id,i (id)}
        <button type="button" role="menuitemradio" aria-checked={id===value} tabindex="-1"
          aria-label={label(id)} title={label(id)} onkeydown={e=>navigate(e,i)}
          onclick={()=>{close();pick(id)}}>
          {@render icon(id)}
        </button>
      {/each}
    </div>
  {/if}
</div>

<style>
  .markers{position:relative;align-self:stretch;display:flex;min-width:0}
  .trigger{width:100%;min-width:6.4em;padding:4px 28px 4px 9px;min-height:40px;border-radius:8px;position:relative;
    font-size:var(--font-13);background:var(--bg);color:var(--text);border:1px solid var(--border)}
  .trigger svg.chevron{position:absolute;right:10px;width:14px;height:14px;color:var(--muted)}
  .trigger[aria-expanded=true] .chevron{transform:rotate(180deg)}
  img,svg{display:block;width:28px;height:28px;object-fit:contain;flex:none}
  svg{width:22px;height:22px}
  .star{color:#f5bb3d}
  .stack{display:flex;align-items:center}
  .stack img{width:25px;height:25px;filter:drop-shadow(0 1px 2px #0004)}
  .stack img+img{margin-left:-8px}
  .menu{position:absolute;right:0;top:calc(100% + 7px);display:grid;grid-template-columns:repeat(4,46px);
    padding:8px;gap:5px;background:var(--panel);border:1px solid var(--border);border-radius:13px;
    box-shadow:0 12px 36px #0004;max-height:48dvh;overflow:auto;overscroll-behavior:contain}
  .menu button{height:46px;padding:4px;border-radius:9px;background:var(--panel-raised);border:1px solid transparent}
  .menu img{width:33px;height:33px}
  .trigger.filtered,.menu button[aria-checked=true]{border-color:var(--accent);background:var(--accent-soft);color:var(--accent-text)}
  button:hover,.trigger[aria-expanded=true],.menu button:hover{background:var(--accent-soft);border-color:var(--accent)}
  .menu button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
  @media(max-width:800px){.trigger{min-width:0}}
</style>
