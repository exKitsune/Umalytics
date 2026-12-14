<script lang="ts">
  import type {Race,Runner} from '../data/types';
  import {runnerName,type ReferenceData} from '../data/reference';
  import {rankSamples} from '../view-model';
  import {finishPlace} from '../data/race-teams';
  export let race:Race;
  export let reference:ReferenceData|null;
  export let selected:string;
  export let title:string;
  export let time:number;
  export let seek:(t:number)=>void;
  function splits(value:Race,runner:Runner|undefined){
    if(!runner||!value.distance)return [];
    const id=runner.id, length=value.distance;
    const points=[];
    let index=0;
    for(const at of [length/6,length/2,length*2/3,length-200]){
      while(index<value.frames.length){
        const frame=value.frames[index++];
        const sample=frame.runners.find(s=>s.runnerId===id);
        if(sample?.distance==null||sample.distance<at)continue;
        if(frame.runners.every(s=>s.distance!==null)){
          const behind=Math.max(...frame.runners.map(s=>s.distance!))-sample.distance;
          points.push({t:frame.time,rank:rankSamples(value,frame.runners,frame.time).get(id)!,at:Math.round(at)+' m',note:behind<.05?'Leading':'−'+behind.toFixed(1)+' m'});
        }
        break;
      }
    }
    if(runner.finishOrder!=null&&runner.finishTimeRaw!=null)points.push({t:runner.finishTimeRaw,rank:runner.finishOrder,at:'Finish',note:runner.finishTimeRaw.toFixed(2)+' s'});
    return points;
  }
  $: runner=race.runners.find(r=>r.id===selected);
  $: points=splits(race,runner);
  $: active=points.filter(p=>p.t<=time).length-1;
  $: height=(rank:number)=>4+32*(rank-1)/Math.max(1,race.runners.length-1);
</script>
<section class="splits">
  <header><strong>{title||'Career race'}</strong>{#if runner}<span>{runnerName(reference,runner)}</span>{/if}</header>
  {#if points.length}
    <div class="chart">
      <svg viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden="true">
        <polyline points={points.map((p,i)=>`${100*(i+.5)/points.length},${height(p.rank)}`).join(' ')} stroke="var(--accent)" stroke-width="2" vector-effect="non-scaling-stroke" fill="none"/>
      </svg>
      {#each points as p,i}
        <button class:active={active===i} onclick={()=>seek(p.t)} title={`Jump to ${p.t.toFixed(2)} s · ${p.at==='Finish'?'Recorded result':'First recorded sample after marker'}`}>
          <span>{p.at}</span><i style:top={height(p.rank)+16+'px'}></i><b>{finishPlace(p.rank)}</b><small>{p.note}</small>
        </button>
      {/each}
    </div>
  {:else}<small>No recorded splits</small>{/if}
</section>
<style>
  .splits{width:100%;min-width:0;background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:10px 12px;overflow:auto;align-self:center}
  header{display:flex;justify-content:space-between;gap:8px;font-size:var(--font-12);margin-bottom:6px}
  header span{color:var(--accent-text)}
  .chart{display:flex;position:relative;min-width:302px}
  svg{position:absolute;pointer-events:none;top:16px;left:0;width:100%;height:40px}
  button{position:relative;flex:1;display:grid;background:transparent;border:0;padding:0 2px;gap:0;min-width:0;justify-items:center}
  button.active,button:hover{background:color-mix(in srgb,var(--accent) 9%,transparent)}
  button span,small{font-weight:400;font-size:var(--font-10);color:var(--muted);line-height:16px}
  b{margin-top:42px}
  button i{position:absolute;left:50%;width:8px;height:8px;transform:translate(-50%,-50%);background:var(--accent);border:1px solid var(--panel);border-radius:50%}
</style>
