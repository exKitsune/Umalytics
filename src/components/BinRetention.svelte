<script lang="ts">
  import type {BinDays} from '../recycle-bin';
  export let days:BinDays;
  export let save:(value:BinDays)=>Promise<void>;
  export let disabled=false;
  let confirming=false,saving=false,failure='';
  async function change(value:BinDays){
    saving=true;failure='';
    try{await save(value);}
    catch(e){failure=String(e);}
    finally{saving=false;confirming=false;}
  }
  function choose(select:HTMLSelectElement){
    const enable=select.value==='30';
    select.value=String(days);
    failure='';
    if(enable)confirming=true;
    else void change(0);
  }
</script>

<div class="retention">
  <label>
    <span>Auto-delete races in the Recycle Bin</span>
    <select value={String(days)} disabled={disabled||saving||confirming} onchange={e=>choose(e.currentTarget)}>
      <option value="0">Never</option>
      <option value="30">After 30 days</option>
    </select>
  </label>
  {#if confirming}
    <div class="warning">
      <span>Races already in the bin for 30 days or more will be permanently deleted now.</span>
      <div>
        <button disabled={saving} onclick={()=>confirming=false}>Cancel</button>
        <button class="danger" disabled={disabled||saving} onclick={()=>change(30)}>Enable auto-delete</button>
      </div>
    </div>
  {/if}
  {#if failure}<span role="alert">{failure}</span>{/if}
</div>

<style>
  .retention{display:grid;gap:8px;font-size:var(--font-12);line-height:1.5}
  label,.warning,.warning>div{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
  label,.warning{justify-content:space-between}
  select,button{font-size:var(--font-12);padding:6px 10px;min-height:32px}
  select{width:auto;min-width:138px}
  .warning{padding:10px 12px;border-radius:7px;background:var(--panel-raised)}
  .warning>div{margin-left:auto}
  [role=alert]{color:#e37970}
</style>
