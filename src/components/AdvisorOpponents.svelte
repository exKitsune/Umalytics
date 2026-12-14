<script context="module" lang="ts">
  type Group={style:number;runners:number;starts:number;wins:number;teamWins:number;early:number;rank:number;good:number;gap:number;seconds:number;delay:number;casts:number};
  type Skill={id:number;runners:number;starts:number;active:number;solo:number;team:number;records:number;historical:number|null};
  type Source={runners:number;owners:Record<number,number>;overlap:number[];signals:Record<number,number>;pairs:[number,number,number][]};
  export type FieldReport={teams:number;starts:number;matched:number;style:number;styles:Group[];skills:Skill[];proposed:number;sources:{simulation?:Source;history?:Source}};
  type Matchup={styles:number[];team:number;solo:number;points:number;n:number};
  export type OpponentSample={
    id:string;label:string;field?:FieldReport;original?:boolean;available?:number;
    coverage?:{eligible:number;training:number;finalists:number};
    build?:{name:string;matchups:Matchup[];samples:number;lineup:number[];team:number;solo:number;value:number};
  };
  type Page='matchups'|'rivals'|'skills'|'ideas';
  type Metric='races'|'team'|'runner'|'points';
  const rate=(x:number,n=1)=>(100*x/n).toFixed(1)+'%';
  const count=(v:number)=>v.toLocaleString();
  const teamRate=(m:Matchup)=>m.team/m.n;
  const runnerRate=(m:Matchup)=>m.solo/m.n;
  const meanPoints=(m:Matchup)=>m.points/m.n;
  const metrics:Record<Metric,(m:Matchup)=>number>={races:m=>m.n,team:teamRate,runner:runnerRate,points:meanPoints};
  const skillMetrics={owners:(s:Skill)=>s.runners,activation:(s:Skill)=>s.active/s.starts,
    runner:(s:Skill)=>s.runners>=12?s.solo:-1,team:(s:Skill)=>s.runners>=12?s.team:-1,
    history:(s:Skill)=>s.records>=12?s.historical??-1:-1};
  const pages:Record<Page,string>={matchups:'Your matchups',rivals:'Rival strategies',skills:'Rival skills',ideas:'Build ideas'};
  const allPages=Object.keys(pages) as Page[];
  // Keep sources separate, align matching skills, and give repeated
  // evidence precedence over the magnitude of any one estimate.
  function evidenceRows(sources:Source[]){
    const ids=[...new Set(sources.flatMap(s=>Object.keys(s.signals).map(Number)))];
    return ids.map(id=>{
      const values=sources.flatMap(s=>s.signals[id]==null?[]:[s.signals[id]]);
      return {id,agree:values.length>1&&values.every(v=>Math.sign(v)===Math.sign(values[0])),
        minimum:Math.min(...values),size:Math.max(...values.map(Math.abs))};
    }).sort((a,b)=>Number(b.agree)-Number(a.agree)||b.minimum-a.minimum||b.size-a.size||a.id-b.id);
  }
  function formatChange(value:number){
    const amount=Math.abs(value*100);
    return (value>0?'+':'−')+amount.toFixed(1)+' pp';
  }
</script>

