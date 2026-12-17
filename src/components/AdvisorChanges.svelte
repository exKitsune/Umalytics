<script lang="ts">
  import {tick} from 'svelte';
  import {fieldContrasts,comparisonNote,type Settings} from '../data/advisor-tradeoffs';
  import {windowBreakdown,skillExchanges,staminaChange,winSources,resultPair,matchKey,lineupTables,changedFinishes,raceConditions,sharedSkillChanges,sharedSkillGate,activationRate,type PairedRow,type Rematch,type WinChanges} from '../data/advisor-changes';
  import {getSkillReference,skillName,skillSummary,type ReferenceData} from '../data/reference';
  import {skillIconKey} from '../data/game-icons';
  import AdvisorFinishes from './AdvisorFinishes.svelte';
  import {finishClock} from '../data/advisor-finishes';
  import GameIcon from './GameIcon.svelte';
  import {splitTimes,trialGap,frequency,type Advice,type SoloMatch} from '../data/advisor-solo';

  type Row=PairedRow&{
    ids:number[];evolved:number[];cost:number;
    soloAgainst?:Record<string,SoloMatch>;advice?:Advice;
    gap?:{leader:string;changes?:WinChanges}
  };
  export let reference:ReferenceData;
  export let selection:Row;
  export let numbered:Row[];
  export let manual:Row|undefined;
  export let options:{id:number;gold:number}[];
  export let owned:number[];
  export let families:import('../data/advisor-shop').SkillFamily[];
  export let inspect:(id:number)=>void;
  export let against='';
  export let onCompare:(label:string)=>void;
  export let settings:Settings;
  export let matchedRolls=false;
  export let disabled=false;
  export let onRematch:((labels:string[])=>Promise<Rematch>)|undefined=undefined;
  export let progress:{done?:number;total?:number;stopping?:boolean}|undefined=undefined;
  export let stop:()=>void=()=>{};
  let tests:Record<string,Rematch>={},original:Record<string,boolean>={},error='';
  async function compareWith(button:HTMLButtonElement,label:string){
    // A longer explanation above the buttons should not move them under the pointer.
    const top=button.getBoundingClientRect().top;
    onCompare(label);
    await tick();
    if(button.isConnected){
      const shift=button.getBoundingClientRect().top-top;
      if(Math.abs(shift)>=1)window.scrollBy(0,shift);
    }
  }
  async function confirmPair(a:string,b:string){
    if(disabled||!onRematch)return;
    const key=matchKey(a,b);
    error='';
    try{
      tests[key]=await onRematch([a,b]);
      original[key]=false;
    }catch(e){
      error=e instanceof Error?e.message:String(e);
    }
  }
  const winRate=(row:PairedRow,i:number)=>(100*(i?row.team:row.solo)/row.samples).toFixed(2)+'%';
  $: targets=numbered.map((row,i)=>({row,name:'Build '+(i+1)}))
    .concat(manual&&!numbered.includes(manual)?[{row:manual,name:'My Build'}]:[])
    .filter(({row})=>row!==selection);
  $: target=targets.find(t=>t.row.label===against)??targets.find(t=>t.row.label===selection.advice?.alternative)??targets.find(t=>t.row.label===selection.gap?.leader)??targets[0];
  $: swaps=target?skillExchanges(target.row,selection,options,owned,families):undefined;
  $: summary=swaps?[
    swaps.changes?swaps.changes+(swaps.changes===1?' tier change':' tier changes'):'',
    swaps.incoming||swaps.outgoing?swaps.incoming+' in · '+swaps.outgoing+' out':'',
    swaps.cost?(swaps.cost>0?'+':'−')+Math.abs(swaps.cost)+' SP':'Same SP'
  ].filter(Boolean).join(' · '):'';
  $: key=target?matchKey(selection.label,target.row.label):'';
  $: pair=target?resultPair(selection,target.row,original[key]?undefined:tests[key]):undefined;
  $: sample=pair?.first??selection;
  $: result=pair?.result;
  $: reading=target&&pair?comparisonNote(pair.test?{...selection,...sample}:selection,
    pair.test?{...target.row,...pair.second}:target.row,target.name,settings,id=>skillName(reference,id)):undefined;
  $: splits=fieldContrasts(result,sample.samples);
  $: shared=pair?.test?.matchedRolls??matchedRolls;
  $: canTest=!!onRematch&&!!target&&!!result&&selection!==target.row;
  $: if(key)error='';
  $: solo=target?selection.soloAgainst?.[target.row.label]:undefined;
  $: changes=result?.changes??(selection.gap?.leader===target?.row.label?selection.gap?.changes:undefined);
  let splitView='roles';
  $: tables=lineupTables(pair?.test,selection.label);
  $: breakdown=tables.find(table=>table.id===splitView)??tables[0];
  $: conditions=raceConditions(pair?.test,selection.label);
  $: finishes=changedFinishes(pair?.test,selection.label);
  $: triggers=sharedSkillChanges(pair?.test,selection.label);
  $: hp=pair&&changes?staminaChange(sample,pair.second,result?.exhaustion):undefined;
  const net=(n:number)=>(n>0?'+':'')+n.toLocaleString();
  const sign=(x:number)=>(x>0?'+':'')+x.toFixed(2);
