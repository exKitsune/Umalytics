<script lang="ts">
  import type {FinishProfile} from '../data/advisor-changes';
  import {finishChart,hpChart,hpPercent,finishClock,peakHelp,typicalHelp} from '../data/advisor-finishes';
  export let a:FinishProfile;
  export let b:FinishProfile;
  export let names:string[];
  export let custom:boolean;
  let hover:number|undefined;
  let cumulative=false;
  let showHp=false;
  $: hp=hpChart(a,b);
  $: health=showHp&&!!hp;
  $: data=health?hp:finishChart(a,b);
  $: if(data)hover=undefined;
  $: medians=health?[a.hpBins?.median,b.hpBins?.median]:[a.medianTime,b.medianTime];
  $: delta=medians[0]!=null&&medians[1]!=null?medians[0]-medians[1]:0;
  $: gap=health?Math.round(100*Math.abs(delta))/100:Math.round(1000*Math.abs(delta));
  $: ahead=Number(health?delta<0:delta>0);
  $: breakdown=custom&&[a,b].every(r=>r.health!=null&&r.samples>=64);
  $: labels=health?[
    ['Typical','Median HP remaining at the finish, as a percentage of maximum HP.'],
    ['Low / high','10th and 90th percentiles of finish HP.'],
    ['≤ 3% left','Finished with 3% HP or less, including zero. This does not predict the effect of a debuff.'],
    ...(breakdown?[
      ['Empty ≥60 m out','Ran out of HP with at least 60 m still to run. An earlier slowdown can cost more time.'],
      ['Empty <60 m out','Ran out of HP less than 60 m from the line. A runner can still finish fast.']
    ]:[['Ran out','Ran out of HP during the race. The finish reading alone can miss this.']])
  ]:[['Peak',peakHelp],['Typical',typicalHelp],['Slowest 10%','Average in the slowest 10% of runs.'],['Middle 80%','Time between the 10th and 90th percentiles. A smaller spread means more consistent finishes.']];
  $: index=data?Math.max(0,Math.min(data.length-1,hover??data.series[0].bars.findIndex(v=>v.cumulative>=50))):0;
  const pct=(v:number)=>v>0&&v<.05?'<0.1%':v<100&&v>99.95?'>99.9%':v.toFixed(1)+'%';
  $: interval=!data?'':health?
    index===0?'0% left':(cumulative?'At most ':'Over '+data.time(index)+' to ')+data.time(index+1):
    (cumulative?'Faster than ':data.time(index)+' – ')+data.time(index+1);
  function reading(row:FinishProfile,j:number,spread:number|null,health:boolean){
    if(health){
      const h=row.hpBins!;
      if(j>=3&&row.health&&breakdown)return pct(100*(j===3?row.health.critical:row.health.late));
      return [hpPercent(h.median),hpPercent(h.p10)+' / '+hpPercent(h.p90),
        pct(100*h.lowCount/row.samples),row.empty==null?'—':pct(100*row.empty/row.samples)][j];
    }
    const value=[row.fastDecile,row.medianTime,row.slowDecile,spread][j];
    return value==null?'—':j===3?value+' ms':finishClock(value);
  }
  function path(bins:{pct:number;cumulative:number}[],top:number,all:boolean){
    const steps=bins.map((b,i)=>{
      const x=' H'+(100*(i+1)/bins.length);
      const y=' V'+(100-100*(all?b.cumulative:b.pct)/top);
      // A cumulative jump belongs at the right boundary of its time bin.
      return all?x+y:y+x;
    });
    return 'M0,100'+steps.join('')+(all?'':' V100');
  }
  let plot:HTMLDivElement;
  function move(event:PointerEvent){
    if(event.type==='pointerdown'&&event.button===0){
      // Keep a mouse press on the chart from moving focus back to the page.
      if(event.pointerType==='mouse')event.preventDefault();
      plot.querySelector('input')?.focus({preventScroll:true});
    }
    const box=plot.getBoundingClientRect();
    if(data&&box.width>0){
      const bin=data.length*(event.clientX-box.left)/box.width;
      hover=Math.max(0,Math.min(data.length-1,cumulative?Math.round(bin)-1:Math.floor(bin)));
    }
  }
</script>

