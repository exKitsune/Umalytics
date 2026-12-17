<script lang="ts">
  import type {ReferenceData} from '../data/reference';
  import {skillName,skillSummary} from '../data/reference';
  import {skillIconKey} from '../data/game-icons';
  import {baseSkill,evolutionFor} from '../data/installed-master';
  import {editorSkillName,nativeUnique,outfitUniques,ownInherited} from '../sandbox/editor';
  import {catalogFamilies} from '../data/advisor-shop';
  import {skillSearch} from '../sandbox/search';
  import {statColors} from '../sandbox/stat-colors';
  import {addOffer,available,changeOutfit,changePotential,manualOffer,offerOutfit,customRunner,isManual,learn,learned,milestone,
    nativeOffers,priceSteps,rebuild,removeOffer,tier,type SandboxRunner} from '../data/advisor-custom';
  import GameIcon from './GameIcon.svelte';
  import UmaAptitudes from './UmaAptitudes.svelte';
  import UmaOutfitPicker from './UmaOutfitPicker.svelte';
  import ScreenshotImportIcon from './ScreenshotImportIcon.svelte';

  export let reference:ReferenceData;
  export let draft:SandboxRunner;
  export let busy:boolean;
  export let error:string;
  export let onApply:()=>void;
  export let onCancel:(()=>void)|undefined;
  export let onScan:()=>void;
  export let inspect:(id:number)=>void;

  const stats=['speed','stamina','power','guts','wisdom'] as const;
  const labels=['Speed','Stamina','Power','Guts','Wit'];
  const grades=[0,1,2,3,4,5];
  let query='',tab=learned(draft,reference).length&&!draft.offers.length?'learned':'shop',scope='all',limit=50,confirmReset=false;
  let collapsed=false;
  let list:HTMLDivElement,catalogBox:HTMLDivElement;
  $: count=draft.offers.reduce((n,o)=>n+priceSteps(draft,o).length,0);
  $: card=draft.uma.cardId;
  $: uniques=outfitUniques(reference,card);
  $: unique=draft.uma.skills.find(s=>nativeUnique(reference.metadata.skills[s.id]));
  $: inventory=learned(draft,reference);
  $: own=ownInherited(card);
  $: native=nativeOffers(card,draft.rank).filter(i=>available(i,reference));
  $: milestones=Object.entries(reference.metadata.skills).flatMap(([key])=>{
    const id=+key,rule=evolutionFor(id);
    if(!rule||rule.card!==card||rule.rank>draft.rank)return [];
    const items=rule.groups.flat().filter(isManual);
    return items.length?[{id,items}]:[];
  });
  $: catalog=skillSearch(reference,'',own).filter(row=>available(row.id,reference)||
    (tab==='learned'&&evolutionFor(row.id)?.card===card&&available(baseSkill(row.id),reference)
      &&(!reference.engineSkillIds||reference.engineSkillIds.has(String(row.id)))));
  $: availableIds=new Set(catalog.map(r=>r.id));
  $: results=catalogFamilies(catalog,(query?skillSearch(reference,query,own):catalog)
    .filter(r=>availableIds.has(r.id)&&(scope==='all'||(scope==='gold'?tier(r.id).rarity===2:
      scope==='outfit'?native.includes(baseSkill(r.id)):String(r.id).startsWith('9')))));
  $: if(query||scope){limit=50;if(catalogBox)catalogBox.scrollTop=0;}
  $: if(tab&&list)list.scrollTop=0;
  $: floor=new Map(inventory.map(s=>[tier(s.id)?.group,tier(s.id)?.order]));
  $: ceiling=new Map(draft.offers.map(o=>[tier(o.id).group,tier(o.id).order]));
  function chooseCard(id:number){changeOutfit(draft,id,reference);draft=draft;confirmReset=false;}
  function add(id:number,mode:string){
    if(mode==='shop')addOffer(draft,id);
    else learn(draft,id);
    draft=draft;
    if(mode===tab&&list)list.scrollTop=0;
  }
  function remove(id:number){
    draft.uma.skills=draft.uma.skills.filter(s=>s.id!==id);
  }
  function transfer(id:number){
    if(tab==='learned'){remove(id);add(baseSkill(id),'shop');}
    else add(id,'learned');
  }
