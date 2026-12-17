<script lang="ts">
  import {getSkillReference,skillName,type ReferenceData} from '../data/reference';
  import {spurtBand} from '../data/advisor-tradeoffs';
  import {skillIconKey} from '../data/game-icons';
  import GameIcon from './GameIcon.svelte';
  import AdvisorScenarioCheck from './AdvisorScenarioCheck.svelte';
  import AdvisorFieldVerdict from './AdvisorFieldVerdict.svelte';
  import AdvisorSoloSplits from './AdvisorSoloSplits.svelte';
  import AdvisorSoloPair from './AdvisorSoloPair.svelte';
  import AdvisorSoloStamina from './AdvisorSoloStamina.svelte';
  import AdvisorSoloSwap from './AdvisorSoloSwap.svelte';
  import type {Choice} from '../data/advisor-shop';
  import {uncertain,impactHelp,impactPercent,fieldSummary,type FieldRank} from '../data/advisor-impact';
  import {asEstimate,chance,countEffect,strategyShares,decision,fieldChanges,purchaseDecision,frequency,locations,timingShift,type Swap,packChoices,riskChoices,packCondition,phases,timingReason,soloComparison,
    pressureImpact,positionHelp,activationHelp,positionReason,type Combination,type Evidence,type Pack,type Risk,type SoloCheck,type SoloResult} from '../data/advisor-solo';

  export let reference:ReferenceData;
  export let row:SoloResult;
  export let distance:number;
  export let numbered:SoloResult[];
  export let against:string;
  export let manual:SoloResult|undefined;
  export let expectation:{size?:number;outfits:number;mix:number[];known?:number;blocked?:number[]}|undefined;
  export let inspect:(id:number)=>void;
  export let pack:Pack;
  export let risk:Risk;
  export let debuffers:number|undefined;
  export let locked:number[];
  export let owned:number[];
  export let offers:Choice[];
  export let ratings:Map<number,FieldRank>;
  export let budget:number;
  export let excluded:number[];
  export let onSwap:(swap:number[])=>Promise<Swap>;
  export let evidence:Evidence|undefined;
  export let checking:boolean;
  export let disabled:boolean;
  export let checked:boolean;
  export let onCheck:()=>void;
  export let onPair:(pair:number[],budget:number)=>Promise<Combination>;

  const name=(id:number)=>skillName(reference,id);
  const seconds=(t:number)=>{const ms=Math.round(t*1000);return Math.floor(ms/60000)+':'+(ms%60000/1000).toFixed(3).padStart(6,'0')};
  const activation=(entry:SoloResult,id:number)=>(entry.activations?.[id]??0)/entry.samples;
  const styles=['Front Runner','Pace Chaser','Late Surger','End Closer'];
  const colors=['#529ee9','#39be92','#ddb83c','#f28a4b'];
  let selected=0,drawer:HTMLDetailsElement;
  const maxLink=(item:SoloCheck)=>Math.max(0,...(item.links??[]).filter(x=>x.clear).map(x=>x.withSkill-x.without));
  $: info=row.advice!;
  $: traffic=pack!=='alone';
  $: best=numbered[0]===row;
  $: thisName=numbered.includes(row)?'Build '+(numbered.indexOf(row)+1):'My Build';
  $: targets=[...numbered,...(manual&&!numbered.includes(manual)?[manual]:[])].filter(r=>r!==row);
  $: rival=targets.find(r=>r.label===against)??targets.find(r=>r.label===info.alternative)
        ??targets.find(r=>r.label===row.gap?.leader)??targets[0];
  $: rivalName=rival&&numbered.includes(rival)?'Build '+(numbered.indexOf(rival)+1):'My Build';
  $: skills=Object.values(info.skills).sort((a,b)=>Number(!!b.purchase)-Number(!!a.purchase)||name(a.form).localeCompare(name(b.form)));
  $: bought=skills.filter(s=>s.purchase!=null);
  $: swings=skills.filter(s=>s.front!=null&&s.late!=null).sort((a,b)=>Math.abs(b.front!-b.late!)-Math.abs(a.front!-a.late!));
  $: biggest=swings[0];
  $: changes=traffic?fieldChanges(row,rival):[];
  $: checks=evidence?.items??[];
  $: keyLink=checks.filter(item=>maxLink(item)>0).sort((a,b)=>maxLink(b)-maxLink(a))[0];
  $: benefit=checks.filter(item=>item.value>0).sort((a,b)=>b.value-a.value)[0];
  $: firstSkill=keyLink?.form??biggest?.form??benefit?.form??skills[0]?.form;
  $: skill=info.skills[selected]??info.skills[firstSkill];
  $: rating=ratings.get(skill?.form);
  $: spurt=skill&&spurtBand(getSkillReference(reference,skill.form)?.branches,skill.fieldSize??9);
  $: result=checks.find(item=>item.form===skill?.form);
  $: initial=skill?.purchase!=null?info.checks?.[skill.purchase]:undefined;
  $: explanation=initial?purchaseDecision(initial):'';
  $: links=info.links.filter(link=>link.target===skill?.form||link.sources.includes(skill?.form));
  $: stable=!!(evidence&&result&&!uncertain(asEstimate(result,evidence.n)));
  $: focusLink=keyLink?.links?.filter(link=>link.clear).sort((a,b)=>(b.withSkill-b.without)-(a.withSkill-a.without))[0];
  $: riskLabel=riskChoices.find(([key])=>key===risk)?.[1];
  $: size=expectation?.size??9;
  $: shares=strategyShares(expectation?.mix??[],expectation?.known,size);
  $: packLabel=expectation?.known===size-1?'Your lineup':packChoices.find(([key])=>key===pack)?.[1];
  $: headline=rival?decision(info.comparisons?.[rival.label]??(info.alternative===rival.label?info.reasons:undefined)):'';
  $: comparison=rival?soloComparison(row,rival,rivalName):'';
  $: preference=rival&&traffic?info.fieldAgainst?.[rival.label]:undefined;
  function open(form:number){
    selected=form;
    if(drawer)drawer.open=true;
  }
  export function why(form:number){
    open(form);
    drawer?.scrollIntoView({block:'nearest'});
    drawer?.querySelector('select')?.focus({preventScroll:true});
  }
