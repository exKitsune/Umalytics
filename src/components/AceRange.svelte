<script module lang="ts">
  export type Distribution={max:number;counts:number[]};
</script>

<script lang="ts">
  import GameIcon from './GameIcon.svelte';
  export let label:string;
  export let icon='';
  export let color:string;
  export let percent=false;
  export let disabled=false;
  export let distribution:Distribution|undefined;
  export let low:number|undefined;
  export let high:number|undefined;
  export let change:(upper:boolean,value:number|undefined)=>void;

  const format=new Intl.NumberFormat(undefined,{maximumFractionDigits:1});
  $: step=percent?0.1:1;
  $: unit=percent?'%':'';
  $: limit=percent?100:icon?9999:10000000;
  $: maximum=distribution?.max??(percent?100:icon?2000:10000);
  $: lo=Math.min(low??0,maximum);
  $: hi=Math.min(high??maximum,maximum);
  $: start=lo*100/maximum;
  $: end=hi*100/maximum;
  $: counts=distribution?.counts??[];
  $: peak=Math.max(1,...counts);
  $: heights=counts.map(n=>n?Math.max(2,Math.sqrt(n/peak)*25):0);
  function slide(upper:boolean,n:number){
    if(upper)change(true,n===maximum?undefined:Math.max(n,low??0));
    else change(false,Math.min(n,high??maximum)||undefined);
  }
  function edit(input:HTMLInputElement,upper:boolean,commit=false){
    const raw=input.valueAsNumber;
    const min=upper?low??0:0, max=upper?limit:high??limit;
    // A partially typed upper bound can be smaller than the lower bound.
    // Leave the previous range intact until the entry is complete.
    if(!commit&&(input.validity.badInput||raw<min||raw>max||input.validity.stepMismatch))return;
    const n=Math.min(max,Math.max(min,raw));
    const rounded=percent?Math.round(n*10)/10:Math.round(n);
    const value=Number.isFinite(raw)&&(upper||rounded>0)?rounded:undefined;
    if(commit)input.value=value==null?'':String(value);
    change(upper,value);
  }
</script>

