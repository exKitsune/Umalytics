<script lang="ts">
  import {scenarioRows,type Sensitivity,type Risk,type Pack} from '../data/advisor-solo';

  export let source:Sensitivity;
  export let risk:Risk;
  export let pack:Pack;
  export let count:number|null|undefined;
  export let here:string;
  export let other:string;
  $: rows=scenarioRows(source,risk,count,here,other,pack);
  $: groups=[{title:'Strategy mix',items:rows.shape},{title:'Priority',items:rows.priority},{title:'Rival debuffers',items:rows.pressure}];
</script>

<details>
  <summary>
    Would the pick change?
    {#if rows.hint}
      <span>{rows.hint.label} · {rows.hint.slight?'Slight edge for ':''}{rows.hint.choice}</span>
    {/if}
  </summary>
  <p>Estimates change one setting at a time. Timing runs and fixed strategies stay the same.</p>
  {#each groups as group}
    {#if group.items.length}
      <table>
        <thead>
          <tr><th scope="col">{group.title}</th><th scope="col">Field estimate</th><th scope="col">Main advantage</th></tr>
        </thead>
        <tbody>
          {#each group.items as item}
            <tr class:current={item.current} aria-current={item.current?'true':undefined}>
              <th scope="row">{item.label}{#if item.current}<span class="selected">Current</span>{/if}</th>
              <td><b class:close={item.edge==='close'}>{item.choice}</b>{#if item.slight}<span>Slight edge</span>{/if}</td>
              <td>{item.reason||'—'}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    {/if}
  {/each}
</details>

<style>
  details{border-top:1px solid var(--border);margin-top:2px}
  summary{color:var(--accent-text);font-weight:620;cursor:pointer;padding:7px 0}
  summary span{background:var(--accent-soft);margin-left:6px;border-radius:6px;padding:3px 6px;display:inline-block}
  p{margin:0 0 8px}
  table{border-spacing:0;width:100%;text-align:left;margin-bottom:10px;table-layout:fixed;
    font-size:var(--font-12);line-height:1.35;overflow-wrap:anywhere}
  th,td{padding:6px 7px}
  th{font-weight:560}
  th:nth-child(1){width:29%}
  th:nth-child(2){width:29%}
  thead th{font-size:var(--font-11)}
  tbody th,b{color:var(--text);font-weight:620}
  tbody tr:nth-child(odd){background:var(--panel-raised)}
  tbody tr.current{background:var(--accent-soft)}
  tbody tr.current th,.selected{color:var(--accent-text)}
  tr>:first-child{border-radius:7px 0 0 7px}
  tr>:last-child{border-radius:0 7px 7px 0}
  tbody span{display:block;font-size:var(--font-11);font-weight:500}
  .close{color:var(--subtle);font-weight:500}
  @container optimizer (max-width:26em){
    th,td{padding:6px 4px}summary span{margin-left:0}
    th:nth-child(1),th:nth-child(2){width:30%}
  }
</style>
