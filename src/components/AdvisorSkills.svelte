<script lang="ts">
  import type {Snippet} from 'svelte';
  import {skillName,skillSummary,type ReferenceData} from '../data/reference';
  import {skillIconKey} from '../data/game-icons';
  import {evolutionAction,type Choice,type SkillFamily,type ShopBudget,type Evolution} from '../data/advisor-shop';
  import GameIcon from './GameIcon.svelte';

  export let reference:ReferenceData;
  export let families:SkillFamily[];
  export let locked:number[],excluded:number[];
  export let disabled:boolean,sandbox:boolean;
  export let progress:Evolution[],previewReady:boolean;
  export let chooseForm:(evo:Evolution,evolve:boolean)=>void;
  export let budget:ShopBudget;
  export let toggle:(choice:Choice)=>void;
  export let rule:(choice:Choice,mode:string)=>void;
  export let inspect:(id:number)=>void;
  export let skillScore:Snippet<[Choice,boolean]>;
  export let skillEvolution:Snippet<[Evolution]>;
</script>

{#snippet lockIcon(state:string)}
  <svg width="15" height="15" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
    {#if state==='Excluded'}<circle cx="10" cy="10" r="7.5"/><path d="m5 5 10 10"/>
    {:else}<rect x="4" y="8" width="12" height="10" rx="2"/><path d={state==='Optional'?'M6 8V6a4 4 0 018-1':'M6 8V6a4 4 0 018 0v2'}/><path d="M10 12v2"/>{/if}
  </svg>
{/snippet}

{#snippet symbol(id:number)}
  <span class="symbol"><GameIcon name={skillIconKey(reference,id)} size={32}/></span>
{/snippet}

{#snippet obtained()}
  <small class="obtained">Obtained</small>
{/snippet}

{#snippet info(id:number,name:string)}
  <button class="info" type="button" aria-label={'Details for '+name} aria-haspopup="dialog" title={'Details for '+name} onclick={()=>inspect(id)}>
    <svg aria-hidden="true" width="17" height="17" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><circle cx="10" cy="10" r="8"/><path d="M10 9v5M10 6v.2"/></svg>
    <span>Details</span>
  </button>
{/snippet}

{#snippet requirements(evo:Evolution)}
  <span class="requirements" id={'requires-'+evo.id}>
    {#if evo.rank===null||evo.rank<evo.requiredRank}
      <span><i>{evo.rank===null?'?':'○'}</i>Awakening Lv. {evo.requiredRank}</span>
    {/if}
    {#each evo.requirements as group}
      {@const met=group.some(c=>c.total_count>0&&(c.projected_count??c.current_count)>=c.total_count)}
      <span>
        <i class:met>{met?'✓':group.some(c=>!c.total_count)?'?':'○'}</i>
        <span>
          {#each group as c,index}
            {#if index}{' or '}{/if}{c.description||'Unknown requirement'}
            {#if c.total_count>1||c.projected_count!=null}
              <strong title={c.projected_count!=null?'Current count → after this upgrade':undefined}>
                {c.current_count}{c.projected_count!=null?' → '+c.projected_count:''} / {c.total_count}
              </strong>
            {/if}
          {:else}Unknown requirement{/each}
        </span>
      </span>
    {/each}
  </span>
{/snippet}

<div class="catalog" role="list" aria-label="Skill families">
  {#each families as family (family.key)}
    {@const group=family.steps.find(s=>s.offer)?.offer?.group}
    {@const selected=group===undefined?undefined:budget.selected.get(group)}
    {@const evo=family.evolution&&(progress.find(e=>e.id===family.evolution?.id)??family.evolution)}
    {@const gold=evo&&family.steps.find(s=>s.id===evo.gold)?.offer}
    {@const top=evo&&evolutionAction(evo,gold,budget,excluded)}
    <div class="family" role="listitem" class:linked={!!evo||family.steps.length>1}>
      {#if evo&&top}
        {@const name=skillName(reference,evo.id)}
        <div class="step evolution" class:chosen={top.active} class:included={top.active}
          class:blocked={!top.canPick&&!top.active}>
          <button type="button" class="pick" disabled={disabled||!previewReady||!top.canPick}
            aria-pressed={top.active} aria-describedby={'requires-'+evo.id}
            aria-label={top.label+' '+name+' · '+top.cost+' SP'} title={(top.active&&top.canPick?'Remove from My Build · ':'')+skillSummary(reference,evo.id)}
            onclick={()=>top.active&&gold?toggle(gold):chooseForm(evo,true)}>
            {@render symbol(evo.id)}
            <span class="identity">
              <b>{name}</b>
              {@render requirements(evo)}
            </span>
            {#if gold}<span class="score">{@render skillScore(gold,true)}</span>{/if}
            <span class="price">
              <b>{top.cost} SP</b>
              {#if top.active}{@render obtained()}
              {:else if top.label!=='Buy'&&top.label!=='Requirements unmet'}<small>{top.label}</small>{/if}
            </span>
          </button>
          <div class="tools">{@render info(evo.id,name)}</div>
        </div>
      {/if}
      {#each family.steps as step (step.id)}
        {@const c=step.offer}
        {@const name=skillName(reference,step.id)}
        {@const isGold=evo?.gold===step.id}
        {@const toGold=isGold&&!!top?.active}
        {@const state=!c?'Learned':locked.includes(c.id)?'Locked':excluded.includes(c.id)?'Excluded':'Optional'}
        {@const chosen=!toGold&&selected?.id===step.id}
        {@const action=budget.actions.get(step.id)}
        {@const lower=toGold||action?.label==='Downgrade'}
        {@const canPick=toGold?previewReady:!!action?.canPick}
        {@const shortfall=action?.shortfall??0}
        <div class="step" class:chosen class:owned={!c} class:included={chosen||lower||(!c&&!!selected)}
          class:expensive={shortfall>0} class:blocked={!!c&&!canPick&&!chosen&&!lower}>
          <button type="button" class="pick" disabled={disabled||!canPick}
            aria-pressed={c||toGold?chosen:undefined}
            aria-label={toGold?'Downgrade to '+name+' · 0 SP':action?action.label+' '+name+' · '+(lower?'refund '+(-action.cost):chosen?c?.price:action.cost)+' SP'+(shortfall?' · '+shortfall+' SP short':''):name+' · Learned'}
            title={(chosen&&canPick?'Remove from My Build · ':'')+skillSummary(reference,step.id)}
            onclick={()=>isGold&&evo&&!chosen?chooseForm(evo,false):c&&toggle(c)}>
            {@render symbol(step.id)}
            <span class="identity">
              <b class:gold={isGold||c?.gold}>{name}</b>
              {#if c}
                <small>{c.recorded?'In-game pick · ':c.native?'Outfit · ':''}{c.gold?'Gold':c.id>=900000?'Inherited':'Standard'}{c.via?' · Requires '+skillName(reference,c.via):c.conflict==='Unsupported'?' · Unsupported':c.conflict?' · '+c.conflict+' mismatch':''}</small>
              {/if}
            </span>
            {#if c}
              <span class="score">{@render skillScore(c,false)}</span>
              <span class="hint" title={sandbox?'Custom hint':'From career data'}>Hint Lv. {c.hint}</span>
            {/if}
            {#if toGold}
              <span class="price"><b class="refund">↶ Downgrade</b><small>Same SP</small></span>
            {:else if c}
              <span class="price">
                {#if lower&&action}
                  <b class="refund">{canPick?'↶ Downgrade':'Included'}</b>
                  <small>{canPick?'Refund '+(-action.cost)+' SP':c.price+' SP'}</small>
                {:else}
                  <b>{selected&&!chosen?'+':''}{action?.label==='Upgrade'?action.cost:c.price} SP</b>
                  {#if chosen}{@render obtained()}
                  {:else if shortfall}<small>{shortfall} SP short</small>
                  {:else if selected}<small>Upgrade</small>{/if}
                {/if}
              </span>
            {:else}<span class="price">{@render obtained()}</span>{/if}
          </button>
          <div class="tools">
            {@render info(step.id,name)}
            {#if c}
              {@const next=state==='Locked'?'exclude':state==='Excluded'?'auto':canPick?'lock':'exclude'}
              <button class="lock" class:locked={state==='Locked'} class:excluded={state==='Excluded'}
                disabled={disabled} aria-label={name+' · '+state} title={next==='auto'?'Allow in builds':next==='lock'?'Require this purchase':'Exclude from builds'}
                onclick={()=>rule(c,next)}>
                {@render lockIcon(state)}{state}
              </button>
            {:else}
              <span class="lock learned" title="Already learned before this shop">{@render lockIcon(state)}Learned</span>
            {/if}
          </div>
        </div>
      {/each}
      {#if evo}{@render skillEvolution(evo)}{/if}
    </div>
  {:else}<small>No matching skills.</small>{/each}
</div>

<style>
  .catalog{display:grid;gap:8px;container:catalog / inline-size;grid-template-columns:minmax(0,1fr)}
  .family{border:1px solid var(--border);background:var(--panel-raised);border-radius:11px;min-width:0}
  .step{position:relative;display:flex;align-items:center;gap:8px;padding:0 10px 0 0;border-radius:10px}
  .step:not(:first-child){border-top:1px solid var(--border);border-top-left-radius:0;border-top-right-radius:0}
  .step:not(:last-child){border-bottom-left-radius:0;border-bottom-right-radius:0}
  .step.included{box-shadow:inset 2px 0 color-mix(in srgb,var(--accent) 45%,var(--border))}
  .step:not(.included,.owned,.blocked,.evolution){background:color-mix(in srgb,var(--panel-raised) 96%,white)}
  .step:not(.included,.owned):has(.pick:enabled:hover){background:color-mix(in srgb,var(--text) 9%,var(--panel-raised))}
  .linked .step:has(+.step)::after,.linked .step+.step::before{
    content:'';position:absolute;left:27px;top:calc(50% + 17px);bottom:-1px;width:2px;background:var(--border);pointer-events:none}
  .linked .step+.step::before{top:-1px;bottom:calc(50% + 17px)}
  .linked .included+.included::before,.linked .included:has(+.included)::after{background:color-mix(in srgb,var(--accent) 65%,var(--border))}
  button{border:1px solid transparent;background:none;font-size:inherit}
  button:enabled:focus-visible{outline-offset:-3px}
  .pick{display:flex;gap:10px;align-items:center;flex:1;min-width:0;text-align:left;min-height:64px;padding:8px 2px 8px 11px;
    white-space:normal;color:var(--text);font-weight:400;border-radius:9px}
  .pick:disabled{opacity:1;cursor:default}
  .pick:hover{background:transparent;border-color:transparent}
  .symbol{display:grid;place-items:center;width:32px;flex:none;position:relative}
  .price .obtained{display:block;width:fit-content;margin:3px 0 0 auto;border-radius:20px;
    background:#c72c4c;color:white;line-height:1.45;padding:0 7px;font-weight:700;letter-spacing:.01em}
  .identity{flex:1;min-width:0;overflow-wrap:anywhere}
  .identity b{font-size:var(--font-13)}
  .gold{color:color-mix(in srgb,#f2aa2c 70%,var(--text))}
  .score:empty{display:none}
  .score{width:clamp(176px,31%,215px);flex:none;min-width:0;text-align:right;overflow-wrap:anywhere}
  small{display:block;color:var(--subtle);font-size:var(--font-11)}
  .hint{font-size:var(--font-11);white-space:nowrap;color:var(--subtle)}
  .price{flex:none;width:6.4em;font-size:var(--font-12);text-align:right}
  .evolution{background:linear-gradient(100deg,color-mix(in srgb,#c58aff 9%,transparent),transparent 75%)}
  .evolution .identity b{color:color-mix(in srgb,#ce87f2 60%,var(--text))}
  .evolution.blocked{background:color-mix(in srgb,var(--bg) 48%,var(--panel-raised))}
  .evolution.blocked .identity b{color:var(--muted)}
  .evolution .price{width:8em}
  .evolution .tools{padding-right:calc(8.2 * var(--font-11) + 5px)}
  .requirements{display:grid;gap:2px;margin-top:3px;font-size:var(--font-11);color:var(--subtle)}
  .requirements>span{display:flex;gap:5px;align-items:baseline}
  .requirements i{font-style:normal;font-weight:700;width:1em;text-align:center;flex:none}
  .requirements .met{color:var(--accent-text)}
  .requirements strong{font-variant-numeric:tabular-nums;white-space:nowrap;font-weight:600;margin-left:4px;color:var(--muted)}
  .step:is(.chosen,.owned,.included){background:color-mix(in srgb,var(--bg) 82%,black)}
  :global(:root[data-theme=light]) .step:is(.chosen,.owned,.included){background:color-mix(in srgb,var(--text) 13%,var(--panel-raised))}
  .step:is(.chosen,.owned) .symbol{filter:saturate(.45) brightness(.75)}
  .step:is(.chosen,.owned) .identity b,.step.chosen .price b{color:var(--subtle)}
  .step:is(.chosen,.owned):focus-within .symbol{filter:none}
  .step.chosen:has(.pick:is(:hover,:focus-visible)) .identity b{color:var(--text)}
  .step.chosen .pick:enabled:is(:hover,:focus-visible) .obtained{background:#b32041}
  .included:not(.chosen) :is(.pick,.tools){filter:grayscale(.8);opacity:.65}
  .included:not(.chosen) .symbol{filter:brightness(.76)}
  .step.included:not(.chosen):is(:hover,:focus-within) :is(.pick,.tools,.symbol){filter:none;opacity:1}
  .refund{font-weight:550}
  .price small{margin-top:2px}
  .price b{white-space:nowrap}
  .blocked .pick{color:var(--muted)}
  .blocked .symbol{filter:grayscale(1);opacity:.55}
  .blocked .gold{color:inherit}
  .blocked .score,.blocked .hint,.blocked .identity small{filter:grayscale(1);opacity:.76}
  .expensive{background:color-mix(in srgb,var(--bg) 56%,var(--panel-raised))}
  .expensive .price b{color:var(--muted)}
  .expensive .price small{white-space:nowrap}
  .step:not(.chosen) .pick:disabled .price{color:var(--subtle)}
  .tools,.lock,.info{display:flex;align-items:center;gap:5px}
  .lock,.info{justify-content:center;padding:6px 7px;color:var(--subtle);font-size:var(--font-11);border-radius:7px}
  .lock{width:8.2em;border:1px solid var(--border);background:var(--panel)}
  .learned{background:none;border-color:transparent;font-weight:600}
  .locked,.info:hover,.lock:enabled:hover{color:var(--accent-text);border-color:var(--accent)}
  .excluded{color:color-mix(in srgb,#ef8257 77%,var(--text))}
  .pick,.tools button{scroll-margin-block:140px 16px}
  @container catalog (max-width:54em){
    .tools,.pick{gap:8px}
    .tools{gap:3px}
    .info{padding:6px 4px}
    .hint{padding-inline:5px}
  }
  @container catalog (max-width:46em){
    .pick{display:grid;grid-template-columns:32px minmax(0,1fr) auto;gap:2px 9px}
    .identity{grid-column:2}
    .identity small{display:inline}
    .symbol{grid-row:1 / span 2;align-self:center}
    .price{grid-area:1/3}
    .hint{grid-area:2/3;text-align:right;padding:0}
    .score{grid-area:2/2;width:100%;max-width:208px;text-align:left}
    .pick:not(:has(.score:not(:empty))) .price{grid-row:1 / span 2}
    .pick:not(:has(.score:not(:empty))) .hint{grid-area:2/2;text-align:left}
    .identity b{display:block}
    .tools{flex-direction:column-reverse;gap:0}
    .evolution .tools{padding:0;width:calc(8.2 * var(--font-11))}
    .lock,.info{padding:4px}
    .step{padding-right:6px;gap:4px}
    .pick{padding-block:8px}
  }
  @container catalog (max-width:32em){
    .pick{grid-template-columns:32px minmax(0,1fr) auto;column-gap:7px}
    .pick .identity{grid-column:2 / -1}
    .pick .price,.pick:not(:has(.score:not(:empty))) .price{grid-area:2/3}
    .hint,.pick:not(:has(.score:not(:empty))) .hint{grid-area:2/2;text-align:left}
    .pick:has(.score:not(:empty)) .hint{grid-area:3/2}
    .evolution .pick .price,.evolution .pick:not(:has(.score:not(:empty))) .price{grid-column:2 / -1;display:flex;gap:6px;align-items:baseline;width:auto}
    .evolution .pick:has(.score:not(:empty)) .price{grid-row:3}
    .score{grid-area:2/2}
    .symbol{grid-row:1 / span 3}
    .pick{min-height:84px}
  }
</style>
