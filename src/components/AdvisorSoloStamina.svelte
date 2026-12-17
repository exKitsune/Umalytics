<script lang="ts">
  import {frequency,fieldRisk,fieldRiskRange,rivalRange,debufferLabel,staminaError,type Stamina,type Endurance} from '../data/advisor-solo';

  export let health:Stamina;
  export let normal:Stamina|undefined;
  export let field:Endurance|undefined;
  export let rival:Endurance|undefined;
  export let rivalName:string;
  $: estimates=field?.estimates??[];
  $: selected=field?.count;
  $: last=estimates.length-1;
  const signed=(value:number)=>Math.abs(value)<.05?'0.0%':(value>0?'+':'')+value.toFixed(1)+'%';
</script>

<details>
  <summary>
    {#if field}
      <span>Estimated exhaustion in traffic
        <b>{fieldRiskRange(field)}</b>
        <small>{rivalRange(field)}</small>
      </span>
    {/if}
    <span title="Enough stamina for the earliest full spurt">Full spurt affordable <b>{frequency(health.full)}</b></span>
    <span title="Average spare HP at the first spurt decision">Mean reserve <b>{signed(health.margin)}</b></span>
  </summary>
  {#if field}
    <div class="exhaustion">
      <h5>Chance of running out of HP in traffic</h5>
      <div class="scale" style:--columns={estimates.length}>
        {#each estimates as value,i}
          <div class:chosen={i===selected}>
            <b>{fieldRisk(value)}</b>
            <div class="bar"><i style:width={value*100+'%'}></i></div>
            <small>{debufferLabel(i)}</small>
          </div>
        {/each}
      </div>
      {#if rival&&rival.estimates.length===estimates.length}
        <p>{rivalName} · {selected==null
          ?fieldRisk(rival.estimates[0])+' with none, '+fieldRisk(rival.estimates[last])+' with '+debufferLabel(last)
          :fieldRisk(rival.estimates[selected])+' with '+debufferLabel(selected).toLowerCase()}.</p>
      {/if}
      <p>Debuff timing and strength vary.
        Average error in past tests was {staminaError(field)} percentage points{selected==null?' depending on the count':''}.</p>
    </div>
    <h5>Stamina breakdown</h5>
  {/if}
  <p>At the first spurt decision, the engine budgets HP to 60 m from the finish.
    A negative reserve means a shortfall. Later recoveries can change the plan.</p>
  {#if normal}<p>Without the drain, <b>{frequency(normal.full)}</b> could afford a full spurt.</p>{/if}
  <table>
    <thead>
      <tr>
        <th scope="col">First ran out of HP</th>
        {#if normal}<th scope="col">No drain</th>{/if}
        <th scope="col">{normal?'With drain':'Baseline'}</th>
      </tr>
    </thead>
    <tbody>
      {#each [['Before the last 60 m','critical'],['In the last 60 m','late']] as [label,field]}
        {@const key=field as 'critical'|'late'}
        <tr>
          <th scope="row">{label}</th>
          {#if normal}<td>{frequency(normal[key])}</td>{/if}
          <td>{frequency(health[key])}</td>
        </tr>
      {/each}
    </tbody>
  </table>
</details>

<style>
  details{padding:0 0 9px}
  summary{cursor:pointer;border-radius:6px;padding:2px 0;color:var(--accent-text)}
  summary:hover,summary:focus-visible{text-decoration:underline}
  summary span{display:inline-block;color:var(--subtle);margin-right:10px} summary span b{white-space:nowrap}
  b,td{font-weight:610;color:var(--text)}
  b{margin-left:3px}
  p{margin:4px 0 6px}
  h5{font-size:inherit;font-weight:620;color:var(--text);margin:7px 0 5px}
  summary small{font-size:var(--font-11);margin-left:4px}
  .exhaustion{border-bottom:1px solid var(--border);margin:8px 0;padding-bottom:3px}
  .scale{display:grid;grid-template-columns:repeat(var(--columns),minmax(0,1fr));gap:5px;margin:7px 0 9px}
  .scale>div{background:var(--panel-raised);text-align:center;padding:6px 4px;border-radius:9px;min-width:0}
  .scale>div.chosen{outline:1px solid var(--accent-text)}
  .scale>div.chosen b{color:var(--accent-text)}
  .bar{overflow:hidden;margin:4px 6px;height:5px;background:var(--border);border-radius:4px}
  .bar i{display:block;height:100%;border-radius:4px;background:#dd9060}
  .scale small{font-size:var(--font-11)}
  @container optimizer (max-width:36em){.scale{grid-template-columns:repeat(auto-fit,minmax(min(82px,100%),1fr))}}
  table{border-collapse:collapse;max-width:100%;width:100%;background:var(--panel-raised);border-radius:9px;overflow:hidden;font-size:var(--font-11)}
  th,td{padding:5px 9px;text-align:right}
  th{font-weight:500}
  th:first-child{text-align:left}
  tbody tr{border-top:1px solid var(--border)}
</style>