</script>

{#snippet detailsIcon(id:number,size:number)}
  <button type="button" class="inspect" title="Skill details" aria-haspopup="dialog"
    aria-label={'Details for '+skillName(reference,id)} onclick={()=>inspect(id)}>
    <GameIcon name={skillIconKey(reference,id)} {size}/>
    <span aria-hidden="true">i</span>
  </button>
{/snippet}

<div class="workbench" class:collapsed>
  <div class="head">
    <h2>{collapsed?reference.metadata.characters[draft.uma.charaId]+' · '+draft.budget+' SP':'Custom runner'}</h2>
    <div class="actions">
      {#if confirmReset}
        <span>Clear this draft?</span><button disabled={busy} onclick={()=>{draft=customRunner(reference);confirmReset=false;query='';tab='shop';scope='all'}}>Clear</button>
        <button onclick={()=>confirmReset=false}>Keep editing</button>
      {:else}
        {#if onCancel}<button disabled={busy} onclick={onCancel}>Cancel</button>{/if}
        <button disabled={busy} onclick={()=>confirmReset=true}>Start over</button>
        <button disabled={busy} aria-pressed={collapsed} onclick={()=>collapsed=!collapsed}>
          <svg width="16" height="16" viewBox="0 0 18 18" aria-hidden="true"><path d={collapsed?'M2 7h5V2m9 9h-5v5M7 7 2 2m9 9 5 5':'M7 2H2v5m9 9h5v-5M2 2l5 5m9 9-5-5'} fill="none" stroke="currentColor" stroke-width="1.6"/></svg>
          {collapsed?'Show runner':'Expand skills'}
        </button>
        <button class="scan" disabled={busy} onclick={onScan}><ScreenshotImportIcon size={21}/>Import screenshots</button>
        <button class="primary" disabled={busy||!unique} onclick={onApply}>{busy?'Preparing…':'Use runner →'}</button>
      {/if}
    </div>
  </div>
  {#if error}<span role="alert">{error}</span>{/if}
  <div class="layout" inert={busy}>
    <section class="runner">
      <UmaOutfitPicker {reference} cardId={card} onSelect={chooseCard}/>
      <div class="stats">
        {#each stats as key,i}
          <label style:--stat={statColors[key]}><GameIcon name={'stat-'+key} size={24}/>{labels[i]}
            <input type="number" min="1" max="2000" aria-label={labels[i]} bind:value={draft.uma.stats[key]}/>
          </label>
        {/each}
      </div>
      <div class="fields">
        <label>Available SP<input type="number" min="0" max="99999" bind:value={draft.budget}/></label>
        <label>Potential<select value={draft.rank} onchange={e=>{changePotential(draft,+e.currentTarget.value,reference);draft=draft}}>{#each [1,2,3,4,5] as n}<option value={n}>Lv. {n}</option>{/each}</select></label>
        <label class="check"><input type="checkbox" bind:checked={draft.fast}/>Fast Learner</label>
      </div>
      <div class="strategy" role="group" aria-label="Running strategy">
        {#each ['Front','Pace','Late','End'] as style,i}
          <button class:chosen={draft.strategy===i+1} aria-pressed={draft.strategy===i+1} onclick={()=>draft.strategy=i+1}>{style}</button>
        {/each}
      </div>
      {#if unique}
        <div class="unique">
          {@render detailsIcon(unique.id,29)}
          {#if uniques.length>1}
            <select aria-label="Unique skill" value={unique.id} onchange={e=>{draft.uma.skills=[{id:+e.currentTarget.value,level:unique?.level??1},...inventory]}}>
              {#each uniques as id}<option value={id}>{skillName(reference,id)}</option>{/each}
            </select>
          {:else}<b>{skillName(reference,unique.id)}</b>{/if}
          <select aria-label="Unique skill level" value={unique.level} onchange={e=>{draft.uma.skills=[{id:unique!.id,level:+e.currentTarget.value},...inventory]}}>
            {#each [1,2,3,4,5,6] as n}<option value={n}>Lv. {n}</option>{/each}
          </select>
        </div>
      {:else}<span role="alert">Choose an outfit with a unique skill.</span>{/if}
      <UmaAptitudes value={draft.uma.aptitudes} onChange={(key,grade)=>draft.uma.aptitudes[key]=grade}/>
      <details open={draft.completed.length>0}>
        <summary>Career details &amp; evolution goals</summary>
        <div class="fields">
          <label>Fans<input type="number" min="0" bind:value={draft.uma.fans}/></label>
          <label>Career wins<input type="number" min="0" max="1000" bind:value={draft.uma.careerWins}/></label>
        </div>
        {#each milestones as evo}
          <b class="milestone">{skillName(reference,evo.id)}</b>
          {#each evo.items as id}
            <label class="goal"><input type="checkbox" value={id} bind:group={draft.completed}/>{milestone(id)}</label>
          {/each}
        {/each}
        <small>Stats and skill counts are checked for each build.</small>
      </details>
    </section>
    <section class="skills">
      <div class="tabs" role="group" aria-label="Add skills to">
        <button class:chosen={tab==='shop'} aria-pressed={tab==='shop'} onclick={()=>tab='shop'}>Available to buy <span>{count}</span></button>
        <button class:chosen={tab==='learned'} aria-pressed={tab==='learned'} onclick={()=>tab='learned'}>Already learned <span>{inventory.length}</span></button>
      </div>
      <div class="browse">
      <div class="catalog-search">
        <input type="search" placeholder="Search skills…" aria-label="Find a skill" bind:value={query}/>
        <select aria-label="Skill category" bind:value={scope}>
          <option value="all">All skills</option><option value="outfit">Outfit</option>
          <option value="gold">Gold</option><option value="inherited">Inherited</option>
        </select>
      </div>
      <div class="catalog" bind:this={catalogBox} aria-label="Skill catalog">
        {#each results.slice(0,limit) as family (tier(family[0].id).group)}
          <div class="catalog-family" class:linked={family.length>1}>
          {#each family as skill (skill.id)}
          {@const row=tier(skill.id)}
          {@const learnedHere=(floor.get(row.group)??0)>=row.order}
          {@const inShop=(ceiling.get(row.group)??0)>=row.order}
          {@const added=learnedHere||tab==='shop'&&inShop}
          <div class="catalog-row" class:added>
          {@render detailsIcon(skill.id,29)}
          <button class="add-skill" disabled={added||busy} class:gold={row.rarity===2&&!evolutionFor(skill.id)} title={skillSummary(reference,skill.id)}
            aria-label={(learnedHere?'Learned ':added?'In shop ':tab==='shop'?'Offer ':'Learn ')+skill.name}
            onclick={()=>add(skill.id,tab)}>
            <span>{skill.name}</span>
            <b aria-hidden="true">{added?'✓':'+'}</b>
          </button>
          </div>
          {/each}
          </div>
        {:else}<small>No skills found.</small>{/each}
        {#if results.length>limit}<button class="more" onclick={()=>limit+=60}>Show more</button>{/if}
      </div>
      </div>
      <div class="selection">
      <div class="subhead">
        {#if tab==='shop'}
          <h3>Shop &amp; hints</h3>
          <button disabled={busy||!native.some(i=>tier(i).order>Math.max(ceiling.get(tier(i).group)??0,floor.get(tier(i).group)??0))}
            onclick={()=>{offerOutfit(draft,reference);draft=draft}}>+ Outfit skills</button>
        {:else}
          <h3>Learned skills</h3>
          <button disabled={busy||!inventory.some(s=>available(baseSkill(s.id),reference))}
            title="Move purchases to the shop and add their current cost to available SP"
            onclick={()=>{rebuild(draft,reference);draft=draft;tab='shop'}}>Rebuild with refunded SP</button>
        {/if}
      </div>
      <div class="list" bind:this={list}>
        {#if tab==='shop'}
          {#each draft.offers as o,i (o.id)}
            {@const chain=priceSteps(draft,o).reverse()}
            {@const linked=chain.length>1}
            <div class="chain" class:linked>
              {#each chain as step,j (step.id)}
                {@const name=skillName(reference,step.id)}
                {@const gold=tier(step.id).rarity===2}
                {@const final=step.id===o.id}
                {@const upgrade=j<chain.length-1}
                {@const total=chain.slice(j).reduce((n,s)=>n+s.price,0)}
                <div class="entry">
                  {@render detailsIcon(step.id,31)}
                  <div class="skill-name" title={skillSummary(reference,step.id)}>
                    <b class:gold>{editorSkillName(reference,step.id)}</b>
                    {#if String(step.id).startsWith('9')}<small>Inherited</small>{/if}
                    {#if upgrade}<small>{total} SP total</small>{/if}
                  </div>
                  <span class="cost">{upgrade?'+':''}{step.price} <small>SP</small></span>
                  <label class="hint" title={chain.some((s,k)=>k!==j&&tier(s.id).rarity===tier(step.id).rarity)?'The ○ and ◎ tiers share a hint level.':undefined}>
                    <select aria-label={'Hint for '+name}
                      value={step.white?o.white:o.hint}
                      onchange={e=>{manualOffer(o,step.id);draft.offers[i][step.white?'white':'hint']=+e.currentTarget.value}}>
                      {#each grades as level}<option value={level}>Lv. {level}</option>{/each}
                    </select>
                  </label>
                  <button class="move" aria-label={'Mark '+name+' learned'} title="Mark learned" onclick={()=>transfer(step.id)}>
                    <svg aria-hidden="true" width="15" height="15" viewBox="0 0 18 18"><path d="m3 9 4 4 8-9" stroke="currentColor" stroke-width="2" fill="none"/></svg>
                  </button>
                  {#if final}
                    <button class="remove" title="Remove offer" aria-label={'Remove '+name} onclick={()=>{removeOffer(draft,o.id);draft=draft}}>×</button>
                  {:else}
                    <span class="link-icon" title={'Required for '+skillName(reference,chain[j-1].id)}>
                      <svg aria-hidden="true" viewBox="0 0 20 20" width="15" height="15"><path d="M8 6l2-2a4 4 0 1 1 6 6l-2 2m-2 2-2 2a4 4 0 1 1-6-6l2-2m1 5 6-6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>
                    </span>
                  {/if}
                </div>
              {/each}
            </div>
          {:else}
            <div class="empty">
              <ScreenshotImportIcon size={36}/>
              <b>No offers yet</b>
              <p>Choose from the catalog or import the skill selection screen.</p>
            </div>
          {/each}
        {:else}
          {#each inventory as s (s.id)}
            <div class="entry">
              {@render detailsIcon(s.id,28)}
              <b class="skill-name">{skillName(reference,s.id)}</b>
              {#if available(baseSkill(s.id),reference)}<button onclick={()=>transfer(s.id)}>Move to shop</button>{/if}
              <button aria-label={'Remove '+skillName(reference,s.id)} onclick={()=>remove(s.id)}>×</button>
            </div>
          {:else}<p>Learned skills stay equipped and cost no SP.</p>{/each}
        {/if}
      </div>
      </div>
    </section>
  </div>
</div>
<style>
  .workbench{display:grid;gap:14px;--list-height:clamp(400px,calc(100dvh - 344px),1030px)}
  .head,.actions,.subhead,.unique,.entry,.strategy,.tabs,.fields,.catalog-search{display:flex;align-items:center;gap:8px}
  .head,.subhead{justify-content:space-between;flex-wrap:wrap}
  h2,h3,p{margin:0}h2{font-size:var(--font-20)}h3{font-size:var(--font-15)}
  .actions,.fields{flex-wrap:wrap}
  .layout{display:grid;grid-template-columns:clamp(352px,26%,435px) minmax(0,1fr);gap:14px;align-items:start}
  section{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:16px;min-width:0}
  .runner,.skills{display:grid;gap:14px;grid-template-columns:minmax(0,1fr)}
  .skills{grid-template-columns:minmax(255px,1fr) minmax(406px,1.22fr);gap:15px}
  .tabs{grid-column:1/-1}
  .scan,.chosen,.subhead button{color:var(--accent-text)}
  .actions button,.scan{gap:7px}
  .chosen{background:var(--accent-soft);border-color:var(--accent)}
  .primary{color:#142009;background:var(--accent);border:0;font-weight:700;padding:10px 18px}
  label,small,p{color:var(--subtle);font-size:var(--font-12)}
  label{display:grid;gap:5px}
  .fields label{flex:1 1 92px;min-width:0}
  .fields .check,.goal{display:flex;align-items:center;cursor:pointer}
  .fields .check{align-self:end;min-height:35px;white-space:nowrap}
  input,select,button{min-width:0;font-size:inherit}
  input,select{color:var(--text);background:var(--bg);border:1px solid var(--border);border-radius:7px;padding:8px}
  input[type=checkbox]{accent-color:var(--accent);width:15px;height:15px}
  input[type=number]{width:100%;font-size:var(--font-14);font-weight:600;appearance:textfield}
  input[type=number]::-webkit-inner-spin-button{appearance:none}
  .stats{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:7px}
  .stats label{justify-items:center}
  .stats input{text-align:center;border-bottom:2px solid var(--stat);padding-inline:3px}
  .strategy button,.tabs button{flex:1;min-height:36px}
  .tabs button{font-weight:600;gap:8px;white-space:normal}
  .tabs span{font-variant-numeric:tabular-nums;border-radius:8px;padding:1px 6px;background:var(--bg)}
  .unique b,.unique select:first-of-type:not(:last-child){flex:1;min-width:0}
  .unique select:last-child{flex:none}
  details{padding-top:12px;border-top:1px solid var(--border)}
  details[open] summary{margin-bottom:12px}
  summary{font-weight:600;cursor:pointer}
  .milestone,details small{display:block;margin-top:12px}.goal{margin:4px 0}
  .catalog-search input{flex:1}
  .browse,.selection{display:grid;grid-template-rows:auto minmax(0,1fr);gap:12px;min-width:0}
  .browse{container:catalog-size / inline-size}
  .selection{container:offer-size / inline-size}
  .subhead,.catalog-search{min-height:39px}
  .catalog,.list{overflow:auto;scrollbar-width:thin;scrollbar-gutter:stable;overscroll-behavior:contain;height:var(--list-height)}
  .catalog{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,225px),1fr));gap:5px;align-content:start;padding-right:3px}
  .catalog-family{position:relative;min-width:0;background:var(--bg);border-radius:9px;align-self:start}
  .catalog-row{display:flex;align-items:center;gap:5px;padding:0 6px 0 10px}
  .catalog-family.linked .catalog-row{padding-left:21px}
  .catalog-family.linked:before{top:25px;bottom:25px}
  .catalog-row.added{background:color-mix(in srgb,var(--text) 4%,var(--bg));box-shadow:inset 2px 0 var(--accent)}
  .catalog-row.added:first-child{border-radius:9px 9px 0 0}
  .catalog-row.added:last-child{border-bottom-left-radius:9px;border-bottom-right-radius:9px}
  .catalog-row.added .add-skill{opacity:1}
  .catalog-row+.catalog-row{border-top:1px solid var(--border)}
  .add-skill,.catalog .more{background:transparent;border:1px solid transparent;padding:8px;text-align:left;gap:8px;min-height:51px;justify-content:flex-start;white-space:normal;font-size:var(--font-14);flex:1}
  .add-skill:enabled:hover{background:var(--accent-soft)}
  .add-skill span,.skill-name{flex:1;min-width:0;overflow-wrap:anywhere}
  .inspect{position:relative;display:grid;place-items:center;border:none;background:none;padding:0;flex:none}
  .inspect span{position:absolute;bottom:-3px;right:-4px;color:var(--text);background:var(--panel);border:1px solid var(--border);border-radius:50%;height:15px;width:15px;font:700 11px/13px system-ui}
  .inspect:hover span{border-color:var(--accent);color:var(--accent-text)}
  .catalog button b{color:var(--accent-text);font-size:var(--font-16)}
  .catalog .more{grid-column:1 / -1;justify-content:center;color:var(--accent-text)}
  .gold{color:var(--warning,#dca643)}
  .list{padding-right:3px;display:flex;flex-direction:column;gap:7px}
  .entry{padding:10px;min-height:60px;border-radius:9px;background:var(--bg);font-size:var(--font-14);gap:10px}
  .chain{position:relative;flex:none}
  .entry .move,.entry .remove,.link-icon{width:29px;height:29px;flex:none;display:grid;place-items:center;padding:0}
  .entry .move{color:var(--accent-text)}
  .entry .remove{font-size:var(--font-18);color:var(--subtle)}
  .entry button:hover{background:var(--panel)}
  .linked{background:var(--bg);border-radius:9px}
  .linked .entry{background:transparent;padding-left:21px}
  .linked:before{position:absolute;content:"";left:11px;top:30px;bottom:30px;width:6px;border:1px solid color-mix(in srgb,var(--subtle) 58%,transparent);border-right:0;border-radius:5px 0 0 5px}
  .link-icon{color:var(--muted)}
  .skill-name small{display:block;margin-top:2px}
  .cost{white-space:nowrap;font-weight:650;text-align:right}
  .cost small{font-weight:450}
  .hint select{width:72px;padding:7px 8px;font-weight:600;background-color:var(--panel)}
  .empty{height:100%;min-height:200px;padding:22px;display:flex;gap:10px;flex-direction:column;align-items:center;justify-content:center;border:1px dashed var(--border);border-radius:10px;text-align:center;color:var(--subtle)}
  .empty b{color:var(--text);font-size:var(--font-16)}
  .empty p{max-width:245px}
  .list>p{border:1px dashed var(--border);border-radius:9px;padding:20px;text-align:center}
  [role=alert]{color:var(--danger,#e77d75)}
  button:enabled:hover{border-color:var(--accent)}
  .collapsed .runner{display:none}
  .collapsed .layout{grid-template-columns:minmax(0,1fr)}
  .collapsed .skills{grid-template-columns:minmax(280px,1.12fr) minmax(415px,1fr)}
  .collapsed{--list-height:clamp(400px,calc(100dvh - 344px),1050px)}
  @container offer-size (max-width:470px){
    .entry{padding:9px 7px;gap:7px;font-size:var(--font-13)}
    .hint select{width:64px;padding-inline:6px}
    .linked .entry{padding-left:16px}
    .linked:before{left:7px}
    .cost small,.skill-name small{font-size:var(--font-11)}
  }
  @container offer-size (max-width:374px){
    .entry{display:grid;grid-template-columns:auto 1fr auto auto auto;gap:4px 6px}
    .entry .skill-name{grid-column:2/-1}
    .entry .cost{grid-column:2;justify-self:start}
    .subhead button{padding-inline:7px}
  }
  @container catalog-size (max-width:360px){.catalog-search{gap:5px}.catalog-search select{max-width:105px}.catalog-search input{width:110px}}
  @container advisor-layout (max-width:1110px){
    .layout{grid-template-columns:1fr}
    .runner{grid-template-columns:1fr 1fr;column-gap:21px;align-items:center}
    .runner :global(.outfit-picker),.stats,.fields,.strategy,.unique{grid-column:1}
    .runner :global(.build-aptitudes){grid-column:2;grid-row:1 / span 4}
    .runner details{grid-column:2;grid-row:5}
    .skills,.collapsed .skills{grid-template-columns:minmax(260px,1fr) minmax(385px,1.14fr)}
    .workbench{--list-height:clamp(400px,56dvh,810px)}
  }
  @container advisor-layout (max-width:735px){
    .skills,.collapsed .skills,.runner{grid-template-columns:minmax(0,1fr)}
    .runner :global(.build-aptitudes),.runner details{grid-column:1;grid-row:auto}
    .stats{gap:5px}
    .catalog{height:clamp(310px,42dvh,500px)}
    .list{height:auto;min-height:200px;max-height:60dvh}
    .actions{gap:5px}section{padding:11px}
  }
</style>
