<script lang="ts">
  import {dismissDialog} from '../ui/dismiss-dialog';
  import type {ReferenceData} from '../data/reference';
  import {getSkillReference,skillName} from '../data/reference';
  import {effectText,effectRecipient,carnivalOnly,definitionDurationText,cooldownText} from '../data/skill-details';
  import type {Runner} from '../data/types';
  import {skillCost} from '../data/skill-cost';
  import {skillIconKey} from '../data/game-icons';
  import GameIcon from './GameIcon.svelte';
  import ConditionRules from './ConditionRules.svelte';
  export let skillId:number,reference:ReferenceData,runner:Runner|null=null,distance:number,fieldSize:number|undefined;
  export let onClose:()=>void;
  export let analysis:import('svelte').Snippet|undefined=undefined;
  export let purchase:string|undefined=undefined;
  $: skill=getSkillReference(reference,skillId);
  let code=true;
  function open(node:HTMLDialogElement){node.showModal();return {destroy:()=>node.close()};}
</script>
<dialog use:dismissDialog use:open onclose={onClose} aria-label={`${skillName(reference,skillId)} definition`}>
  <header><GameIcon name={skillIconKey(reference,skillId)} size={30}/><h3>{skillName(reference,skillId)}</h3><button aria-label="Close skill definition" onclick={onClose}>×</button></header>
  {#if skill}
    {#if skill.dataRegion==='JP'}<span class="origin">JP fallback</span>{/if}
    {#if carnivalOnly(skill)}
      <p>The bonus applies only in Racing Carnival. The simulator still counts this as a learned skill.</p>
    {:else}
    <p>{skill.description??''}</p><div class="facts"><span>{skill.activateLot===0?'Guaranteed when eligible':skill.activateLot===1?'Wit check required':'Activation rule unavailable'}</span>{#if purchase}<b>{purchase}</b>{:else if (skillCost(skillId).cost??0)>0}<b>{skillCost(skillId).cost} base SP</b>{/if}</div>
    {@render analysis?.()}
    {#each skill.branches as branch,i}
      {@const targeted=branch.effects.some(e=>(e.targetType??1)!==1)}
      <section>{#if skill.branches.length>1}<h4>Variant {i+1}</h4>{/if}
      <ul class:targeted>
        {#each branch.effects as effect}
          <li>{#if targeted}<span>{effectRecipient(effect,reference)}</span>{/if}<b>{effectText(effect,runner,skillId)}</b></li>
        {/each}
      </ul>
      <div class="facts"><span>Duration</span><b>{definitionDurationText(branch,distance)}</b></div>
    <div class="facts cooldown"><span title="Time after the effect ends before another activation is possible.">Cooldown</span><b>{cooldownText(branch,distance)}</b></div>
    {#if branch.precondition}<h4>First</h4><ConditionRules expression={branch.precondition} {reference} {fieldSize} showCode={code}/><h4>Then</h4>{:else}<h4>Conditions</h4>{/if}<ConditionRules expression={branch.condition} {reference} {fieldSize} showCode={code}/></section>{/each}
    {/if}
    <footer>{#if !carnivalOnly(skill)}<label><input type="checkbox" bind:checked={code}/>Condition code</label>{/if}<a href={`https://gametora.com/\u0075mamusume/skill-condition-viewer?skill=${skillId}`} target="_blank" rel="noreferrer">GameTora ↗</a></footer>
  {:else}<p>Definition unavailable.</p>{/if}
</dialog>
<style>
  .cooldown{margin-top:8px}
  .origin{display:inline-block;color:var(--muted);font-size:12px;margin-top:8px}
  li b{font-weight:500}
  ul.targeted{padding:0;list-style:none}
  .targeted li{display:flex;align-items:baseline;justify-content:space-between;gap:2px 12px;flex-wrap:wrap;padding:3px 0}
  .targeted span{color:var(--muted);font-size:12px}
  .targeted b{font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
  dialog{width:min(520px,calc(100vw - 30px));max-height:80dvh;overflow:auto;padding:20px;border:1px solid var(--border);border-radius:12px;background:var(--panel);color:var(--text);box-shadow:var(--shadow);font-size:13px}dialog::backdrop{background:#0007}header{display:flex;align-items:center;gap:10px}h3{font-size:17px;margin:0;flex:1}header button{border:0;background:none;font-size:24px;padding:0 5px}p{color:var(--muted);line-height:1.5}section{border-top:1px solid var(--border);padding:12px 0}.facts,footer{display:flex;align-items:center;justify-content:space-between;gap:12px;font-size:12px}.facts span{color:var(--muted)}.facts b{text-align:right}.facts{flex-wrap:wrap}ul{padding-left:18px;line-height:1.6;margin:0 0 10px}h4{margin:12px 0 6px;font-size:12px}footer{border-top:1px solid var(--border);padding-top:12px}label{display:flex;align-items:center;gap:6px;color:var(--muted)}
</style>