<script lang="ts">
  import {opponentProvider} from '../data/advisor-download';
  import {dismissDialog} from '../ui/dismiss-dialog';
  import {skillName,skillSummary,type ReferenceData} from '../data/reference';
  import {skillIconKey} from '../data/game-icons';
  import GameIcon from './GameIcon.svelte';
  export let reference:ReferenceData;
  export let sample:OpponentSample;
  export let samples:OpponentSample[];
  export let onSelect:(id:string)=>void;
  export let styles:string[];
  export let colors:string[];
  export let role:string;
  export let goal:string;
  let dialog:HTMLDialogElement, body:HTMLDivElement;
  let page:Page='matchups';
  let timing=false,query='',sort:Metric='races',skillSort:keyof typeof skillMetrics='owners';
  let showing=false;
  $: field=sample.field;
  $: build=sample.build;
  $: points=goal==='loh'||goal==='trials';
  $: groups=field?.styles.slice().sort((a,b)=>b.runners-a.runners)??[];
  $: matchups=build?.matchups??[];
  $: sources=field?.sources;
  $: history=field?.skills.some(s=>s.records>0);
  $: available=allPages.filter(p=>p==='matchups'?matchups.length:p==='ideas'?sources&&Object.keys(sources).length:field);
  $: current=available.includes(page)?page:available[0];
  $: lineup=build?(role==='debuffer'?[6,...build.lineup.slice(1)]:build.lineup):[];
  $: focus=field?styles[field.style]+' '+(role==='debuffer'?'debuffers':'aces'):'';
  $: primary=points?'Avg. points':goal==='team'?'Team win rate':'Your win rate';
  $: ordered=showing&&current==='matchups'?matchups.slice().sort((a,b)=>metrics[sort](b)-metrics[sort](a)||b.n-a.n):[];
  $: skills=showing&&current==='skills'&&field?field.skills
    .filter(s=>!query.trim()||skillName(reference,s.id).toLowerCase().includes(query.trim().toLowerCase()))
    .sort((a,b)=>skillMetrics[skillSort](b)-skillMetrics[skillSort](a)||b.runners-a.runners):[];
  $: total=sample.coverage;
  $: teams=field?.teams??(total?total.training+total.finalists:0);
  $: sourceList=sources?Object.entries(sources).map(([source,data])=>({
    title:source==='simulation'?'Simulated races':opponentProvider+' records',data,
  })):[];
  $: evidence=showing&&current==='ideas'?evidenceRows(sourceList.map(s=>s.data)):[];
  $: repeated=evidence.find(row=>row.agree&&row.minimum>0);
  $: combos=sourceList.flatMap(s=>s.data.pairs.map(([delta,i,j],k)=>({
    delta,i,j,runners:s.data.overlap[k],source:s.title
  })));
  function selectPage(p:Page){
    page=p;
    if(body)body.scrollTop=0;
  }
  function open(p:Page){
    query='';sort='races';skillSort='owners';timing=false;
    selectPage(p);showing=true;
    dialog.showModal();
  }
  const stat=(m:Matchup)=>points?meanPoints(m).toFixed(0):rate(goal==='team'?teamRate(m):runnerRate(m));
</script>

