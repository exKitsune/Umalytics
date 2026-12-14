<script lang="ts">
  import {impactLabel,uncertain,type Estimate,type ImpactRow} from '../data/advisor-impact';
  import {skillName,type ReferenceData} from '../data/reference';

  export let rows:ImpactRow[];
  export let reference:ReferenceData;
  export let goal:string;
  export let checked:boolean;
  export let unit:string;
  let expanded:number|null|undefined;
  $: averages=rows.some(r=>r.average);
  $: lower=rows.filter(r=>{
    const s=checked?r.checked:r.average;
    return s && s.score<0 && !uncertain(s);
  });
</script>

{#snippet effect(s:Estimate,open:boolean,builds?:number)}
  <b class:clear={!uncertain(s)}>{impactLabel(s,unit)}</b>
  {#if open}
    {#if s.gained!=null && s.lost!=null}
      <span>{s.gained} {s.gained===1?'win':'wins'} gained · {s.lost} lost</span>
    {/if}
    <span>{s.pairs.toLocaleString()} matched {s.pairs===1?'race':'races'}{builds?' · '+builds+(builds===1?' build':' builds'):''}</span>
    {#if s.bounds}<span>95% range {s.bounds[0].toFixed(2)} to {s.bounds[1].toFixed(2)} pp</span>{/if}
  {/if}
{/snippet}

{#if rows.length}
  <details>
    <summary>{checked?'Compare negative estimates':'Why include a skill with a negative score?'}</summary>
    <p>Advisor ranks whole builds in fresh races. Removing one purchase can have different effects in different combinations.
      {#if goal==='team'}A win that moves between teammates leaves the team win rate unchanged.{/if}
    </p>
    <p class="finding">
      {#if lower.length}
        {#if checked}Removing {lower.map(r=>skillName(reference,r.id)).join(', ')}{lower.length>1?' one at a time':''} improved the result. Try a swap in My Build.
        {:else}A negative average can flag a weak purchase. Try an alternative in My Build.{/if}
      {:else if checked}No clear penalty showed up in this build.
      {:else}Every negative average here is close enough to zero that chance could explain it.{/if}
    </p>
    <table>
      <thead><tr><th scope="col">Skill</th>{#if averages}<th scope="col">Across builds</th>{/if}{#if checked}<th scope="col">This build</th>{/if}</tr></thead>
      <tbody>
        {#each rows as row,i (row.id)}
          {@const open=expanded===undefined?i===0:expanded===row.id}
          <tr class:open>
            <th scope="row">
              <button aria-expanded={open} onclick={()=>expanded=open?null:row.id}>
                <span aria-hidden="true">{open?'▾':'▸'}</span>{skillName(reference,row.id)}
              </button>
            </th>
            {#if averages}<td>{#if row.average}{@render effect(row.average,open,row.average.pairedBuilds)}{:else}—{/if}</td>{/if}
            {#if checked}<td>{#if row.checked}{@render effect(row.checked,open)}{:else}—{/if}</td>{/if}
          </tr>
        {/each}
      </tbody>
    </table>
    {#if goal!=='time'}<small>{unit==='pp'?'pp = percentage points of '+(goal==='team'?'team':'personal')+' win rate. ':''}The check leaves freed SP unspent and rechecks evolutions.</small>{/if}
  </details>
{/if}

<style>
  details{margin:8px 0;font-size:var(--font-12);line-height:1.45}
  summary{cursor:pointer;color:var(--accent-text);font-weight:600}
  p{margin:6px 0}
  .finding{font-weight:550;color:var(--text)}
  table{table-layout:fixed;font-size:var(--font-12)}
  th,td{height:auto;white-space:normal;padding:6px;border-bottom:1px solid var(--border);text-align:right;vertical-align:top;overflow-wrap:anywhere}
  th{position:static;background:none}
  th:first-child{text-align:left;width:36%;padding-left:2px}
  tbody th{padding-block:0;text-transform:none;letter-spacing:normal;font-size:inherit}
  button{font:inherit;width:100%;justify-content:flex-start;align-items:baseline;text-align:left;background:none;color:var(--text);border:0;padding:6px 2px;white-space:normal}
  button span,button:hover{color:var(--accent-text)}
  .open{background:var(--panel)}
  b{font-weight:500}.clear{color:var(--text);font-weight:650}
  td span,small{display:block;font-size:var(--font-11);color:var(--subtle)}
  small{margin-top:6px}
</style>