{#if data}
  <section class="finishes" aria-label={health?'Remaining HP comparison':'Finish time comparison'}>
    <div class="heading">
      {#if hp}
        <div class="switch metric" role="group" aria-label="Compare finishes">
          <button type="button" aria-pressed={!health} onclick={()=>showHp=false}>Finish times</button>
          <button type="button" aria-pressed={health} onclick={()=>showHp=true}>Remaining HP</button>
        </div>
      {:else}
        <strong>Finish times</strong>
      {/if}
      <span>{custom?'Baseline results · Rankings also account for traffic':'Matched races · All finishes'}</span>
      <div class="switch" role="group" aria-label={health?'Remaining HP view':'Finish time view'}>
        <button type="button" aria-pressed={!cumulative} onclick={()=>cumulative=false}>Distribution</button>
        <button type="button" aria-pressed={cumulative} onclick={()=>cumulative=true} title={health?'Share of runs at or below each HP level':'Share of runs faster than the end of each interval'}>{health?'At or below':'Under a time'}</button>
      </div>
    </div>
    <div class="body">
      <div class="chart" role="group" aria-label={health?'Remaining HP chart':'Finish time chart'} onpointerenter={move} onpointermove={move} onpointerdown={move}>
        <div class="guide">
          {#if health}
            <span class="caution">← Low HP (≤ 3%)</span>
            {#if data.length>1}<span class="direction">More reserve →</span>{/if}
          {:else}
            <span class="direction">← Faster is better</span>
            <span>Slower →</span>
          {/if}
        </div>
        <div class="plot" bind:this={plot}>
          {#if health}
            <div class="risk" aria-hidden="true" style:width={Math.min(100,(1+300/data.width)*100/data.length)+'%'}></div>
          {/if}
          {#each [0,.5,1] as level}
            <span class="line" style:bottom={level*100+'%'}><span>{level*(cumulative?100:data.ceiling)}%</span></span>
          {/each}
          {#each data.series as s,i}
            {@const curve=path(s.bars,cumulative?100:data.ceiling,cumulative)}
            <svg class:other={i===1} viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              <path class="area" d={curve+' V100 Z'}/>
              <path d={curve} vector-effect="non-scaling-stroke"/>
            </svg>
            {#if s.median!=null}<span class="median" class:other={i===1} style:left={s.median+'%'}></span>{/if}
          {/each}
          <span class="cursor" class:point={cumulative} style:left={100*index/data.length+'%'} style:width={100/data.length+'%'}></span>
          <input type="range" min="0" max={data.length-1} step="1" value={index}
            aria-label={health?'Inspect remaining HP':'Inspect a finish time'} aria-valuetext={interval+' · '+data.series.map((s,i)=>names[i]+' '+pct(cumulative?s.bars[index].cumulative:s.bars[index].pct)).join(', ')}
            oninput={e=>hover=Number(e.currentTarget.value)}/>
        </div>
        <div class="axis">
          {#if health&&data.length===1}
            <span class="only">0%</span>
          {:else}
            {#each [0,.25,.5,.75,1] as x}<span class:hide={health&&data.length<=4&&x!==0&&x!==1}>{data.time(x*data.length)}</span>{/each}
          {/if}
        </div>
        <div class="inspect">
          <span>{interval}</span>
          {#each data.series as s,i}
            <span class:other={i===1}><b>{names[i]}</b> {pct(cumulative?s.bars[index].cumulative:s.bars[index].pct)} <span>({(cumulative?s.bars[index].total:s.bars[index].hits).toLocaleString()} runs)</span></span>
          {/each}
        </div>
      </div>
      <div class="stats">
        <span></span>
        {#each names as name,i}<b class:other={i===1}>{name}</b>{/each}
        {#each labels as label,j}
          <span title={label[1]}>{label[0]}</span>
          {#each [a,b] as row,i}
            <strong class:other={i===1}>{reading(row,j,data.series[i].spread,health)}</strong>
          {/each}
        {/each}
        {#if medians.every(v=>v!=null)}
          <div class="takeaway">
            {#if gap}
              <b class:other={ahead===1}>{names[ahead]}</b> {health?'finished with '+gap.toFixed(2)+' percentage points more HP at the median.':'was '+gap+' ms faster at the median.'}
            {:else}
              Both builds had the same median {health?'HP':'time'}.
            {/if}
          </div>
        {/if}
        <span class="help">
          {#if health}
            HP is shown as a share of maximum HP. A larger reserve can help against debuffs or mean stamina went unused.
          {:else}
            Peak averages the fastest 10%. Dashed lines mark the medians. {cumulative?'Each step includes all faster finishes.':'Each interval covers '+data.width+' ms.'}
          {/if}
        </span>
      </div>
    </div>
  </section>
{/if}

<style>
  .finishes{--series:var(--accent-text);margin:10px 0;padding:14px 16px;border-radius:10px;background:var(--panel);font-size:var(--font-12);font-variant-numeric:tabular-nums;container:finishes / inline-size}
  .heading,.inspect,.axis{display:flex;align-items:baseline;flex-wrap:wrap;gap:5px 14px}
  .switch{display:flex;align-items:center;gap:3px;margin-left:auto;background:var(--panel-raised);padding:3px;border-radius:8px}
  .switch button{font-size:var(--font-11);font-weight:600;border:0;background:transparent;border-radius:6px;color:var(--subtle);padding:5px 10px;cursor:pointer}
  .switch button[aria-pressed=true]{background:var(--accent-soft);color:var(--accent-text)}
  .switch.metric{margin-left:0}
  .switch.metric button{font-size:var(--font-12);padding:6px 11px}
  .axis .hide{display:none}
  .axis span.only{left:50%;right:auto;transform:translateX(-50%)}
  .switch button:hover{color:var(--text)}
  .heading strong{font-size:var(--font-14)}
  .heading span,.help,.inspect,.axis,.line{font-size:var(--font-11)}
  .body{display:grid;grid-template-columns:minmax(0,1fr) minmax(330px,31%);align-items:center;gap:14px 26px}
  .chart{min-width:0;margin-top:12px;padding-left:40px;cursor:crosshair;touch-action:pan-y}
  .guide{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:var(--font-11);margin-bottom:13px;color:var(--muted)}
  .direction{color:var(--text);font-weight:650}
  .caution{color:var(--warn)}
  .risk{position:absolute;inset:0 auto 0 0;background:color-mix(in srgb,var(--warn) 10%,transparent);border-right:1px dashed color-mix(in srgb,var(--warn) 65%,transparent);box-sizing:border-box}
  .takeaway{grid-column:1/-1;color:var(--text);padding-top:8px;border-top:1px solid var(--border)}
  .plot{position:relative;height:146px}
  .plot input[type=range]{inset:0;min-width:0;max-width:none;width:100%;height:100%;padding:0;border:0;display:block;pointer-events:none}
  .plot:focus-within{outline:2px solid var(--accent-text);outline-offset:4px}
  .line{position:absolute;left:0;right:0;border-top:1px solid var(--border)}
  .line span{position:absolute;top:0;right:calc(100% + 8px);transform:translateY(-50%)}
  svg,input,.cursor,.median{position:absolute;top:0;height:100%}
  svg,input{width:100%;left:0}
  input{opacity:0;cursor:crosshair;touch-action:pan-y;margin:0}
  path{fill:none;stroke:var(--series);stroke-width:1.8;stroke-linejoin:round}
  path.area{fill:var(--series);fill-opacity:.13;stroke:none}
  .finishes{--warn:#f3b86d;--comparison:#6ebeff}
  :global([data-theme=light]) .finishes{--warn:#994f00;--comparison:#0a619f}
  .other{--series:var(--comparison)}
  .median{width:2px;background:repeating-linear-gradient(var(--series) 0 5px,transparent 5px 10px);opacity:.9}
  .median.other{background-position:0 5px}
  .cursor{background:color-mix(in srgb,var(--text) 14%,transparent);border-inline:1px solid var(--subtle);box-sizing:border-box;pointer-events:none}
  .chart:is(:hover,:focus-within) .cursor{border-color:var(--text)}
  .cursor.point{border-left:0;background:transparent}
  .axis{justify-content:space-between;margin-top:5px;position:relative;height:1.4em}
  .axis span{position:absolute;left:50%;transform:translateX(-50%)}
  .axis span:first-child{left:0;transform:none}
  .axis span:last-child{right:0;left:auto;transform:none}
  .axis span:nth-child(2){left:25%}
  .axis span:nth-child(4){left:75%}
  .inspect{margin:10px 0 0 -40px;min-height:1.5em}
  .inspect>span{white-space:normal}
  .stats{display:grid;grid-template-columns:1fr auto auto;gap:8px 14px;align-items:center}
  strong{font-weight:600;color:var(--text)}
  .stats strong,.stats b{text-align:right;color:var(--series)}
  .stats strong{font-weight:550}
  b{color:var(--series);font-weight:650}
  .help{grid-column:1/-1}
  .stats [title]{cursor:help;text-decoration:underline dotted;text-underline-offset:3px}
  @container finishes (max-width:845px){
    .body{grid-template-columns:minmax(0,1fr)}
    .stats{grid-template-columns:minmax(92px,1.5fr) 1fr 1fr;gap:5px 10px}
    .plot{height:128px}
  }
  @container finishes (max-width:475px){.stats{column-gap:7px;font-size:var(--font-11)}.guide{margin-left:-40px}.heading span{order:3}.axis span:nth-child(even){display:none}.switch{margin-left:0}}
</style>
