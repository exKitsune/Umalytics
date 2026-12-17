<script lang="ts">
  import {skillName,type ReferenceData} from '../data/reference';
  import {skillIconKey} from '../data/game-icons';
  import GameIcon from './GameIcon.svelte';
  import {chance,frequency,fieldContribution,fieldInteraction,fieldVerdict,countEffect,pressureImpact,trialGap,relatedGroups,combinationLabel,positionHelp,activationHelp,positionReason,type Reason,type Combination,type Link} from '../data/advisor-solo';
  import {uncertain} from '../data/advisor-impact';
  import AdvisorFieldVerdict from './AdvisorFieldVerdict.svelte';
  import AdvisorSoloSplits from './AdvisorSoloSplits.svelte';
  export let distance:number;
  export let reference:ReferenceData;
  export let skills:Reason[];
  export let links:Link[];
  export let disabled:boolean;
  export let onPair:(pair:number[],budget:number)=>Promise<Combination>;
  const name=(id:number)=>skillName(reference,id);
  const delta=(seconds:number)=>Math.abs(1000*seconds).toFixed(1)+' ms';
  const choices=relatedGroups(skills,links);
  const ordinals=['First','Second','Third','Fourth','Fifth','Sixth'];
  let selected=choices[0]?.ids.slice()??skills.slice(0,2).map(s=>s.form);
  let records:Record<string,Combination>={},testing=false,error='';
  $: key=selected.join(',');
  $: result=records[key];
  $: count=selected.length;
  $: masks=1<<count;
  $: labels=Array.from({length:masks},(_,i)=>combinationLabel(selected.map(name),i));
  $: spare=skills.find(s=>!selected.includes(s.form));
  $: clear=result&&!uncertain({score:result.synergy,pairs:result.n,se:result.se});
  $: distinct=result&&!uncertain({score:result.joint,pairs:result.n,se:result.jointSE});
  $: before=result?.variants[0];
  $: after=result?.variants[masks-1];
  $: rows=count>2?[0,...selected.map((_,j)=>masks-1-(1<<j)),masks-1]:[0,1,2,3];

  function change(ids:number[]){
    selected=ids.slice();
    error='';
  }
  function signed(t:number,se:number){
    // Two-sided Bonferroni threshold for up to twelve displayed estimates.
    return (Math.abs(t)<=(count>4?2.87:2.74)*se?'≈ ':'')+(t>0?'+':t<0?'−':'')+delta(t);
  }
  function shortLabel(mask:number){
    if(count<3||!mask||mask===masks-1)return labels[mask];
    return 'Without '+name(selected[Math.log2(masks-1-mask)]);
  }
  async function test(budget:number){
    const ids=selected.map(form=>skills.find(s=>s.form===form)?.purchase);
    if(testing||disabled||ids.some(id=>id==null))return;
    testing=true;error='';
    const id=key;
    try{
      const value=await onPair(ids as number[],budget);
      records={...Object.fromEntries(Object.entries(records).slice(-11)),[id]:value};
    }catch(e){error=String(e)}finally{testing=false}
  }
</script>

