<script lang="ts">
  import {impactHelp,impactPercent,impactText,fieldSummary,impactLabel,perHundred,uncertain,type Estimate,type RecoveryValue,type FieldRank} from '../data/advisor-impact';

  export let estimate:Estimate|undefined,unit:string,price:number,scale:number;
  export let rate:number|undefined,estimated=false,hint:string;
  export let recovery:RecoveryValue|undefined=undefined;
  export let spurtScale=0;
  export let rating:FieldRank|undefined=undefined,showField=false,bySP=false;
  export let usage:{hits:number;total:number}|undefined=undefined;
  export let missing='No estimate';
  export let extra:string|undefined=undefined;

  const width=(fraction:number)=>Math.min(100,Math.max(0,fraction*100))+'%';
  const concise=(v:number)=>v!==0&&Math.abs(v)<.1?v.toPrecision(1):v.toFixed(1);
  $: field=showField||(!estimate&&!recovery)?rating:undefined;
  $: projection=estimate||field?undefined:recovery;
  $: picks=!estimate&&!field&&!projection?usage:undefined;
  $: loss=field?field.edge==='other':estimate&&estimate.score<0;
  $: efficient=bySP&&field?.perSP!=null;
  $: fraction=field?(impactPercent(field,efficient)??0)/100:
    estimate?Math.abs(estimate.score)/(scale||1):picks?picks.hits/picks.total:(projection?.pp??0)/(spurtScale||100);
  $: value=estimate?perHundred(estimate,unit,price):projection&&price>0?projection.pp*100/price:undefined;
  $: label=field?impactText(field,efficient):estimate?impactLabel(estimate,unit):
    projection?projection.short?'~+'+concise(projection.pp)+' pp spurt':'No HP gap':picks?picks.hits+'/'+picks.total+' builds':missing;
  $: help=field?impactHelp+' '+fieldSummary(field)+' '+hint:picks?'In '+picks.hits+' of '+picks.total+' recommended builds. '+hint:hint;
</script>

<span class="meters" title={help}>
  <span class="metric" class:loss class:ranked={!!field} class:neutral={!fraction||field?.edge==='close'} class:unclear={!field&&estimate&&uncertain(estimate)} class:projected={!!projection}>
    <span class="track"><i style:width={width(fraction)}></i></span>
    <b>{label}</b>
  </span>
  {#if rate!=null}
    <span class="metric active">
      <span class="track"><i style:width={width(rate)}></i></span>
      <span>{estimated?'~':''}{(100*rate).toFixed(1)}% active</span>
    </span>
  {/if}
  {#if field}
    <span class="efficiency">{impactText(field,!efficient)}</span>
  {:else if picks}
    <span class="efficiency">Recommended builds</span>
  {:else if extra}
    <span class="efficiency">{extra}</span>
  {:else if value!=null}
    <span class="efficiency" title={projection?'Estimated gain in full-spurt chance per 100 SP. '+hint:'Average impact per 100 SP at the full shop price, including prerequisites. Missed activations already count. '+hint}>
      {projection&&value!==0?'~':''}{value>0?'+':''}{concise(value)} {projection?'pp':unit} / 100 SP
    </span>
  {/if}
</span>

<style>
  .meters{display:grid;gap:3px;font-weight:500;font-family:inherit;font-size:var(--font-11);line-height:1.25;font-variant-numeric:tabular-nums;text-align:right;color:var(--muted)}
  .metric{display:grid;align-items:center;grid-template-columns:minmax(0,1fr) 7.4em;gap:7px;white-space:nowrap;color:var(--accent-text)}
  .metric b{font-size:var(--font-11);font-weight:650;justify-self:end}
  .track{border-radius:4px;height:5px;background:color-mix(in srgb,var(--muted) 21%,transparent);overflow:hidden}
  .track i{display:block;height:100%;background:currentColor;border-radius:inherit}
  .metric.active{color:var(--muted)}
  .active .track{height:4px;color:color-mix(in srgb,#529cfa 84%,var(--text))}
  .metric.ranked{color:color-mix(in srgb,#a38bff 78%,var(--text))}
  .metric.loss{color:color-mix(in srgb,#f26c59 84%,var(--text))}
  .loss:not(.ranked) i{margin-left:auto}
  .unclear i{opacity:.65}
  .metric.projected{color:color-mix(in srgb,#18b9bc 75%,var(--text))}
  .metric.neutral{color:var(--muted)}
  .efficiency{color:var(--subtle);white-space:nowrap}
</style>