</script>

{#if target&&swaps}
  <details class="swaps" open>
    <summary>Compare with {target.name}
      <b>{summary}</b>
    </summary>
    <div class="head">
      <div class="targets" role="group" aria-label="Compare purchases with">
        {#each targets as t (t.row.label)}
          <button type="button" aria-pressed={target===t} disabled={!!progress} onclick={e=>compareWith(e.currentTarget,t.row.label)}>
            {t.name}
          </button>
        {/each}
      </div>
      {#if changes||solo}
        <span title={shared?'Same opponents, teammates, gates and random checks for shared skills. Each build still has to meet its own activation conditions.':undefined}>
          {sample.samples.toLocaleString()} matched {solo?'timing runs':'races'}{shared?' · Shared skill rolls':''}
        </span>
      {/if}
    </div>
    {#if reading}
      <div class="reading">
        <strong>{reading.title}</strong>
        <span>{reading.body}</span>
        {#if reading.condition}<small>{reading.condition}</small>{/if}
      </div>
    {/if}
    {#if pair}
      <AdvisorFinishes a={sample} b={pair.second} names={[numbered.includes(selection)?'Build '+(numbered.indexOf(selection)+1):'My Build',target.name]} custom={settings.goal==='time'}/>
    {/if}
    {#if solo}
      {@const shares=splitTimes(solo,selection.samples)}
      <div class="times" title="Each build uses the same seeds. Finishes less than 10 ms apart count as ties.">
        <div class="bars" aria-hidden="true">
          {#each shares as pct}<i style:width={pct+'%'}></i>{/each}
        </div>
        <div class="shares">
          <span>This build faster <b>{shares[0]}%</b></span>
          <span>Tied <b>{shares[1]}%</b></span>
          <span>{target.name} faster <b>{shares[2]}%</b></span>
        </div>
        <small title={'95% range for the average gap, adjusted for all builds · ±'+(1000*solo.margin).toFixed(1)+' ms'}>
          {#if Math.abs(solo.delta)<=solo.margin||selection.samples<30}
            No clear difference in average time.
          {:else if Math.abs(solo.delta)<.0005}
            Average times were less than 1 ms apart.
          {:else}
            This build was {trialGap(solo.delta,0)} on average.
          {/if}
          Ties are under 10 ms.
        </small>
        {#if solo.pace}
          {@const p=solo.pace}
          <div class="pace-target" title="The fastest quarter of the first 128 runs per build sets one target for this comparison. Counts use the remaining runs. This measures fast finishes, not race wins.">
            <span>Fast finish · {finishClock(p.ms/1000)} or better <small>({p.n.toLocaleString()} runs)</small></span>
            <div class="shares">
              <span>Only this build <b>{p.only.toLocaleString()}</b></span>
              <span>Both <b>{p.both.toLocaleString()}</b></span>
              <span>Only {target.name} <b>{p.other.toLocaleString()}</b></span>
            </div>
          </div>
        {/if}
      </div>
    {/if}
    {#if splits.length}
      <div class="field-summary">
        <div class="field-title">{settings.goal==='team'?'Team':'Personal'} WR vs {target.name} <small>Matched races · percentage points</small></div>
        <div class="split-grid">
          {#each splits as g}
            <div class="field-cell">
              <span>{g.label}</span>
              <b>{sign(g.delta)} pp</b>
              <small>{g.n.toLocaleString()} races · {sign(g.rest)} pp in the rest</small>
            </div>
          {/each}
        </div>
        <small>Runaways count as Front. Groups can overlap and rival strength can vary.</small>
      </div>
    {/if}
    <table class="exchanges" aria-label="Skill and SP changes">
      <thead>
        <tr>
          <th scope="col">This build</th>
          <th scope="col">{target.name}</th>
          {#if swaps.priced}<th scope="col" class="sp" title={'SP spent by this build compared with '+target.name}>Δ SP</th>{/if}
        </tr>
      </thead>
      <tbody>
        {#each swaps.lines as line}
          <tr>
            {#each [line.first,line.second] as id,index}
              <td>
                {#if id!==undefined}
                  {@const estimate=(index?target.row:selection).advice?.skills[id]?.opportunity}
                  {@const active=changes&&pair?activationRate(index?pair.second:pair.first,id):undefined}
                  <button type="button" class="skill" aria-haspopup="dialog" onclick={()=>inspect(id)} title={skillSummary(reference,id)}>
                    <GameIcon name={skillIconKey(reference,id)} size={23}/>
                    <span>{skillName(reference,id)}{#if owned.includes(id)} <em>Owned</em>{/if}
                      {#if estimate!=null}
                        <span class="rates" title="Estimated activation for this build and field">~{frequency(estimate)} active</span>
                      {:else if active}
                        <span class="rates" title={'Activated at least once in '+active.n.toLocaleString()+' of '+sample.samples.toLocaleString()+' races.'}>
                          Active {active.rate}
                        </span>
                      {/if}
                    </span>
                  </button>
                  {#if getSkillReference(reference,id)?.description}
                    <div class="skill-effect">{getSkillReference(reference,id)?.description}</div>
                  {/if}
                {:else}<span aria-label="No purchase">—</span>{/if}
              </td>
            {/each}
            {#if swaps.priced&&line.delta!==undefined}
              <td class="sp" class:saving={line.delta<0}
                  title={line.delta<0?'Saves '+(-line.delta)+' SP':line.delta>0?'Costs '+line.delta+' more SP':'Same SP'}>
                {net(line.delta)}
              </td>
            {/if}
          </tr>
        {:else}<tr><td colspan={swaps.priced?3:2}>Same skills</td></tr>{/each}
      </tbody>
    </table>
    {#if changes}
      {@const sources=winSources(changes)}
      {#if canTest}
        <div class="rematch">
          {#if progress}
            <progress aria-label="Rematch progress" value={progress.done} max={progress.total??40000}></progress>
            <span role="status">{progress.done==null?'Preparing rematch…':progress.done.toLocaleString()+' / 40,000'}</span>
            <button type="button" disabled={!progress.total||progress.stopping} onclick={stop}>{progress.stopping?'Stopping…':'Stop'}</button>
          {:else if tests[key]}
            <div class="targets" role="group" aria-label="Comparison sample">
              <button type="button" aria-pressed={!!original[key]} onclick={()=>original[key]=true}>Original</button>
              <button type="button" aria-pressed={!original[key]} onclick={()=>original[key]=false}>Rematch</button>
            </div>
            {#if pair?.test}<span role="status">{pair.test.teams.toLocaleString()} opponent teams · Rankings unchanged</span>{/if}
          {:else}
            <button type="button" {disabled} class="again" onclick={()=>confirmPair(selection.label,target.row.label)}
                title="Check these two builds on fresh, paired fields. The results stay here and leave the original ranking intact.">
              Rematch <span>20,000 races each</span>
            </button>
            {#if error}<span role="alert">{error}</span>{/if}
          {/if}
        </div>
      {/if}
      <table>
        <thead><tr><th>Wins vs. {target.name}</th><th>Gained</th><th>Lost</th><th>Net</th></tr></thead>
        <tbody>
          {#each ['Personal','Team'] as label,i}
            {@const gained=changes.won+(i?changes.allyWon:changes.fromAlly)}
            {@const lost=changes.lost+(i?changes.allyLost:changes.toAlly)}
            {@const range=i?result?.team:result?.personal}
            <tr>
              <th scope="row">{label}
                {#if pair}
                  <span class="rates" title={'This build vs. '+target.name}><b>{winRate(sample,i)}</b> vs. {winRate(pair.second,i)}</span>
                {/if}
              </th>
              <td>{gained.toLocaleString()}</td>
              <td>{lost.toLocaleString()}</td>
              <td>
                <strong>{net(gained-lost)} · {sign(100*(gained-lost)/sample.samples)} pp</strong>
                {#if range}
                  <span class="range" title={'95% range from '+sign(range[0]*100)+' to '+sign(range[1]*100)+' percentage points across both win rates'+(pair?.test?' for this rematch.':' and all finalists.')}>
                    {range[0]>0?'Higher':range[1]<0?'Lower':'Too close to call'}
                  </span>
                {/if}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
      <small title={changes.fromAlly.toLocaleString()+' wins switched to your runner and '+changes.toAlly.toLocaleString()+' to a teammate. Neither changes team wins.'}>
        Personal wins · {net(sources.rivals)} vs. rivals · {net(sources.allies)} vs. teammates
      </small>
      {#if finishes}
        <details class="finishes">
          <summary>Where wins changed <b>1st vs. 2nd · {net(finishes.second)} net</b></summary>
          <table>
            <caption>On the same field, one build won and the other finished here.</caption>
            <thead><tr><th>Other finish</th><th>Gained</th><th>Lost</th><th>Net wins</th></tr></thead>
            <tbody>
              {#each finishes.rows as row}
                <tr>
                  <th scope="row">{row.place}</th>
                  <td><span class="count-bar" style:width={100*row.gained/finishes.max+'%'}></span>{row.gained.toLocaleString()}</td>
                  <td><span class="count-bar lost" style:width={100*row.lost/finishes.max+'%'}></span>{row.lost.toLocaleString()}</td>
                  <td><strong class:favorable={row.net>0}>{net(row.net)}</strong></td>
                </tr>
              {/each}
            </tbody>
          </table>
        </details>
      {/if}
      {#if hp}
        <div class="hp" title={result?.exhaustion?
          'HP reached zero in '+sample.empty?.toLocaleString()+' races vs. '+pair?.second.empty?.toLocaleString()+'. 95% range for the difference '+(pair?.test?'in this rematch':'across all builds')+', '+sign(result.exhaustion[0]*100)+' to '+sign(result.exhaustion[1]*100)+' pp.':
          'How often the runner reached zero HP in these races.'}>
          <span>Ran out of HP</span>
          <span><strong>{hp.rate}</strong> vs. {hp.other} ({target.name})</span>
          <span>{hp.delta?Math.abs(hp.delta).toLocaleString()+(hp.delta>0?' more':' fewer'):'Same count'}{hp.verdict?' · '+hp.verdict:''}</span>
        </div>
      {/if}
      {#each pair?.test ? pair.test.spurtWindows??[] : [...selection.spurtWindows??[],...target.row.spurtWindows??[]] as window}
        {@const parts=windowBreakdown(window)}
        {#if parts.length}
          {@const local=window.label===selection.label}
          {@const owner=local?(numbered.includes(selection)?'Build '+(numbered.indexOf(selection)+1):'My Build'):target.name}
          <section class="spurt" aria-label={skillName(reference,window.id)+' activation in '+owner}>
            <header><button type="button" onclick={()=>inspect(window.id)}>{skillName(reference,window.id)}</button>
              <span>{owner} · {window.samples.toLocaleString()} races</span></header>
            <div>Needs positions {window.first}–{window.last} on a straight during the last spurt.</div>
            <div class="strip" aria-hidden="true">
              {#each parts as item}
                <span style:background={item.color} style:width={item.percent+'%'}></span>
              {/each}
            </div>
            <div class="causes">
              {#each parts as item}
                <div title={item.count.toLocaleString()+' of '+window.samples.toLocaleString()+' races'}>
                  <i style:background={item.color}></i>{item.label}
                  <strong>{item.percent.toFixed(1)}%</strong>
                  {#if item.wins!=null}<span>{item.wins.toLocaleString()} wins in {item.count.toLocaleString()}</span>{/if}
                </div>
              {/each}
            </div>
            {#if window.active&&pair?.test}
              <p>In races where it fired, <b>{window.gained.toLocaleString()}</b> wins went only to {owner} and <b>{window.lost.toLocaleString()}</b> only to {local?target.name:numbered.includes(selection)?'Build '+(numbered.indexOf(selection)+1):'My Build'}. These are full-build results.</p>
            {/if}
            {#if window.behind-window.behindWins>Math.max(window.ahead-window.aheadWins,window.wit)&&window.behind>=50}
              <p>Try more mid-race speed or earlier acceleration to reach the group before the finish.</p>
            {:else if window.ahead>window.behind&&window.ahead>=50&&window.aheadWins/window.ahead>.8}
              <p>Most races spent ahead of the range were wins. Check the close races before giving up this skill.</p>
            {/if}
          </section>
        {/if}
      {/each}
      {#if conditions.length}
        <div class="conditions">
          {#each conditions as c}
            <div title={c.description+' 95% range for the change across both measures, '+sign(c.lower)+' to '+sign(c.upper)+' pp.'}>
              <span>{c.name}</span>
              <b>{c.first.toFixed(2)}%</b> vs. {c.second.toFixed(2)}%
              {#if c.clear}<strong class:favorable={c.favorable}>{sign(c.delta)} pp</strong>{/if}
            </div>
          {/each}
        </div>
      {/if}
      {#if triggers.length}
        <details class="triggers" open>
          <summary title="Both builds have these skills. Only changes with a 95% range excluding zero across all shared skills are shown.">Shared skills that triggered more or less often</summary>
          <table>
            <thead><tr><th>Skill</th><th>This build</th><th>{target.name}</th><th>Change</th></tr></thead>
            <tbody>
              {#each triggers as row (row.id)}
                {@const gate=sharedSkillGate(reference.metadata.skills[row.id]?.branches)}
                <tr>
                  <th scope="row">
                    <button type="button" class="skill" aria-haspopup="dialog" onclick={()=>inspect(row.id)} title={skillSummary(reference,row.id)}>
                      <GameIcon name={skillIconKey(reference,row.id)} size={23}/>
                      <span>{skillName(reference,row.id)}{#if gate}<span class="rates">{gate}</span>{/if}</span>
                    </button>
                  </th>
                  <td>{row.first.toFixed(2)}%</td><td>{row.second.toFixed(2)}%</td>
                  <td title={'95% range across all shared skills, '+sign(row.lower)+' to '+sign(row.upper)+' pp. A change in activation rate does not measure wins.'}>
                    <strong>{sign(row.delta)} pp</strong>
                  </td>
                </tr>
              {/each}
            </tbody>
          </table>
        </details>
      {/if}
      {#if breakdown}
        <details class="pressure">
          <summary>Results by lineup</summary>
          {#if tables.length>1}
            <div class="targets" role="group" aria-label="Group races by">
              {#each tables as table}
                <button type="button" aria-pressed={breakdown===table} onclick={()=>splitView=table.id}>{table.name}</button>
              {/each}
            </div>
          {/if}
          <table>
            <caption>Difference from {target.name} in percentage points</caption>
            <thead><tr><th>{breakdown.header}</th><th>Personal</th><th>Team</th><th>Out of HP</th></tr></thead>
            <tbody>
              {#each breakdown.rows as group}
                <tr>
                  <th scope="row">{group.count}<span class="rates">{group.samples.toLocaleString()} races</span></th>
                  {#each group.cells as cell,i}
                    {#if cell}
                      <td title={'This build '+cell.first.toFixed(2)+'% vs. '+target.name+' '+cell.second.toFixed(2)+'%. 95% range across this table, '+sign(cell.lower)+' to '+sign(cell.upper)+' pp.'}>
                        <strong class:favorable={cell.clear&&(i===2?cell.delta<0:cell.delta>0)}>{sign(cell.delta)}</strong>
                        <span class="range">{cell.clear?(cell.delta>0?'Higher':'Lower'):'Unclear'}</span>
                      </td>
                    {:else}<td>—</td>{/if}
                  {/each}
                </tr>
              {/each}
            </tbody>
          </table>
          <small>{breakdown.note} Team strength can also vary across groups.</small>
        </details>
      {/if}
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
  .reading{display:flex;align-items:baseline;flex-wrap:wrap;gap:5px 12px;padding:10px 12px;background:var(--panel);border-radius:8px;font-size:var(--font-12)}
  .reading strong{font-weight:620;color:var(--text)}
  .reading small{flex-basis:100%;color:var(--subtle)}
  .field-summary{display:grid;gap:7px;margin:12px 0}
  .field-title{font-weight:620;color:var(--text);display:flex;gap:6px;align-items:baseline;flex-wrap:wrap}
  .split-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,160px),1fr));gap:7px}
  .field-cell{display:grid;align-content:start;gap:4px;padding:10px;background:var(--panel);border:1px solid var(--border);border-radius:8px}
  .field-cell b{color:var(--text);font-size:var(--font-15)}
  .field-summary small{font-size:var(--font-11);font-weight:400;color:var(--subtle)}
  .times{display:grid;gap:5px;margin:10px 0 12px}
  .times small{margin:0}
  .pace-target{border-top:1px solid var(--border);padding-top:7px;margin-top:3px;display:grid;gap:3px;font-variant-numeric:tabular-nums}
  .pace-target>span{color:var(--text);font-weight:600}
  .pace-target span small{display:inline;font-weight:400;white-space:nowrap}
  .pace-target .shares span:first-child b{color:var(--accent-text)}
  .pace-target .shares span:last-child b{color:#6ebeff}
  :global([data-theme=light]) .pace-target .shares span:last-child b{color:#0a619f}
  .shares,.bars{display:flex;justify-content:space-between}
  .bars{overflow:hidden;height:6px;background:var(--border);border-radius:4px}
  .bars i{border-radius:0}
  .bars i:first-child{background:var(--accent-text)}
  .bars i:last-child{background:#6ebeff}
  :global([data-theme=light]) .bars i:last-child{background:#0a619f}
  .shares{gap:4px;flex-wrap:wrap}
  .shares b{color:var(--text);font-weight:650}
  .exchanges{table-layout:fixed;margin:10px 0 3px}
  .exchanges th,.exchanges td{white-space:normal;overflow-wrap:anywhere;vertical-align:middle;text-align:left;padding:1px 6px 1px 1px}
  .exchanges th{font-size:var(--font-12);padding-block:5px;font-weight:600;letter-spacing:normal;color:var(--text);text-transform:none}
  .exchanges .sp{width:4em;text-align:right;padding-right:2px;font-variant-numeric:tabular-nums}
  .exchanges td>span{padding-left:7px;color:var(--subtle)}
  .exchanges .saving{color:var(--accent-text)}
  .skill-effect{white-space:normal;max-width:58ch;padding:0 9px 7px 31px;line-height:1.4;overflow-wrap:anywhere}
  .skill em{display:inline-block;margin-left:5px;font-size:var(--font-11);line-height:1.4;color:var(--subtle);font-style:normal}
  strong{font-weight:600;color:var(--text)}
  .skill{padding:2px 0;margin:3px 0;min-height:23px;max-width:100%;text-align:left;white-space:normal;overflow-wrap:anywhere;
    font:inherit;color:var(--text);border:none;background:none}
  .skill:hover span{text-decoration:underline;text-underline-offset:3px}
  small{display:block;margin:6px 0;font-size:inherit}
  table{width:100%;border-collapse:collapse;margin:8px 0;font-size:inherit}
  td,th{text-align:right;border-bottom:1px solid var(--border);font-weight:500;padding:6px 3px}
  th:first-child{text-align:left}
  .hp{display:flex;align-items:baseline;flex-wrap:wrap;gap:4px 12px;border-top:1px solid var(--border);padding:8px 2px 2px}
  .hp span:last-child{margin-left:auto}
  .rematch{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap;margin:10px 0 6px}
  .rematch>button{display:inline-flex;align-items:baseline;gap:10px;border:1px solid var(--border);border-radius:8px;
    background:var(--panel);font:inherit;padding:7px 12px;color:var(--text)}
  .rematch>button.again{font-weight:650;color:var(--accent-text)}
  .again span{font-weight:450;color:var(--subtle)}
  .rematch>button:hover:not(:disabled){border-color:var(--accent)}
  progress{flex:1;width:100px;min-width:70px;height:7px;accent-color:var(--accent)}
  .swaps th[scope=row]{background:transparent;text-transform:none;color:var(--text);letter-spacing:normal;font-size:inherit}
  .rates{display:block;color:var(--subtle);font-size:var(--font-11);font-weight:400}
  .rates b{font-weight:600;color:var(--text)}
  .finishes{margin:6px 0}
  .finishes summary b{display:inline-block}
  .finishes td{position:relative;text-align:right;padding-block:5px}
  .finishes th:not(:first-child){text-align:right}
  .count-bar{position:absolute;right:0;bottom:1px;height:2px;background:var(--accent);opacity:.64}
  .count-bar.lost{background:#f29851}
  .triggers,.pressure{margin-top:6px}
  .triggers th,.triggers td{padding-block:3px}
  .triggers th:first-child{width:44%}
  .triggers td{white-space:nowrap}
  .triggers thead th{color:var(--text);font:inherit}
  .triggers .skill{margin:0}
  @media(max-width:560px){.triggers td{white-space:normal}.triggers th:first-child{width:36%}}
  .pressure .targets{margin-block:8px}
  .pressure caption,.finishes caption{text-align:left;padding-bottom:4px;color:var(--subtle)}
  .pressure thead th,.finishes thead th{color:var(--text);font-size:inherit;text-transform:none;letter-spacing:normal;vertical-align:bottom}
  .pressure table,.finishes table{table-layout:fixed}
  .pressure th:first-child{width:33%}
  .pressure th,.pressure td,.finishes th,.finishes td{overflow-wrap:anywhere}
  .spurt{margin:10px 0;padding:10px 12px;border:1px solid var(--border);border-radius:10px;line-height:1.45}
  .spurt header,.causes,.causes>div{display:flex;align-items:baseline;flex-wrap:wrap}
  .spurt header{justify-content:space-between;gap:4px 12px;margin-bottom:2px}
  .spurt button{padding:0;background:none;border:0;color:var(--accent-text);font-weight:700;cursor:pointer}
  .spurt button:hover{text-decoration:underline}
  .spurt p{margin:6px 0 0}
  .spurt b,.spurt strong{color:var(--text)}
  .strip{display:flex;gap:2px;overflow:hidden;border-radius:6px;height:7px;margin:9px 0 6px}
  .causes{gap:4px 16px;font-variant-numeric:tabular-nums}
  .causes>div{gap:0 5px}
  .causes i{width:8px;height:8px;border-radius:50%}
  .causes span{font-size:var(--font-11)}
  .conditions{display:flex;flex-wrap:wrap;gap:6px 18px;margin:8px 0}
  .conditions>div{font-size:var(--font-11)}
  .conditions span,.conditions b{font-weight:600;color:var(--text);margin-right:3px}
  .conditions strong{margin-left:3px}
  strong.favorable{color:var(--accent-text)}
  .range{display:block;font-size:var(--font-11);font-weight:400}
</style>
