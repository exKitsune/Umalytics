<script lang="ts">
  import {skillName,type ReferenceData} from '../data/reference';
  import {frequency,chance,countEffect,pressureImpact,swapChoices,timingShift,trialGap,positionHelp,activationHelp,positionReason,type Swap} from '../data/advisor-solo';
  import {uncertain} from '../data/advisor-impact';
  import type {Choice} from '../data/advisor-shop';
  import AdvisorFieldVerdict from './AdvisorFieldVerdict.svelte';
  import AdvisorSoloSplits from './AdvisorSoloSplits.svelte';
  export let distance:number;
  export let reference:ReferenceData;
  export let offers:Choice[];
  export let owned:number[];
  export let budget:number;
  export let excluded:number[];
  export let locked:number[];
  export let ids:number[];
  export let drop:number;
  export let alternative:number[];
  export let disabled:boolean;
  export let onSwap:(swap:number[])=>Promise<Swap>;

  const name=(i:number)=>skillName(reference,i);
  const options=swapChoices(offers,owned,ids,drop,budget,excluded,locked);
  const group=offers.find(c=>c.id===drop)?.group;
  const priority=(c:Choice)=>alternative.includes(c.id)?0:c.group===group?1:2;
  options.sort((a,b)=>priority(a)-priority(b)||name(a.id).localeCompare(name(b.id)));
  let selected=options[0]?.id;
  let testing=false,error='';
  let records:Record<number,Swap>={};
  $: result=records[selected];
  $: clear=result&&!uncertain({score:result.value,pairs:result.n,se:result.se});
  async function test(){
    if(testing||disabled||!selected)return;
    testing=true;error='';
    try{
      const result=await onSwap([drop,selected]);
      records={...Object.fromEntries(Object.entries(records).slice(-11)),[selected]:result};
    }catch(e){error=String(e)}finally{testing=false}
  }
</script>

{#if options.length}
  <div class="exchange">
    <div class="select">
      <select aria-label="Affordable replacement" disabled={disabled||testing} bind:value={selected} onchange={()=>error=''}>
        {#each options as c}
          <option value={c.id}>{name(c.id)} · {c.price} SP</option>
        {/each}
      </select>
      <button type="button" disabled={disabled||testing} onclick={test} title="Compare both purchases on 2,048 matched trials without changing My Build.">
        {testing?'Testing…':result?'Test again':'Test swap'}
      </button>
    </div>
    {#if error}<p role="alert">{error}</p>{/if}
    {#if result}
      {@const [a,b]=result.outcomes}
      <div aria-live="polite">
        {#if result.field}<AdvisorFieldVerdict result={result.field} here={name(result.forms[1])} other={name(result.forms[0])}/>{/if}
        <p>Replacing {name(result.forms[0])} with <b>{name(result.forms[1])}</b>
          {#if clear}was <b>{Math.abs(result.value*1000).toFixed(1)} ms {result.value>0?'faster':'slower'}</b> on average{:else}made no clear difference to average time{/if}
          in {result.n.toLocaleString()} matched trials. {result.remaining} SP left.</p>
        <AdvisorSoloSplits {distance} samplesPerBuild={result.n} checkpoints={result.checkpoints} finish={result} subject="After the swap"/>
        <div class="ends">
          <span>Best 10% <b>{trialGap(b.fast,a.fast)}</b></span>
          <span>Slowest 10% <b>{trialGap(b.slow,a.slow)}</b></span>
        </div>
        {#if a.empty||b.empty}<p>Baseline exhaustion changed from {frequency(a.empty/result.n)} to {frequency(b.empty/result.n)}.</p>{/if}
        {#if result.countChange}<p>{countEffect(result.countChange,name)}</p>{/if}
        {#if result.exhaustion}<p>{pressureImpact(result.exhaustion,'the swap')}</p>{/if}
        {#each result.outcomes as outcome,i}
          {#if outcome.opportunity!=null}
            <p title={activationHelp}>Estimated activation for {name(result.forms[i])} in this field is <b>{chance(outcome.opportunity)}</b>.</p>
          {:else if i===1&&!outcome.active}<p>{name(result.forms[1])} didn’t activate in these tests.</p>{/if}
        {/each}
        {#each result.positionLinks??[] as link}
          <p title={positionHelp}>{positionReason(link,name(link.target),'This swap')}</p>
        {/each}
        {#each result.packLinks??[] as link}
          <p title={activationHelp}>Estimated activation for {name(link.target)} in this pack changed from <b>{chance(link.opportunities[0])}</b> to <b>{chance(link.opportunities[1])}</b>.</p>
        {/each}
        {#if result.lost.length}<p>Also loses {result.lost.map(name).join(', ')}.</p>{/if}
        {#if result.gained.length}<p>Also gains {result.gained.map(name).join(', ')}.</p>{/if}
        {#each result.links as link}
          <p title={activationHelp}>{name(link.target)} activated in {chance(link.before/result.n)} of runs before the swap and {chance(link.after/result.n)} after. {timingShift(link,'the swap')}</p>
        {/each}
        <small>Traffic effects may be absent. My Build is unchanged.</small>
      </div>
    {/if}
  </div>
{/if}

<style>
  .exchange{display:grid;gap:6px;border-top:1px solid var(--border);padding-top:10px}
  .select{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px;align-items:center}
  select{width:100%;min-height:34px;min-width:0;text-overflow:ellipsis}
  button{padding:7px 11px;background:var(--panel-raised);color:var(--accent-text);font-weight:600;border:1px solid var(--border);border-radius:8px}
  p,.ends{margin:4px 0}
  b{color:var(--text)}
  .ends{display:flex;flex-wrap:wrap;gap:4px 18px}
  small{font-size:var(--font-11)}
</style>
