<script lang="ts">
  import type {Split} from '../data/advisor-solo';

  export let distance:number;
  export let samplesPerBuild:number;
  export let checkpoints:Split[]|undefined;
  export let finish:Split;
  export let subject:string;

  // Times are cumulative. Use a conservative two-sided threshold for the
  // five readings of this comparison. Preserve small effects numerically.
  $: preliminary=samplesPerBuild<128;
  $: threshold=preliminary?3:2.58;
  $: samples=checkpoints?.length===4?[...checkpoints,finish]:[];
  $: scale=Math.max(.005,...samples.map(x=>Math.abs(x.value)));
  $: labels=[150,5*distance/12,2*distance/3,5*distance/6,distance];
  const ms=(value:number)=>Math.abs(value)<.0005?'0':(value>0?'+':'−')+Math.round(Math.abs(value)*1000);
</script>

{#if distance>0&&scale>.005}
  <details>
    <summary>Time gained along the course{preliminary?' · preliminary':''}</summary>
    <div class="legend" title="Matched draws compare the entire build. Changing a skill can also shift other rolls, even before it activates."><b>{subject}</b> · cumulative ms</div>
    <div class="chart">
      {#each samples as point,i}
        {@const muted=Math.abs(point.value)<=threshold*point.se}
        {@const size=48*Math.abs(point.value)/scale}
        <div class="split" class:muted class:loss={point.value<0}
          title="{Math.round(labels[i])} m · {ms(point.value)} ms {muted?'· uncertain':''}">
          <span>{i===4?'Finish':Math.round(labels[i])+' m'}</span>
          <div class="range">
            <div class="fill" style:height={size+'%'} style:top={(point.value>0?50-size:50)+'%'}></div>
          </div>
          <b>{ms(point.value)}{muted&&ms(point.value)!=='0'?'*':''}</b>
        </div>
      {/each}
    </div>
    <div class="key">+ faster · − slower
      {#if samples.some(x=>Math.abs(x.value)<=threshold*x.se&&ms(x.value)!=='0')} · * uncertain{/if}
    </div>
  </details>
{/if}

<style>
  details{margin:5px 0;font-size:var(--font-11);font-variant-numeric:tabular-nums}
  summary{padding:3px 0;color:var(--accent-text);font-size:var(--font-12);cursor:pointer;font-weight:560}
  summary:hover,summary:focus-visible{text-decoration:underline}
  .chart{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));margin:5px 0 1px;text-align:center}
  .key,.legend,.split{color:var(--subtle)}
  .legend b{color:var(--text)}
  .range{position:relative;height:50px}
  .range::before{content:'';position:absolute;top:50%;left:0;right:0;height:1px;background:var(--border)}
  .fill{position:absolute;left:28%;width:44%;border-radius:3px;background:var(--accent-text)}
  .split b{color:var(--accent-text);font-weight:610}
  .loss .fill{background:var(--warning,#dca643)}
  .loss b{color:var(--warning,#dca643)}
  .muted b{color:var(--subtle)}
  .muted .fill{background:var(--subtle);opacity:.5}
  .split:last-child{font-weight:620}
</style>