<div class="range" class:off={disabled} style:--base={color}>
  <span class="label">
    {#if icon}<GameIcon name={'stat-'+icon} size={21}/>{/if}
    {label}
  </span>
  <div class="rail" style:--split={((start+end)/2)+'%'}
    title={disabled?'No race records':label+' · '+format.format(lo)+unit+' – '+format.format(hi)+unit}>
    <div class="plot" style:--start={start+'%'} style:--end={end+'%'} aria-hidden="true">
      <div class="chart">
        {#each heights as h,i}
          <span style:height={h+'px'} class:outside={(i+1)*100<=start*heights.length||i*100>end*heights.length}></span>
        {/each}
      </div>
      <div class="track"></div>
      <div class="handle left"></div>
      <div class="handle right"></div>
    </div>
    {#each [false,true] as upper}
      <input class="slider" class:upper type="range" min="0" max={maximum} {step} {disabled} value={upper?hi:lo}
        aria-label={(upper?'Maximum ':'Minimum ')+label}
        aria-valuetext={format.format(upper?high??maximum:low??0)+unit}
        oninput={e=>{
          slide(upper,e.currentTarget.valueAsNumber);
          e.currentTarget.value=String(upper?Math.max(e.currentTarget.valueAsNumber,lo):Math.min(e.currentTarget.valueAsNumber,hi));
        }}/>
    {/each}
  </div>
  <div class="bounds">
    {#each [false,true] as upper}
      {@const val=upper?high:low}
      <div class="numeric" class:active={val!=null}>
        <input type="number" aria-label={'Exact '+(upper?'maximum ':'minimum ')+label}
          {disabled} min="0" max={limit} {step} placeholder={disabled?'—':upper?String(maximum):'0'} value={val}
          onfocus={e=>e.currentTarget.select()} oninput={e=>edit(e.currentTarget,upper)}
          onblur={e=>edit(e.currentTarget,upper,true)}
          onkeydown={e=>{if(e.key==='Enter')e.currentTarget.blur()}}/>
      </div>
    {/each}
  </div>
</div>

<style>
  .range{--tone:var(--base);display:grid;grid-template-columns:6.5em minmax(0,1fr) var(--bounds);align-items:center;gap:16px;min-width:0;min-height:54px}
  .label{display:flex;align-items:center;gap:8px;font-size:var(--font-13);font-weight:550;white-space:nowrap}
  .rail{position:relative;height:46px;min-width:0}
  .plot{position:absolute;inset:0 8px 0;pointer-events:none}
  .chart{position:absolute;inset:0 0 15px;display:flex;gap:1px;align-items:end}
  .chart span{flex:1;background:color-mix(in srgb,var(--tone) 46%,transparent);border-radius:2px 2px 0 0}
  .chart .outside{background:color-mix(in srgb,var(--muted) 21%,transparent)}
  .track{position:absolute;left:0;right:0;bottom:10px;height:5px;border-radius:5px;
    background:linear-gradient(to right,var(--inactive) 0 var(--start),var(--tone) var(--start) var(--end),var(--inactive) var(--end) 100%);
    --inactive:color-mix(in srgb,var(--muted) 35%,var(--panel))}
  .handle{position:absolute;bottom:4.5px;margin-left:-8px;width:16px;height:16px;border:4px solid var(--tone);
    background:var(--panel);border-radius:50%;box-shadow:0 0 0 1px var(--panel),0 2px 5px #0004}
  .left{left:var(--start)}
  .right{left:var(--end)}
  /* Native sliders provide dragging, keyboard navigation and accessible values.
     Split their hit areas halfway between the handles, including when they meet. */
  .slider{appearance:none;position:absolute;inset:0;width:100%;height:100%;cursor:ew-resize;
    margin:0;border:0;padding:21px 0 0;opacity:0;touch-action:pan-y;
    clip-path:inset(0 calc(100% - clamp(8px,var(--split),100% - 8px)) 0 0)}
  .slider.upper{clip-path:inset(0 0 0 clamp(8px,var(--split),100% - 8px))}
  .slider::-webkit-slider-thumb{appearance:none;width:16px;height:16px}
  .slider::-moz-range-thumb{width:16px;height:16px;border:0}
  .rail:has(.slider:not(.upper):is(:hover,:focus-visible,:active):enabled) .left,
  .rail:has(.upper:is(:hover,:focus-visible,:active):enabled) .right{
    z-index:1;background:var(--text);box-shadow:0 0 0 5px color-mix(in srgb,var(--tone) 24%,transparent)}
  .rail:has(.slider:focus-visible){outline:2px solid var(--tone);outline-offset:-1px;border-radius:7px}
  .bounds{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}
  .numeric input{width:100%;min-width:0;color:var(--text);text-align:center;appearance:textfield;
    background:var(--bg);border:1px solid var(--border);border-radius:8px;padding:7px 1px;
    font-size:var(--font-12);font-weight:600;font-variant-numeric:tabular-nums}
  .numeric input::-webkit-inner-spin-button,.numeric input::-webkit-outer-spin-button{appearance:none;margin:0}
  .numeric input::placeholder{color:var(--muted);font-weight:450}
  .active input{background:color-mix(in srgb,var(--tone) 9%,var(--panel));border-color:color-mix(in srgb,var(--tone) 44%,var(--border))}
  .numeric input:is(:focus-visible,:focus,:hover){border-color:var(--tone);outline:none}
  .numeric input:focus{box-shadow:0 0 0 2px color-mix(in srgb,var(--tone) 28%,transparent)}
  :global(:root[data-theme=light]) .range{--tone:color-mix(in srgb,var(--base) 74%,#152331)}
  .off{opacity:.46;filter:grayscale(1)}
  .off .slider{cursor:default}
  @media(min-height:980px) and (min-width:1050px){.range{min-height:66px}}
  @media(max-width:1220px){.range{gap:10px;grid-template-columns:6em minmax(0,1fr) var(--bounds)}}
  @media(max-height:820px){.range{min-height:46px}}
  @media(forced-colors:active){.handle,.track{forced-color-adjust:none;--tone:Highlight;--inactive:GrayText}.numeric input:focus-visible{outline:2px solid Highlight}}
</style>
