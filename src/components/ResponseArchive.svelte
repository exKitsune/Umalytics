<script lang="ts">
  import {onMount} from 'svelte';
  import {api,type CollectionSettings} from '../api';
  export let token:string;
  export let settings:CollectionSettings;
  export let update:(patch:Partial<CollectionSettings>)=>Promise<void>;
  type Snapshot={count:number;bytes:number;simulator:number;analysis:number;opponents:number;missing?:number;revision?:string};
  let info:Snapshot|undefined,busy=false,message='',confirming=false;
  const mb=(n:number)=>(n/1048576).toFixed(1)+' MiB';
  async function scan(quick=false){
    busy=true;confirming=false;
    try{info=await api<Snapshot>('response-archive',{action:'scan',quick},token)}
    catch(e){message=String(e)}finally{busy=false}
  }
  async function apply(action:'recover'|'clear'){
    busy=true;message='';
    try{
      const row=await api<{affected:number}>('response-archive',{action,revision:info?.revision,confirm:action},token);
      message=action==='recover'?`Added ${row.affected} races.`:`Removed ${row.affected} response files.`;
      await scan(true);
    }catch(e){info=undefined;message=String(e)}finally{busy=false;confirming=false}
  }
  onMount(()=>{void scan(true)});
</script>
<section>
  <h3>Response archive</h3>
  <label>Keep new responses
    <select disabled={busy} value={settings.responseArchive??'shops'} onchange={e=>update({responseArchive:e.currentTarget.value as CollectionSettings['responseArchive']})}>
      <option value="off">Off</option><option value="shops">Final skill selection</option><option value="full">Full responses</option>
    </select>
  </label>
  <label><input type="checkbox" checked={settings.autoAdvisor!==false} disabled={busy||settings.responseArchive==='off'} onchange={e=>update({autoAdvisor:e.currentTarget.checked})}/> Open Advisor at final skill selection</label>
  <p>{settings.responseArchive==='full'?'Full responses may include personal game data and grow without a limit.':settings.responseArchive==='off'?'New checkouts will be unavailable in Advisor.':'Keeps the final skill offers and build for Advisor.'} Race filters and the veteran roster are separate.</p>
  {#if info}
    <div class="sizes">{#each [['Responses · '+info.count.toLocaleString(),info.bytes],['Analysis database',info.analysis],['Simulator database',info.simulator],['Opponent trios',info.opponents]] as [title,bytes]}<div>{title}<strong>{mb(+bytes)}</strong></div>{/each}</div>
  {/if}
  {#if info?.revision}
    <p>{info.missing} Grandmasters races missing from the library</p>
    {#if confirming}
      <p class="warn">Permanently delete {info.count} response files, including shop history and any unrecovered races? Saved races, route logs and veterans stay on disk.</p>
      <button disabled={busy} onclick={()=>confirming=false}>Cancel</button>
      <button disabled={busy} onclick={()=>apply('clear')}>Delete response files</button>
    {:else}
      {#if info.missing}<button disabled={busy} onclick={()=>apply('recover')}>Recover {info.missing} races</button>{/if}
      <button disabled={busy||!info.count} onclick={()=>confirming=true}>Clear responses…</button>
    {/if}
  {:else}<button disabled={busy} onclick={()=>{message='';void scan()}}>Scan for archived races</button>{/if}
  {#if message||busy}<p role="status">{busy?'Reading archive…':message}</p>{/if}
</section>
<style>
  section{padding:18px 0;border-bottom:1px solid var(--border)}
  h3{font-size:var(--font-13);margin:0}
  p{color:var(--muted);font-size:var(--font-11);line-height:1.5}
  label,.sizes div{display:flex;align-items:center;justify-content:space-between;font-size:var(--font-12);gap:8px}
  label{margin:10px 0}
  .sizes{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:8px 20px;padding:12px;margin:12px 0;background:var(--panel-raised);border-radius:6px}
  strong{font-variant-numeric:tabular-nums}
  .warn{color:var(--text)}
</style>