</script>

{#snippet chip(id:number)}
  <button type="button" class="chip" onclick={()=>why(id)}><GameIcon name={skillIconKey(reference,id)} size={19}/>{name(id)}</button>
{/snippet}

<section aria-label="Custom race analysis">
  <div class="top">
    <h4>{best?'Why this build?':numbered.includes(row)?'How this build compares':'Your build'}</h4>
    <span>{traffic?size+' runners · ':''}{packLabel} · {riskLabel}</span>
  </div>
  <div class="timing">
    {#each [['Peak',row.fastDecile,'upside','Average of the fastest 10%'],[row.medianTime!=null?'Typical':'Average',row.medianTime??row.finishTime,'balanced',row.medianTime!=null?'Median finish time':'Mean finish time'],['Slowest 10%',row.slowDecile,'reliable','Average of the slowest 10%']] as part}
      {#if typeof part[1]==='number'}
        <div class:priority={risk===part[2]} title={part[3]+' across matched timing tests'}><small>{part[0]}</small><b>{seconds(part[1])}</b></div>
      {/if}
    {/each}
    <div class:priority={risk==='reliable'} title="How often HP reached zero before accounting for traffic"><small>Baseline exhaustion</small><b>{frequency((row.empty??0)/row.samples)}</b></div>
  </div>
  {#if row.health}<AdvisorSoloStamina health={row.health} normal={row.normalHealth} field={info.endurance} rival={rival?.advice?.endurance} {rivalName}/>{/if}
  <div class="findings">
    {#if preference}
      <AdvisorFieldVerdict result={preference} here={thisName} other={rivalName}/>
    {/if}
    {#if comparison}
      <p>{comparison}
        {#if best&&headline&&!preference}
          {info.original?'The original search favored this build. ':''}{headline}
        {/if}
      </p>
    {/if}
    {#if preference?.scenarios}
      <AdvisorScenarioCheck source={preference.scenarios} {risk} {pack} count={debuffers} here={thisName} other={rivalName}/>
    {/if}
    {#if changes.length}
      <div class="field-changes" role="group" aria-label="Estimated activation in competition">
        <span>Unique to this build</span><span title={impactHelp}>Impact</span><span>Est. active</span>
        {#each changes as difference}
          {@render chip(difference.form)}
          {@const rank=ratings.get(difference.form)}
          <b title={rank?impactHelp+' '+fieldSummary(rank):'No impact estimate'}>{rank?impactPercent(rank)+'%':'—'}</b>
          <b>{frequency(difference.estimated)}</b>
        {/each}
      </div>
    {/if}
    {#if keyLink&&focusLink&&evidence&&maxLink(keyLink)>=Math.max(3,.08*evidence.n)&&focusLink.clear}
      <p>{@render chip(keyLink.form)} helps trigger {@render chip(focusLink.target)}.
        Removing it changed the activation rate from <b>{chance(focusLink.withSkill/evidence.n)}</b> to <b>{chance(focusLink.without/evidence.n)}</b> in {evidence.n} matched trials.</p>
    {:else if benefit&&evidence&&benefit.value>=.0005&&!uncertain(asEstimate(benefit,evidence.n))}
      <p>Removing {@render chip(benefit.form)} slowed this build by <b>{Math.round(benefit.value*1000)} ms</b> on average in {evidence.n} matched trials.</p>
    {/if}
    {#if biggest&&!changes.some(x=>x.form===biggest.form)&&biggest.front!=null&&biggest.late!=null&&Math.abs(biggest.front-biggest.late)>=.10}
      <p>{@render chip(biggest.form)} depends on the field.
        Estimated activation is <b>{chance(biggest.front)}</b> in a front-heavy pack and <b>{chance(biggest.late)}</b> in a closer-heavy pack.</p>
    {/if}
  </div>
  {#if skills.length}
    <details bind:this={drawer}>
      <summary>Why this skill?</summary>
      <div class="selector">
        <GameIcon name={skillIconKey(reference,skill.form)} size={32}/>
        <select aria-label="Explain a skill" value={skill.form} onchange={e=>selected=+e.currentTarget.value}>
          {#each skills as s (s.form)}
            <option value={s.form}>{name(s.form)}{s.purchase==null?' · Learned':''}</option>
          {/each}
        </select>
        <button class="definition" onclick={()=>inspect(skill.form)}>Details</button>
      </div>
      <div class="answer">
        {#if skill.purchase==null}<span class="small">Already learned</span>
        {:else if skill.price!=null}
          <span class="small">{skill.price} SP{locked.includes(skill.purchase)?' · Required by your lock':''}</span>
        {/if}
        {#if spurt&&spurt.first>1}
          <p>To help catch the leader, this needs positions {spurt.first}–{spurt.last} on a straight during the last spurt. Leading throughout prevents activation. If you’re usually too far back, test more mid-race speed or earlier acceleration.</p>
        {:else}
          <p>{timingReason(skill)||getSkillReference(reference,skill.form)?.description||''} {packCondition(skill)}</p>
        {/if}
        {#if skill.countBonus!=null}
          <p>Each other learned skill adds 1% to this effect, up to 20%. This build gives <b>+{skill.countBonus}%</b>.</p>
        {/if}
        {#if skill.targetsRivals&&skill.tags.some(t=>['delay','launch','kick','recover','finish','position','velocity','passive'].includes(t))}
          <p>This skill also affects other runners. Their losses aren’t included in your time gain.</p>
        {/if}
        {#each links as link}
          <p>
            {#if link.phase==='randomGold'}
              {#if link.target===skill.form}Can still activate through {#each link.sources as id}{@render chip(id)}{/each}.
              {:else}Can trigger {@render chip(link.target)} even though its usual conditions fail.{/if}
            {:else if link.phase==='coincident'}
              {#if link.target===skill.form}Another skill needs to activate in the same stretch.
              {:else}Can trigger {@render chip(link.target)} if both timing windows overlap.{/if}
            {:else if link.target===skill.form&&link.boost}Gets a stronger effect after {link.need} {phases[link.phase]}.
            {:else if link.target===skill.form}Needs {link.need} {link.need===1&&link.phase==='heal'?'recovery':phases[link.phase]}.
            {:else}Can help {@render chip(link.target)} reach {link.need} {link.need===1&&link.phase==='heal'?'recovery':phases[link.phase]}.{/if}
            {#if link.target===skill.form&&!link.sources.length&&link.phase!=='randomGold'}
              No other skill in this build appears to meet that requirement.
            {:else if link.target===skill.form&&link.sources.length&&link.phase!=='randomGold'}
              <span>Possible contributors</span>
              {#each link.sources as id}{@render chip(id)}{/each}
            {/if}
          </p>
        {/each}
        {#if skill.windows?.length&&skill.lateStart&&skill.distance}
          {@const distance=skill.distance}
          <div class="course" title="These approximate zones use course geometry. The runner still has to meet the other conditions.">
            <div>Possible trigger zones <b>{locations(skill.windows)}</b></div>
            <div class="strip" aria-hidden="true">
              {#each skill.windows as [a,b]}
                <span style:left={100*a/distance+'%'} style:width={100*(b-a)/distance+'%'}></span>
              {/each}
            </div>
            <div class="meters"><span>Start</span><span>Late race · {skill.lateStart} m</span><span>{distance} m</span></div>
          </div>
        {/if}
        <div class="rates">
          {#if skill.opportunity!=null}<span class="projection" title={activationHelp}>Estimated activation <b>{frequency(skill.opportunity)}</b></span>
          {:else}<span>Activation <b>{chance(activation(row,skill.form))}</b></span>{/if}
          {#if rating}
            <span title={impactHelp}>Impact <b>{impactPercent(rating)}%</b></span>
            {#if rating.perSP!=null}<span title={impactHelp}>Per SP <b>{impactPercent(rating,true)}%</b></span>{/if}
          {/if}
          {#if skill.opportunity==null&&row.triggerTime?.[skill.form]!=null}<span>First activation <b>{row.triggerTime[skill.form].toFixed(1)} s</b></span>{/if}
        </div>
        {#if rating}<p>{fieldSummary(rating)}</p>{/if}
        {#if skill.paceShift}
          <p class="caution" title="Estimated change from the mixed-field forecast with the same stats and course. The skill itself is excluded from the pace estimate.">
            {#if skill.paceShift>0}
              Early speed from other skills makes it easier to reach the required position
            {:else}
              Early speed from other skills makes this traffic condition harder to meet
            {/if}
            ({skill.paceShift>0?'+':'−'}{Math.round(Math.abs(skill.paceShift)*100)} percentage points).
          </p>
        {/if}
        {#if expectation?.known!==size-1&&skill.front!=null&&skill.late!=null}
          <div class="sensitivity">
            <span>{skill.chain?'Estimated with these supporting skills':'Estimated activation'}</span>
            {#each [['Front-heavy',skill.front],['Closer-heavy',skill.late]] as entry}
              {#if typeof entry[1]==='number'}<div>{entry[0]}<span><span style:width={entry[1]*100+'%'}></span></span><b>{chance(entry[1])}</b></div>{/if}
            {/each}
          </div>
        {/if}
        {#if skill.byStrength}
          <div class="sensitivity">
            <span title="Same build, course and strategies. Only the expected strength of the other runners changes.">Activation by field strength</span>
            {#each skill.byStrength as rate,i}
              <div>{['Weaker','Typical','Stronger'][i]}<span><span style:width={rate*100+'%'}></span></span><b>{chance(rate)}</b></div>
            {/each}
          </div>
        {/if}
        {#if skill.typicalError!=null&&skill.typicalError>=.15}
          <p class="caution" title="Mean absolute error on held-out simulations for similar trigger conditions. Individual skills can vary more.">Similar triggers missed their estimated rate by about {Math.round(skill.typicalError*100)} percentage points on average in testing.</p>
        {/if}
        {#if initial?.requiredBy?.length}<p>Needed to activate {initial.requiredBy.map(name).join(', ')} in this race.</p>{/if}
        {#if result&&evidence}
          {@const showTime=skill.opportunity==null||result.active>0||result.value!==0||result.se!==0}
          <div class="impact">
            <div>
              <b>Without this purchase</b> · {evidence.n.toLocaleString()} matched trials
              {#if evidence.n<128}<span class="caution" title="Run a deeper check for more paired draws before relying on small differences."> · preliminary</span>{/if}
            </div>
            <p>
              {#if !showTime}
                {#if !result.field&&!explanation}Estimated activation in this field is {frequency(skill.opportunity!)}.{/if}
              {:else if stable&&Math.abs(result.value)>=.0005}
                Baseline time was <b>{Math.abs(1000*result.value).toFixed(1)} ms {result.value>0?'slower':'faster'}</b>.
              {:else if result.value===0&&result.se===0}
                The finish time stayed the same in every run.
              {:else if stable}
                Average time changed by less than 1 ms.
              {:else if result.active}
                Baseline time changed by {Math.abs(1000*result.value).toFixed(1)} ms, too little to call.
              {/if}
              {#if result.empty!=null&&evidence.empty!=null&&result.empty!==evidence.empty}
                Baseline exhaustion changed from {frequency(evidence.empty/evidence.n)} to {frequency(result.empty/evidence.n)}.
              {/if}
              {#if result.changed.length}Also loses {result.changed.map(name).join(', ')}.{/if}
              {#if result.restored?.length}Restores {result.restored.map(name).join(', ')}.{/if}
            </p>
            {#if result.countChange}<p>{countEffect(result.countChange,name)} Other skills count even if they never activate.</p>{/if}
            {#if result.exhaustion}<p>{pressureImpact(result.exhaustion,'removing this purchase')}</p>{/if}
            <AdvisorSoloSplits {distance} samplesPerBuild={evidence.n} checkpoints={result.checkpoints} finish={result} subject="With this purchase"/>
            {#if result.fullSpurt!=null&&result.withoutSpurt!=null&&Math.abs(result.fullSpurt-result.withoutSpurt)>=Math.max(2,.01*evidence.n)}
              <p>Enough HP for a full spurt in <b>{frequency(result.fullSpurt/evidence.n)}</b> of runs with this purchase and <b>{frequency(result.withoutSpurt/evidence.n)}</b> without it.</p>
            {/if}
            {#if result.earlyEmpty!=null&&result.withoutEarly!=null&&Math.abs(result.earlyEmpty-result.withoutEarly)>=Math.max(2,.01*evidence.n)}
              <p>HP ran out before the last 60 m in {frequency(result.earlyEmpty/evidence.n)} of runs with it and {frequency(result.withoutEarly/evidence.n)} without it.</p>
            {/if}
            {#if result.faster!=null&&result.slower!=null&&result.faster+result.slower>0}
              <div class="delta" title="Each comparison uses the same random seed. Differences below 10 ms count as a tie.">
                <span>With it, at least 10 ms faster in <b>{chance(result.faster/evidence.n)}</b> · slower in <b>{chance(result.slower/evidence.n)}</b></span>
                <div aria-hidden="true"><span style:width={result.faster*100/evidence.n+'%'}></span><span style:width={result.slower*100/evidence.n+'%'}></span></div>
              </div>
            {/if}
            {#each result.links??[] as rel}
              <p title={activationHelp}>{name(rel.target)} activated {#if rel.withSkill===rel.without}in {rel.withSkill.toLocaleString()} of {evidence.n.toLocaleString()} runs either way.{:else}in {rel.withSkill.toLocaleString()} runs with this purchase and {rel.without.toLocaleString()} without it.{/if}
                {#if !rel.clear&&rel.withSkill!==rel.without} No clear change in activation rate.{/if}
                {timingShift(rel,'removing this purchase')}</p>
            {/each}
            {#each result.positionLinks??[] as link}
              <p title={positionHelp}>{positionReason(link,name(link.target),'This purchase')}</p>
            {/each}
            {#each result.packLinks??[] as rel}
              <p title={activationHelp}>In this pack, {name(rel.target)} has an estimated <b>{chance(rel.opportunities[0])}</b> chance to activate with this purchase and <b>{chance(rel.opportunities[1])}</b> without it.</p>
            {/each}
            {#if result.field}
              <AdvisorFieldVerdict result={result.field} here="keeping this skill" other="skipping this skill"/>
            {:else if explanation&&!checked}<p>{explanation}</p>{/if}
          </div>
        {/if}
        {#if row.ids.length&&row.label!=='Recorded'&&skill.purchase!=null}
          <div class="recheck">
            <small>Each test removes one purchase, leaves the SP unspent and checks evolutions again.</small>
            <button type="button" {disabled} onclick={onCheck}>{checking?'Testing…':checked?'Original results':evidence?'Run a deeper check':'Check purchases'}</button>
          </div>
          {#key skill.purchase}
            <AdvisorSoloSwap {distance} {reference} {offers} {owned} {budget} {locked} {excluded} ids={row.ids}
              drop={skill.purchase} alternative={rival?.ids??[]} {disabled} {onSwap}/>
          {/key}
        {/if}
      </div>
    </details>
  {/if}
  {#if bought.length>=2&&row.label!=='Recorded'}
    <AdvisorSoloPair {distance} {reference} skills={bought} links={info.links} {disabled} {onPair}/>
  {/if}
  {#if traffic&&expectation}
    <details>
      <summary>Pack assumptions</summary>
      <div class="mix" aria-hidden="true">
        {#each expectation.mix as v,i}<span style:width={100*v+'%'} style:background={colors[i]}></span>{/each}
      </div>
      <div class="legend">{#each shares as share,i}<span><i style:background={colors[i]}></i>{styles[i]} <b>{share}</b></span>{/each}</div>
      <p>
        {#if expectation.known}
          You set {expectation.known} of {size-1} strategies. Runaways count as Front Runners for strategy checks.
        {/if}
        {#if expectation.known!==size-1}
          Advisor estimates {expectation.known?'the remaining strategies':'the other '+(size-1)+(size===2?' runner’s strategy':' runners’ strategies')} from {expectation.outfits?expectation.outfits+' outfits’ aptitudes':'an even starting mix'}.
          {#if pack!=='mixed'}The selected pack shifts those proportions.{/if}
        {/if}
        Position and traffic estimates reflect this lineup.</p>
      {#if expectation.blocked?.length}
        <p>The expected field rules out {expectation.blocked.map(name).join(', ')}.</p>
      {/if}
    </details>
  {:else if !traffic&&expectation?.blocked?.length}
    <details>
      <summary>Unavailable for this setup ({expectation.blocked.length})</summary>
      <p>{expectation.blocked.map(name).join(', ')}</p>
    </details>
  {/if}
</section>

<style>
  section{border-radius:13px;border:1px solid color-mix(in srgb,var(--accent-text) 22%,var(--border));
    padding:13px 15px 5px;background:linear-gradient(120deg,color-mix(in srgb,var(--accent-text) 5%,var(--panel)),var(--panel));
    margin:14px 0;font-size:var(--font-12);line-height:1.55;color:var(--subtle);font-variant-numeric:tabular-nums}
  .top,.selector,.recheck{display:flex;align-items:center;justify-content:space-between;gap:9px}
  .top{flex-wrap:wrap;gap:3px}
  .top span,.small{color:var(--accent-text);font-weight:550}
  h4{font-weight:680;font-size:var(--font-14);color:var(--text);margin:0}
  b{color:var(--text);font-weight:635}
  .timing{display:grid;grid-template-columns:repeat(4,1fr);gap:7px;margin:10px 0}
  .timing div{display:grid;gap:1px;padding:6px 10px;background:var(--panel-raised);border-radius:9px}
  .timing b{font-size:var(--font-14)}
  .priority b,.projection b{color:var(--accent-text)}
  small{font-size:var(--font-11);color:var(--subtle)}
  p{margin:0}
  .findings,.answer{display:grid;gap:7px}
  .findings{padding-bottom:10px}
  .field-changes{display:grid;grid-template-columns:minmax(0,1fr) auto auto;align-items:center;text-align:right;
    gap:2px 14px;padding:7px 10px;background:var(--panel-raised);border-radius:9px;font-variant-numeric:tabular-nums}
  .field-changes>span{color:var(--subtle);font-size:var(--font-11)}
  .field-changes>span:first-child{text-align:left}
  .field-changes>.chip{justify-self:start;max-width:100%;padding-inline:0}
  .field-changes>b:nth-child(3n){color:var(--accent-text)}
  @container optimizer (max-width:27em){.field-changes{gap:3px 8px;padding:7px}}
  details{border-top:1px solid var(--border)}
  details>p,.answer{padding-bottom:11px}
  summary{padding:8px 0;cursor:pointer;color:var(--accent-text);font-weight:620}
  button{font:inherit;color:var(--text)}
  .chip{display:inline-flex;align-items:center;gap:4px;font-weight:610;white-space:normal;text-align:left;
    vertical-align:middle;padding:2px 3px;margin:0;background:none;border:none;border-radius:6px}
  .chip:hover{color:var(--accent-text);background:var(--panel-raised)}
  .selector{padding:2px 0 10px}
  select{flex:1;min-width:0;max-width:100%;min-height:34px;text-overflow:ellipsis}
  .definition,.recheck button{padding:6px 9px;border:1px solid var(--border);border-radius:8px;background:var(--panel-raised);color:var(--accent-text);white-space:nowrap;font-weight:570}
  .answer p>span{margin-left:4px;font-weight:550}
  .rates,.legend,.legend span{display:flex;flex-wrap:wrap;gap:4px 18px;align-items:center}
  .rates b{margin-left:3px}
  .course,.delta{display:grid;gap:6px;margin:3px 0;font-variant-numeric:tabular-nums}
  .course b{color:var(--accent-text);margin-left:4px}
  .strip,.delta>div{position:relative;border-radius:5px;background:var(--border);height:7px}
  .strip span{position:absolute;background:var(--accent-text);height:100%;min-width:2px;border-radius:4px}
  .strip:after{content:'';position:absolute;top:-3px;bottom:-3px;border-left:2px solid var(--text);left:66.667%}
  .meters{position:relative;display:flex;justify-content:space-between;font-size:var(--font-11);color:var(--subtle)}
  .meters span:nth-child(2){position:absolute;right:33.333%;transform:translateX(18%)}
  .delta{margin-top:7px}
  .delta>div{display:flex;justify-content:space-between;overflow:hidden;height:5px}
  .delta div span{background:#39be92}
  .delta div span:last-child{background:#f29851}
  .caution{color:var(--subtle);font-size:var(--font-12)}
  .sensitivity,.impact{padding:9px 11px;background:var(--panel-raised);border-radius:9px}
  .impact{display:grid;gap:6px}
  .sensitivity>div{display:grid;grid-template-columns:7.3em 1fr 3em;gap:7px;align-items:center}
  .sensitivity div span{display:block;background:var(--border);height:5px;border-radius:4px}
  .sensitivity div span span{background:#6cacf4}
  .sensitivity div:last-child span span{background:#f2a554}
  .sensitivity b{text-align:right}
  .mix{display:flex;height:6px;gap:2px;border-radius:5px;overflow:hidden;margin:1px 0 6px}
  .legend{margin-bottom:7px}
  .legend span{gap:5px}
  .legend i{display:inline-block;width:7px;height:7px;border-radius:50%}
  @container optimizer (max-width:34em){.timing{grid-template-columns:1fr 1fr}.recheck{align-items:start;flex-direction:column}}
</style>