{#snippet cases(list:number[],all=false)}
  {@const current=result}
  <table>
    <thead><tr><th>Purchases</th><th>Baseline time</th><th>Exhausted</th></tr></thead>
    <tbody>
      {#each list as k}
        {@const v=current.variants[k]}
        <tr><td>{all?labels[k]:shortLabel(k)}</td><td>{v.time.toFixed(3)} s</td><td>{frequency(v.empty/current.n)}</td></tr>
      {/each}
    </tbody>
  </table>
{/snippet}

<details class="combination">
  <summary>How do these skills work together?</summary>
  {#if choices.length}
    <div class="suggestions">
      {#each choices as choice}
        <button type="button" disabled={disabled||testing} class="trigger" aria-pressed={key===choice.ids.join(',')}
          title={'Choose purchases that help activate '+name(choice.target)} onclick={()=>change(choice.ids)}>
          <GameIcon name={skillIconKey(reference,choice.target)} size={21}/>{name(choice.target)} · {choice.ids.length} skills
        </button>
      {/each}
    </div>
  {/if}
  <div class="select-pair">
    {#each selected as form,j}
      <div class="choice">
        <GameIcon name={skillIconKey(reference,form)} size={26}/>
        <select aria-label={ordinals[j]+' purchase'} disabled={disabled||testing} value={form}
          onchange={e=>change(selected.map((s,k)=>k===j?+e.currentTarget.value:s))}>
          {#each skills as item}
            <option disabled={item.form!==form&&selected.includes(item.form)} value={item.form}>{name(item.form)}</option>
          {/each}
        </select>
        {#if count>2}
          <button type="button" class="remove" disabled={disabled||testing} aria-label={'Remove '+name(form)+' from test'}
            onclick={()=>change(selected.filter((_,k)=>k!==j))}>×</button>
        {/if}
      </div>
    {/each}
  </div>
  <div class="actions">
    {#if count<ordinals.length&&spare}<button type="button" disabled={disabled||testing} onclick={()=>change([...selected,spare!.form])}>+ Add skill</button>{/if}
    {#if result}
      <button type="button" disabled={disabled||testing} onclick={()=>test(20000)}
        title="Split a budget of 20,000 new trials equally across all combinations.">{testing?'Testing…':result.n<Math.floor(20000/masks)?'Run a deeper check':'Test again'}</button>
    {:else}
      <button type="button" disabled={disabled||testing} onclick={()=>test(4096)}>{testing?'Testing…':'Test together'}</button>
    {/if}
  </div>
  <small>{masks} combinations · {(result?.n??4096/masks).toLocaleString()} matched trials each. Other purchases stay fixed.</small>
  {#if error}<p role="alert">{error}</p>{/if}
  {#if result}
    <div class="outcome" aria-live="polite">
      {#if result.field}<AdvisorFieldVerdict result={result.field} here="buying the group" other="skipping the group"/>{/if}
      {#each result.interactions??[] as change}
        <p class="interaction" title="Compares the effect of buying these skills together with buying each separately, averaged over the other purchases. This can depend on a third skill.">
          {fieldInteraction(change,selected.map(name),links,selected,name)}
        </p>
      {/each}
      <p>
        {#if distinct}
          Buying {count===2?'both':'all '+count} was <b>{delta(result.joint)} {result.joint>0?'faster':'slower'}</b> than buying {count===2?'neither':'none of them'}.
        {:else}
          The difference in baseline time was too small to call.
        {/if}
        {#if clear}
          The combination saved <b>{delta(result.synergy)} {result.synergy>0?'more':'less'}</b> than the sum of the individual time savings.
        {:else}
          There was no clear extra time gain from combining them.
        {/if}
      </p>
      {#if result.countChange}<p>{countEffect(result.countChange,name)}</p>{/if}
      {#if result.exhaustion}<p>{pressureImpact(result.exhaustion,'taking these skills together')}</p>{/if}
      <div class="range">
        <span>Best 10% <b>{trialGap(after.fast,before.fast)}</b></span>
        <span>Slowest 10% <b>{trialGap(after.slow,before.slow)}</b></span>
      </div>
      <AdvisorSoloSplits {distance} samplesPerBuild={result.n} checkpoints={result.checkpoints} finish={{value:result.joint,se:result.jointSE}} subject={count===2?'Both versus neither':'All versus none'}/>
      {#each result.links as link}
        <p title={activationHelp}><b>{name(link.target)}</b> activated in <b>{chance(link.counts[0]/result.n)}</b> of tests with {count===2?'neither':'none'} and
          <b>{chance(link.counts[masks-1]/result.n)}</b> with {count===2?'both':'all '+count}.</p>
        <div class="projections">
          {#each rows as k}
            {@const v=link.counts[k]/result.n}
            <span>{shortLabel(k)}</span><span class="band"><span style:width={100*v+'%'}></span></span><b>{chance(v)}</b>
          {/each}
        </div>
      {/each}
      {#each result.positionLinks??[] as link}
        <p title={positionHelp}>{positionReason(link,name(link.target),'Taking these skills together')}</p>
      {/each}
      {#each result.packLinks??[] as link}
        <p title={activationHelp}>Estimated chance to activate {name(link.target)} in this pack</p>
        <div class="projections">
          {#each rows as k}
            {@const v=link.opportunities[k]}
            <span>{shortLabel(k)}</span><span class="band"><span style:width={100*v+'%'}></span></span><b>{chance(v)}</b>
          {/each}
        </div>
      {/each}
      <table>
        <thead><tr><th>Skill{result.field?' · Field estimate':''}</th><th>Time share</th><th>Added last</th></tr></thead>
        <tbody>
          {#each result.credits as r,j}
            <tr>
              <td>{name(selected[j])}
                {#if r.field}
                  {@const why=fieldVerdict(r.field,'keeping this skill','skipping this skill')}
                  <small class="judgment" class:keep={r.field.edge==='here'} class:skip={r.field.edge==='other'}
                    title={why.title+'. '+why.note}>{fieldContribution(r.field)}</small>
                {/if}
              </td>
              <td>{signed(r.value,r.se)}</td><td>{signed(r.last,r.lastSE)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
      <small>{#if result.field}The field estimate checks each skill with the others equipped. {/if}Time share averages time saved over every purchase order. Added last keeps the others equipped. ≈ means uncertain.</small>
      {#if count>2}
        <details><summary>All {masks} combinations</summary>{@render cases(labels.map((_,j)=>j),true)}</details>
      {:else}
        {@render cases(rows)}
      {/if}
      {#if result.changed.length}<p>These choices also change the equipped tiers for {result.changed.map(name).join(', ')}.</p>{/if}
    </div>
  {/if}
</details>

<style>
  .judgment{display:block;font-weight:570;margin-top:2px}
  .judgment.keep{color:var(--accent-text)}
  .judgment.skip{color:var(--warning-text,var(--text))}
  .interaction{font-weight:560;color:var(--text)}
  .projections{display:grid;grid-template-columns:minmax(96px,1fr) 1.15fr 3.5em;align-items:center;gap:4px 10px;margin:0 0 10px}
  .projections b{text-align:right;font-variant-numeric:tabular-nums}
  .band{background:var(--border);height:6px;border-radius:6px}
  .band span{display:block;background:var(--accent-text);height:100%;border-radius:inherit}
  details{border-top:1px solid var(--border);padding:8px 0}
  details details{margin-top:8px}
  summary{font-weight:615;color:var(--text);cursor:pointer}
  .select-pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin:11px 0 7px}
  .choice,.actions,.suggestions,.trigger,.range{display:flex;align-items:center;gap:6px}
  .choice{min-width:0}
  .suggestions,.actions,.range{margin:8px 0;flex-wrap:wrap}
  .range{gap:4px 14px}
  .range b{font-variant-numeric:tabular-nums}
  select{width:100%;min-width:0;min-height:34px;text-overflow:ellipsis}
  button{padding:7px 11px;border:1px solid var(--border);border-radius:8px;background:var(--panel-raised);color:var(--accent-text);font-weight:580}
  button:hover:not(:disabled),.trigger[aria-pressed=true]{border-color:var(--accent-text);background:color-mix(in srgb,var(--accent-text) 8%,var(--panel-raised))}
  .trigger{min-height:31px;font-size:var(--font-12);padding:4px 8px}
  .remove{padding:3px 7px;color:var(--subtle);font-size:var(--font-15)}
  table{border-collapse:collapse;width:100%;margin:9px 0;font-variant-numeric:tabular-nums}
  th,td{text-align:right;border-bottom:1px solid var(--border);padding:5px 6px;white-space:nowrap}
  th:first-child,td:first-child{text-align:left;white-space:normal;overflow-wrap:anywhere}
  th{font-size:var(--font-11);font-weight:550}
  tr:last-child td{border-bottom:0}
  p{margin:8px 0}
  b{color:var(--text)}
  small{font-size:var(--font-11);color:var(--subtle)}
  @container optimizer (max-width:35em){.select-pair{grid-template-columns:1fr}}
</style>
