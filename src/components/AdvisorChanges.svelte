<script lang="ts">
  import {changedSkills,type ComparisonStats,type WinChanges} from '../data/advisor-changes';
  import {skillName,skillSummary,type ReferenceData} from '../data/reference';
  import {skillIconKey} from '../data/game-icons';
  import GameIcon from './GameIcon.svelte';

  type Row={
    ids:number[];evolved:number[];cost:number;label:string;samples:number;
    against?:Record<string,ComparisonStats>;gap?:{leader:string;changes?:WinChanges}
  };
  export let reference:ReferenceData;
  export let selection:Row;
  export let numbered:Row[];
  export let manual:Row|undefined;
  export let options:{id:number;gold:number}[];
  export let owned:number[];
  export let inspect:(id:number)=>void;
  let against='';
  $: targets=numbered.map((row,i)=>({row,name:'Build '+(i+1)}))
    .concat(manual&&!numbered.includes(manual)?[{row:manual,name:'My Build'}]:[])
    .filter(({row})=>row!==selection);
  $: target=targets.find(t=>t.row.label===against)??targets.find(t=>t.row.label===selection.gap?.leader)??targets[0];
  $: swaps=target?changedSkills(target.row,selection,options,owned):undefined;
  $: result=target?selection.against?.[target.row.label]:undefined;
  $: changes=result?.changes??(selection.gap?.leader===target?.row.label?selection.gap?.changes:undefined);
  const sign=(x:number)=>(x>0?'+':'')+x.toFixed(2);
</script>

{#if target&&swaps}
  <details class="swaps" open>
    <summary>Compare with {target.name}
      <b>{swaps.added.length} in · {swaps.removed.length} out · {swaps.cost?(swaps.cost>0?'+':'−')+Math.abs(swaps.cost)+' SP':'Same SP'}</b>
    </summary>
    <div class="head">
      <div class="targets" role="group" aria-label="Compare purchases with">
        {#each targets as t (t.row.label)}
          <button type="button" aria-pressed={target===t} onclick={()=>against=t.row.label}>
            {t.name}
          </button>
        {/each}
      </div>
      {#if changes}<span>{selection.samples.toLocaleString()} matched races</span>{/if}
    </div>
    <div class="pair">
      {#each [swaps.added,swaps.removed] as skills,i}
        <div>
          <strong>{i?'Only in '+target.name:'Only in this build'}</strong>
          {#each skills as id}
            <button class="skill" aria-haspopup="dialog" onclick={()=>inspect(id)} title={skillSummary(reference,id)}>
              <GameIcon name={skillIconKey(reference,id)} size={23}/>
              <span>{skillName(reference,id)}</span>
            </button>
          {:else}<small>None</small>{/each}
        </div>
      {/each}
    </div>
    {#if changes}
      <table>
        <thead><tr><th>Wins vs. {target.name}</th><th>Gained</th><th>Lost</th><th>Net</th></tr></thead>
        <tbody>
          {#each ['Personal','Team'] as label,i}
            {@const gained=changes.won+(i?changes.allyWon:changes.fromAlly)}
            {@const lost=changes.lost+(i?changes.allyLost:changes.toAlly)}
            {@const range=i?result?.team:result?.personal}
            <tr>
              <th scope="row">{label}</th>
              <td>{gained.toLocaleString()}</td>
              <td>{lost.toLocaleString()}</td>
              <td>
                <strong>{sign(100*(gained-lost)/selection.samples)} pp</strong>
                {#if range}
                  <span class="range" title={'95% range from '+sign(range[0]*100)+' to '+sign(range[1]*100)+' percentage points across both win rates and all finalists.'}>
                    {range[0]>0?'Higher':range[1]<0?'Lower':'Too close to call'}
                  </span>
                {/if}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
      <small title="A win changing hands between teammates only affects personal win rate.">Team still won · {changes.fromAlly.toLocaleString()} switched to your runner · {changes.toAlly.toLocaleString()} switched to a teammate</small>
    {/if}
  </details>
{/if}

<style>
  .swaps{color:var(--subtle);font-size:var(--font-12);font-variant-numeric:tabular-nums;margin:10px 0}
  summary{cursor:pointer;line-height:1.65;color:var(--accent-text);font-weight:600}
  summary b{margin-left:8px;color:var(--text);font-weight:600}
  .swaps[open]{padding:8px 12px;background:var(--accent-soft);border-radius:8px}
  .targets,.skill,.head{display:flex;align-items:center;gap:8px}
  .head{justify-content:space-between;flex-wrap:wrap;margin:10px 0}
  .targets{flex-wrap:wrap;gap:5px}
  .targets button{padding:6px 14px;border-radius:7px;background:var(--panel);border:1px solid var(--border);font-size:inherit}
  .targets button[aria-pressed=true]{background:var(--accent);color:#142009;border-color:var(--accent);font-weight:650}
  .targets button:hover{border-color:var(--accent)}
  .pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:9px 0 2px}
  strong{font-weight:600;color:var(--text)}
  .skill{padding:2px 0;margin:3px 0;min-height:23px;max-width:100%;text-align:left;white-space:normal;overflow-wrap:anywhere;
    font:inherit;color:var(--text);border:none;background:none}
  .skill:hover span{text-decoration:underline;text-underline-offset:3px}
  small{display:block;margin:6px 0;font-size:inherit}
  table{width:100%;border-collapse:collapse;margin:8px 0;font-size:inherit}
  td,th{text-align:right;border-bottom:1px solid var(--border);font-weight:500;padding:6px 3px}
  th:first-child{text-align:left}
  .range{display:block;font-size:var(--font-11);font-weight:400}
</style>
