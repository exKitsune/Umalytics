<script lang="ts">
  import type {ReferenceData} from '../data/reference';
  import {skillIconKey} from '../data/game-icons';
  import {tier} from '../data/advisor-custom';
  import {alternatives,type ShopReview,type ReviewOffer} from '../ocr/selection';
  import GameIcon from './GameIcon.svelte';

  export let reference:ReferenceData;
  export let review:ShopReview;
  export let issues:Map<ReviewOffer,string>;
  export let previous:number;
  export let selected:number;
  export let fast:boolean;
  const hints=[0,1,2,3,4,5];
  function pick(row:ReviewOffer,id:number){
    row.id=id;row.query=undefined;review=review;
  }
  $: included=review.rows.filter(r=>r.include);
  $: duplicate=included.some((r,i)=>r.id&&included.slice(0,i).some(s=>s.id===r.id));
  $: inconsistent=included.some((r,i)=>r.id&&included.slice(0,i).some(s=>s.id&&
    tier(s.id).group===tier(r.id!).group&&tier(s.id).rarity===tier(r.id!).rarity&&s.hint!==r.hint));
</script>

<section aria-label="Skill selection review" class="shop">
  <div class="summary">
    <h3>Available to buy <span>{included.length}</span></h3>
    <label class="fast"><input type="checkbox" bind:checked={fast}/>Fast Learner</label>
    <label>Remaining SP<input class="sp" type="number" min="0" max="99999" step="1" aria-label="Remaining SP"
      placeholder={review.totals.length>1?'Choose':String(previous)} bind:value={review.points}/></label>
  </div>
  {#if review.totals.length>1}
    <div class="notice">Different SP totals
      {#each review.totals as total}<button class:active={total===review.points} onclick={()=>review.points=total}>{total}</button>{/each}
    </div>
  {:else if review.points==null}
    <div class="notice">SP unreadable. Keeping {previous} SP unless you enter a balance.</div>
  {/if}
  {#if duplicate}<div class="notice">Keep one copy of a repeated offer.</div>{/if}
  {#if inconsistent}<div class="notice">Give the ○ and ◎ tiers the same hint level.</div>{/if}
  {#each review.rows as r,i}
    {@const label=r.id?reference.metadata.skills[r.id]?.name:r.text||'Row '+(i+1)}
    {@const needsName=!r.id||r.query!==undefined}
    {@const issue=issues.get(r)}
    <div class="row" class:muted={!r.include}>
      <input type="checkbox" aria-label={'Include offer '+label} bind:checked={r.include}/>
      {#if r.id}<GameIcon name={skillIconKey(reference,r.id)} size={30}/>{:else}<span class="blank">?</span>{/if}
      <div class="identity">
        <button class="name" class:gold={r.id&&tier(r.id).rarity===2}
          title="Correct skill" aria-label={'Correct '+label} onclick={()=>r.query=r.query===undefined?r.text:undefined}>
          {label}<svg width="12" height="12" viewBox="0 0 16 16" aria-hidden="true"><path d="m2 11 9-9 3 3-9 9H2z" stroke="currentColor" stroke-width="1.4" fill="none"/></svg>
        </button>
        <div class="origin">
          {#each r.sources as image}<button class:active={selected===image} onclick={()=>selected=image}>Image {image+1}</button>{/each}
          {#if r.include&&issue}<span class="warning">{issue}</span>{/if}
        </div>
      </div>
      {#if r.price!=null&&!issue}<span class="price">{r.price} SP</span>{:else}<span></span>{/if}
      <label>Hint<select aria-label={'Imported hint for '+label} disabled={!r.include} class:unknown={r.hint==null} bind:value={r.hint}>
        {#if r.hint==null}<option value={undefined}>?</option>{/if}
        {#each hints as hint}<option value={hint}>{hint}</option>{/each}
      </select></label>
      {#if r.include&&needsName}
        <div class="correct">
          <input type="search" placeholder="Find the skill" aria-label={'Match offer '+(i+1)} value={r.query??r.text}
            oninput={e=>r.query=e.currentTarget.value}/>
          <div>{#each r.query!==undefined||!r.choices.length?alternatives(r.query??r.text,reference):r.choices as c}
            <button onclick={()=>pick(r,c.id)}>{c.name}</button>
          {/each}
          <button onclick={()=>r.include=false}>Skip</button></div>
        </div>
      {/if}
    </div>
  {/each}
</section>

<style>
  .shop{margin-top:16px;font-size:var(--font-13);font-variant-numeric:tabular-nums}
  .summary,label,.notice,.origin,.correct div{display:flex;align-items:center;gap:7px}
  .summary,.notice,.origin,.correct div{flex-wrap:wrap}
  .summary{gap:14px;padding:12px 0}
  h3{font-size:var(--font-16);margin:0 auto 0 0}
  h3 span{color:var(--accent-text);margin-left:4px}
  label{font-size:var(--font-12);color:var(--muted)}
  input,select{background:var(--bg);border:1px solid var(--border);color:var(--text);border-radius:7px;padding:7px;font:inherit}
  .sp{width:6.4em;font-size:var(--font-15);font-weight:650}
  input[type=checkbox]{width:16px;height:16px;accent-color:var(--accent);cursor:pointer}
  .row{display:grid;align-items:center;grid-template-columns:18px 30px 1fr auto auto;gap:11px;padding:12px 4px;border-top:1px solid var(--border)}
  .identity{min-width:0}
  .name,.origin button{border:0;padding:0;white-space:normal;background:transparent;text-align:left}
  .name{font-weight:650;gap:7px}
  .name svg{color:var(--muted)}
  .origin,.origin button{font-size:var(--font-11);color:var(--muted);margin-top:2px}
  .active,.origin .active,.name:hover,.origin button:hover{color:var(--accent-text)}
  .correct{grid-column:2/-1;display:grid;gap:6px}
  .correct button,.notice button{font-size:var(--font-12);padding:5px 8px}
  .price{color:var(--muted);white-space:nowrap}
  .gold,.notice,.warning,.unknown,.blank{color:var(--warning,#db9f36)}
  .notice{padding-bottom:10px}
  .muted .identity,.muted .price{opacity:.55}
  select{min-width:52px}
  @media(max-width:850px){.row{gap:6px}.price{display:none}.row label{grid-column:5}}
</style>