{#snippet trio(group:number[])}
  <span class="trio">
    {#each group as i}
      <span class="strategy"><i style:background={i?colors[i-1]:'var(--subtle)'}></i>{i?styles[i]:'Rotating'}</span>
    {/each}
  </span>
{/snippet}

{#snippet skill(id:number)}
  <span class="skill" title={skillSummary(reference,id)}>
    <GameIcon name={skillIconKey(reference,id)} size={22}/>{skillName(reference,id)}
  </span>
{/snippet}

{#snippet sourcePicker()}
  {#if samples.length>1}
    <select aria-label="Opponent report races" value={sample.id} onchange={e=>{
      onSelect(e.currentTarget.value);query='';skillSort='owners';sort='races';timing=false;
      if(body)body.scrollTop=0;
    }}>
      {#each samples as s}<option value={s.id}>{s.label}</option>{/each}
    </select>
  {/if}
{/snippet}

<div class="summary">
  <div class="line summary-title">
    <h3>Opponent insights</h3>
    <button class="link" aria-haspopup="dialog" onclick={()=>open(matchups.length?'matchups':'rivals')} aria-label="View opponent report">View report ↗</button>
  </div>
  {@render sourcePicker()}
  {#if build&&matchups.length}
    <p class="context">{build.name} · {count(build.samples)} races</p>
    <div class="mini">
      <div class="line mini-heading"><small>Most common rivals</small><small>{primary}</small></div>
      {#each matchups.slice(0,3) as m}
        {@render trio(m.styles)}
        <b title={count(m.n)+' races'}>{stat(m)}</b>
      {/each}
    </div>
  {:else if field}
    <p class="context">{count(field.teams)} teams · {count(field.teams*3)} runners</p>
    {#each groups.slice(0,3) as g}
      <div class="line quick"><span class="strategy"><i style:background={colors[g.style-1]}></i>{styles[g.style]}</span>
        <span>{count(g.runners)} runners</span></div>
    {/each}
  {/if}
  {#if field}
    <div class="shortcuts">
      <button aria-haspopup="dialog" onclick={()=>open('skills')}>Rival skills</button>
      {#if available.includes('ideas')}
        <button aria-haspopup="dialog" onclick={()=>open('ideas')}>Build ideas</button>
      {:else}
        <button aria-haspopup="dialog" onclick={()=>open('rivals')}>Rival strategies</button>
      {/if}
    </div>
  {/if}
</div>

<dialog use:dismissDialog bind:this={dialog} aria-label="Opponent insights" onclose={()=>showing=false}>
  <div class="report">
    <div class="top">
      <div class="line">
        <h2>Opponent insights</h2>
        <div class="tools">
          {#if samples.length>1}{@render sourcePicker()}{:else}<span>{sample.label}</span>{/if}
          <button class="close" aria-label="Close opponent insights" onclick={()=>dialog.close()}>✕</button>
        </div>
      </div>
      <div class="tabs" role="group" aria-label="Report sections">
        {#each available as p}
          <button aria-pressed={current===p} onclick={()=>selectPage(p)}>{pages[p]}</button>
        {/each}
      </div>
    </div>
    <div class="body" bind:this={body}>
      {#if showing}
        {#if current==='matchups'&&build}
          <div class="intro">
            <div>
              <small>{build.name} · Your lineup</small>
              <strong>{@render trio(lineup)}</strong>
            </div>
            <div><small>Races</small><strong>{count(build.samples)}</strong></div>
            <div><small>Runner win rate</small><strong class:accent={goal==='solo'}>{rate(build.solo,build.samples)}</strong></div>
            <div><small>Team win rate</small><strong class:accent={goal==='team'}>{rate(build.team,build.samples)}</strong></div>
            {#if points}<div><small>Avg. points</small><strong class="accent">{build.value.toFixed(1)}</strong></div>{/if}
          </div>
          <div class="line heading">
            <h3>How did your team do?</h3>
            <label>Sort by
              <select aria-label="Sort matchups" bind:value={sort}>
                <option value="races">Most races</option>
                <option value="runner">Runner win rate</option>
                <option value="team">Team win rate</option>
                {#if points}<option value="points">Average points</option>{/if}
              </select>
            </label>
          </div>
          <p>{!points?'A race can count for two different rival lineups. ':''}{#if matchups.some(m=>m.n<20)}<span class="limited">●</span> Fewer than 20 races{/if}</p>
          <table>
            <thead><tr><th>Rival lineup</th><th>Races</th><th>Your win rate</th><th>Your team win rate</th>{#if points}<th>Avg. points</th>{/if}</tr></thead>
            <tbody>
              {#each ordered as m}
                <tr><th>{@render trio(m.styles)}</th>
                  <td>{#if m.n<20}<span class="limited" title="Fewer than 20 races">● </span>{/if}{count(m.n)}</td>
                  <td title={count(m.solo)+' wins in '+count(m.n)+' races'}>{rate(runnerRate(m))}</td>
                  <td title={count(m.team)+' wins in '+count(m.n)+' races'}><span class="meter" style:--value={rate(teamRate(m))}>{rate(teamRate(m))}</span></td>
                  {#if points}<td>{meanPoints(m).toFixed(1)}</td>{/if}
                </tr>
              {/each}
            </tbody>
          </table>
        {:else if current==='rivals'&&field}
          <div class="intro">
            <div><small>Rival teams</small><strong>{count(teams)}</strong></div>
            <div><small>Different runners</small><strong>{count(teams*3)}</strong></div>
            <div title="Counts every appearance, including when the same runner faced different builds.">
              <small>Runner appearances</small><strong>{count(field.starts)}</strong>
            </div>
          </div>
          <div class="line heading">
            <h3>How did rivals race?</h3>
            <div class="switch" role="group" aria-label="Rival results">
              <button aria-pressed={!timing} onclick={()=>timing=false}>Results</button>
              <button aria-pressed={timing} onclick={()=>timing=true}>Timing</button>
            </div>
          </div>
          <p>Repeat races count as new appearances. Debuffers are grouped separately.</p>
          <table>
            <thead><tr><th>Strategy</th><th>Runners</th>
              {#if timing}
                <th>Start delay</th><th title="Start delay under 20 ms">Good start</th><th>Finish time</th><th>Behind winner</th><th title="Average number of different skills activated per race">Skills used</th>
              {:else}
                <th>Appearances</th><th title="Average position after 10 seconds">Place at 10 s</th><th>Avg. finish</th><th>Runner win rate</th><th>Team win rate</th>
              {/if}
            </tr></thead>
            <tbody>{#each groups as g}
              <tr><th><span class="strategy"><i style:background={colors[g.style-1]}></i>{styles[g.style]}</span></th>
                <td>{count(g.runners)}</td>
                {#if timing}
                  <td>{g.delay.toFixed(1)} ms</td><td>{rate(g.good,g.starts)}</td><td>{g.seconds.toFixed(2)} s</td><td>+{g.gap.toFixed(2)} s</td><td>{g.casts.toFixed(1)}</td>
                {:else}
                  <td>{count(g.starts)}</td><td>{g.early.toFixed(2)}</td><td>{g.rank.toFixed(2)}</td><td>{rate(g.wins,g.starts)}</td>
                  <td><span class="meter" style:--value={rate(g.teamWins,g.starts)}>{rate(g.teamWins,g.starts)}</span></td>
                {/if}
              </tr>
            {/each}</tbody>
          </table>
          {#if timing}<p>Times are averages. A good start has less than 20 ms of delay.</p>{/if}
        {:else if current==='skills'&&field}
          <div class="line heading">
            <h3>Skills used by {count(field.matched)} {focus}</h3>
            <div class="tools">
              <input type="search" aria-label="Find rival skill" placeholder="Find a skill" bind:value={query}/>
              <label>Sort by
                <select aria-label="Sort rival skills" bind:value={skillSort}>
                  <option value="owners">Most common</option>
                  <option value="activation">Activation rate</option>
                  <option value="runner">Runner win rate</option>
                  <option value="team">Team win rate</option>
                  {#if history}<option value="history">{opponentProvider} team win rate</option>{/if}
                </select>
              </label>
            </div>
          </div>
          <p>Win rates describe rivals who had the skill. {build?'See Skill impact to estimate the benefit for your runner.':''}</p>
          {#if skills.length}
            <table class="skill-table">
              <thead><tr><th>Skill in your shop</th><th>Runners</th><th title="Share of appearances when the skill activated at least once">Activated</th><th>Runner win rate</th><th>Team win rate</th>
                {#if history}<th title="Average historical team win rate among these runners with public records">{opponentProvider} team win rate</th>{/if}
              </tr></thead>
              <tbody>{#each skills as s}
                <tr><th>{@render skill(s.id)}</th>
                  <td title={rate(s.runners,field.matched)+' of matching rivals'}>{count(s.runners)}</td>
                  <td title={count(s.active)+' of '+count(s.starts)+' appearances'}><span class="meter" style:--value={rate(s.active,s.starts)}>{rate(s.active,s.starts)}</span></td>
                  <td>{s.runners>=12?rate(s.solo):'—'}</td><td>{s.runners>=12?rate(s.team):'—'}</td>
                  {#if history}<td title={count(s.records)+' runners with public records'}>{s.records>=12&&s.historical!=null?rate(s.historical):'—'}</td>{/if}
                </tr>
              {/each}</tbody>
            </table>
          {:else}
            <p class="empty">{query.trim()?'No skills match this search.':'No matching rivals used skills from your shop.'}</p>
          {/if}
        {:else if current==='ideas'&&field}
          <div class="intro takeaway">
            <div><small>{sample.original?'Original search':'Opponent learning'}</small>
              <strong>{field.proposed?field.proposed+' extra '+(field.proposed===1?'build':'builds')+' tested':'No extra builds tested'}</strong>
            </div>
            <p>Rival results suggest skills to try. Your own races decide which build wins.</p>
          </div>
          <h3>What stood out among {focus}?</h3>
          {#if repeated}
            <p>Rivals with <b>{skillName(reference,repeated.id)}</b> had a higher {goal==='team'?'team':'runner'} win rate in both {opponentProvider} records and simulations.</p>
          {:else if !evidence.length&&!combos.length}
            <p>No skill showed a consistent difference in this sample.</p>
          {/if}
          {#if evidence.length}
            <p>Each result compares the {goal==='team'?'team':'runner'} win rate of similar rivals with and without a skill. A dash means the results were inconclusive.</p>
            <table class="ideas">
              <thead><tr><th>Skill</th>
                {#each sourceList as source}
                  <th>{source.title}<small>{count(source.data.runners)} runners studied</small></th>
                {/each}
              </tr></thead>
              <tbody>{#each evidence as {id}}
                <tr><th>{@render skill(id)}</th>
                  {#each sourceList as {data}}
                    {@const delta=data.signals[id]}
                    <td>
                      {#if delta!=null}
                        <b class:accent={delta>0} class:negative={delta<0}>{formatChange(delta)}</b>
                        <small>{count(data.owners[id])} with skill</small>
                      {:else}—{/if}
                    </td>
                  {/each}
                </tr>
              {/each}</tbody>
            </table>
          {/if}
          {#if combos.length}
            <h4>Skills used together</h4>
            <p>These rivals did better than expected from the two skills’ separate results.</p>
            <table>
              <thead><tr><th>Combination</th><th>Source</th><th>With both</th><th>Extra win rate</th></tr></thead>
              <tbody>{#each combos as c}
                <tr><th><div class="combination">{@render skill(c.i)} <span>+</span> {@render skill(c.j)}</div></th>
                  <td>{c.source}</td><td>{count(c.runners)}</td><td class="accent">{formatChange(c.delta)}</td></tr>
              {/each}</tbody>
            </table>
          {/if}
          <details class="method">
            <summary>How are rivals compared?</summary>
            <p>We account for stats, outfit and teammates. Two separate groups of rivals must show the same trend. Other differences can still affect the outcome, so these numbers can’t predict your personal gain.</p>
            {#each sourceList as source}
              <p>{source.title} · {count(source.data.runners)} matching runners</p>
            {/each}
          </details>
        {/if}
      {/if}
    </div>
    <div class="foot">
      {#if current==='ideas'}
        A rise from 10% to 11% is +1 percentage point (pp).
      {:else if current==='skills'}
        Win rates give each runner equal weight. A dash means fewer than 12 runners have data.
      {:else if total}
        <span>{count(teams)} of {count(total.eligible)} eligible teams{sample.available?' · '+rate(teams,sample.available)+' of the full dataset':''}</span>
        <span>{total.training?count(total.training)+' for the search · ':''}{count(total.finalists)} per {total.training?'finalist':'build'}</span>
      {:else}
        <span>{count(teams)} rival teams</span>
      {/if}
    </div>
  </div>
</dialog>

<style>
  .summary,.report{font-size:var(--font-12);font-variant-numeric:tabular-nums;line-height:1.45}
  .summary{container-type:inline-size}
  h2,h3,h4,p{margin:0}
  h2{font-size:var(--font-20)}
  h3{font-size:var(--font-15);font-weight:650}
  h4{font-size:var(--font-14)}
  .line,.foot,.tools,.tabs,.shortcuts,.switch,label,.trio,.strategy,.skill,.combination{display:flex;align-items:center;gap:8px}
  .line,.foot{justify-content:space-between}
  .line,.foot,.tools,.tabs,.trio,.combination{flex-wrap:wrap}
  .tools,.switch,label{min-width:0}
  .summary .line{gap:6px}
  .link{padding:3px 0;border:none;background:none;color:var(--accent-text)}
  .context{margin:6px 0 12px}
  .shortcuts{margin-top:12px;gap:6px}
  .shortcuts button{flex:1;min-width:0;padding:6px 5px;white-space:normal}
  .mini{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:8px 4px}
  .mini-heading{grid-column:1/-1}
  .mini b{text-align:right}
  .mini .trio{gap:2px 8px}
  .summary .trio,.summary .strategy{font-size:var(--font-11)}
  .summary select{margin-top:8px;width:100%}
  .summary b{font-weight:650}
  .quick{margin-top:5px}
  .strategy{display:inline-flex;gap:5px;font-weight:550;white-space:nowrap}
  .strategy i{width:7px;height:7px;border-radius:50%;flex:none}
  .skill{gap:7px;min-width:0;overflow-wrap:anywhere}
  .combination>span:not(.skill){color:var(--subtle,var(--muted))}
  .mini small{line-height:1.2}
  .summary small,.report small{font-size:var(--font-11);color:var(--subtle,var(--muted))}
  .summary p,.report p,.tools,.foot,label{color:var(--subtle,var(--muted))}
  .accent{color:var(--accent-text)}
  .negative{color:color-mix(in srgb,#fa8581 80%,var(--text))}
  .limited{color:#dfaa51}
  dialog{color:var(--text);background:var(--panel);border:1px solid var(--border);box-shadow:0 20px 90px #0007;border-radius:14px;padding:0;width:min(900px,94vw);height:min(680px,86dvh);max-height:86dvh;overflow:hidden}
  dialog::backdrop{background:#080b10a8;backdrop-filter:blur(5px)}
  .report{display:grid;grid-template-columns:minmax(0,1fr);grid-template-rows:auto minmax(0,1fr) auto;height:100%;min-width:0}
  .top{padding:18px 22px 0;border-bottom:1px solid var(--border)}
  .close{width:30px;height:30px;font-size:var(--font-15)}
  .tabs{margin-top:12px;gap:6px 18px}
  .tabs button{font-weight:600;padding:10px 2px;background:none;border:0;border-bottom:2px solid transparent;border-radius:0;color:var(--subtle,var(--muted));font-size:var(--font-13)}
  .tabs button:hover,.tabs button[aria-pressed=true]{color:var(--accent-text);border-bottom-color:var(--accent)}
  .switch button{padding:5px 10px}
  .switch button[aria-pressed=true]{color:var(--accent-text);background:var(--accent-soft);border-color:var(--accent)}
  .body{min-height:0;min-width:0;overflow:auto;overscroll-behavior:contain;scrollbar-gutter:stable;padding:18px 20px 18px 22px}
  .foot{min-height:44px;border-top:1px solid var(--border);background:var(--panel-raised);font-size:var(--font-11);padding:10px 22px}
  .intro{display:flex;align-items:center;gap:12px 26px;justify-content:space-between;flex-wrap:wrap;background:var(--panel-raised);border-radius:9px;padding:14px 18px;margin-bottom:20px}
  .intro small,.intro strong{display:block}
  .intro strong{font-size:var(--font-18);margin-top:3px}
  .intro .trio{font-size:var(--font-13);min-height:24px}
  .heading{margin-bottom:8px}
  .body p{margin-top:6px;line-height:1.55}
  .body .heading:not(:first-child){margin-top:18px}
  .takeaway p{max-width:350px;margin:0}
  h4,.method{margin-top:18px}
  .method summary{cursor:pointer;color:var(--accent-text)}
  .body p b{color:var(--text)}
  .skill-table th:first-child{width:31%}
  table{border-collapse:separate;border-spacing:0;table-layout:auto;width:100%;text-align:right;margin-top:12px;font-size:var(--font-12)}
  td,th{padding:9px 8px;border-bottom:1px solid var(--border);vertical-align:middle}
  td{white-space:nowrap}
  th:first-child{text-align:left;padding-left:0}
  td:last-child,th:last-child{padding-right:2px}
  thead th{text-transform:none;letter-spacing:normal;font-size:var(--font-11);color:var(--subtle,var(--muted));font-weight:500;position:sticky;top:-18px;background:var(--panel);z-index:1;border-block:1px solid var(--border)}
  tbody th{position:static;z-index:auto;color:var(--text);background:transparent;font-size:inherit;font-weight:550}
  table th{letter-spacing:normal;text-transform:none}
  tbody tr:hover{background:var(--panel-raised)}
  .ideas thead th:not(:first-child){width:24%}
  .ideas small{display:block;text-transform:none;font-weight:400;letter-spacing:normal}
  .meter{display:inline-block;min-width:7ch;text-align:right;padding:3px 6px;border-radius:4px;background:linear-gradient(to right,var(--accent-soft) var(--value),var(--panel-raised) var(--value))}
  select,input{min-width:0;max-width:100%;padding:6px 9px;border-radius:6px;border:1px solid var(--border);background-color:var(--bg);color:var(--text);font-size:var(--font-12)}
  select{max-width:min(100%,360px);text-overflow:ellipsis}
  input{width:150px}
  .empty{padding:24px 0;text-align:center}
  @container(max-width:285px){
    .summary-title h3{font-size:var(--font-14)}
    .mini .trio{gap:2px 5px}
    .mini .strategy{gap:3px}
    .mini .strategy i{width:5px;height:5px}
    .shortcuts button,.link{font-size:var(--font-11)}
  }
  @container advisor-layout (max-width:840px){
    .summary{display:flex;gap:8px 16px;align-items:center;flex-wrap:wrap}
    .summary-title{flex:1;min-width:220px}
    .summary .mini,.summary .quick{display:none}
    .summary .shortcuts,.summary .context,.summary select{margin:0}
    .summary .shortcuts button{flex:0 0 auto;padding-inline:10px;white-space:nowrap}
    .summary select{width:auto}
  }
  @media(max-width:740px){
    .intro{gap:12px}
    .body,.foot,.top{padding-inline:12px}
    .tabs{gap:8px}
    th,td{padding:7px 4px}
  }
</style>
