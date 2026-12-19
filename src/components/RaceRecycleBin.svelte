<script lang="ts">
  import {onMount} from 'svelte';
  import BinRetention from './BinRetention.svelte';
  import LibraryDialog from './LibraryDialog.svelte';
  import LibraryIcon from './LibraryIcon.svelte';
  import {captureFacet,facetInfo,type LibraryEntry} from '../library';
  import {courseCaption} from '../race-display';
  import {formatRaceTime} from '../data/race-time';
  import {discardRace,readBin,type BinDays,type DeletedRace,type Session} from '../recycle-bin';
  import type {ReferenceData} from '../data/reference';
  import type {RaceTags} from '../library-filters';

  export let session:Session;
  export let days:BinDays;
  export let saveDays:(days:BinDays)=>Promise<void>;
  export let reference:ReferenceData|null;
  export let tags:RaceTags;
  export let onRestore:(token:string)=>Promise<void>;
  export let onDiscard:(token?:string)=>void;
  export let onClose:()=>void;
  let items:DeletedRace[]=[];
  let revision='',query='',failure='',status='';
  let unreadable=0;
  let busy=false,loading=true,confirming='';
  const category=(entry:LibraryEntry)=>facetInfo(captureFacet(entry));
  const raced=(entry:LibraryEntry)=>formatRaceTime(entry.racedAt??entry.receivedAt);
  function caption(entry:LibraryEntry,refs:ReferenceData|null){
    const course=courseCaption(entry,refs);
    return course==='Course unknown'?entry.title:course;
  }
  $: matches=items.filter(({entry})=>{
    const facet=category(entry);
    return [caption(entry,reference),entry.title,facet.label,facet.short,raced(entry),...(tags[entry.id]??[])]
      .join(' ').toLowerCase().includes(query.trim().toLowerCase());
  });
  async function refresh(){
    try{
      const snapshot=await readBin(session);
      items=snapshot.items;
      unreadable=snapshot.unreadable??0;
      revision=snapshot.revision;
    }catch(e){failure=String(e);}
    finally{loading=false;}
  }
  async function changeDays(value:BinDays){
    busy=true;confirming='';failure='';status='';
    try{
      await saveDays(value);
      await refresh();
    }finally{busy=false;}
  }
  onMount(()=>{
    void refresh();
    const timer=setInterval(()=>{if(!busy&&!confirming&&days===30)void refresh();},60*60*1000);
    return ()=>clearInterval(timer);
  });
  async function apply(action:'restore'|'purge'|'empty',key=''){
    if(busy)return;
    busy=true;failure='';status='';confirming='';
    try{
      if(action==='restore'){
        await onRestore(key);
        status='Race restored.';
      }else{
        await discardRace(action==='empty'?{revision}:{token:key},session);
        onDiscard(key||undefined);
        status=action==='empty'?'Recycle Bin emptied.':'Race permanently deleted.';
      }
      items=items.filter(item=>action!=='empty'&&item.token!==key);
    }catch(e){failure=String(e);}
    finally{await refresh();busy=false;}
  }
</script>

<LibraryDialog title="Recycle Bin" wide onClose={()=>{if(!busy)onClose();}}>
  <div class="bin-policy">
    <BinRetention {days} save={changeDays} disabled={busy||loading||!!confirming}/>
  </div>
  {#if failure}<p class="bin-error" role="alert">{failure}</p>{/if}
  {#if unreadable}<p class="bin-error" role="alert">Could not read {unreadable} {unreadable===1?'race':'races'}. The files are still on disk.</p>{/if}
  {#if loading}
    <p class="placeholder" role="status">Loading races…</p>
  {:else if !items.length}
    {#if !failure&&!unreadable}
      <div class="placeholder">
        <LibraryIcon name="trash" size={30}/>
        <strong>Recycle Bin is empty</strong>
      </div>
    {/if}
  {:else}
    <div class="tools">
      <input type="search" placeholder="Search deleted races…" aria-label="Search deleted races"
        bind:value={query} oninput={()=>confirming=''} disabled={busy}/>
      <span>{matches.length}{query.trim()?' / '+items.length:''} {items.length===1?'race':'races'}</span>
    </div>
    <div class="bin-list">
      {#each matches as item (item.token)}
        {@const entry=item.entry}
        {@const facet=category(entry)}
        <div class="bin-row" role="group" aria-label={caption(entry,reference)+' '+raced(entry)}>
          <div class="identity">
            <div class="heading"><span class="kind" style:color={facet.color}>{facet.short}</span>
              <strong>{caption(entry,reference)}</strong></div>
            <span>{raced(entry)}</span>
            {#if tags[entry.id]?.length}<span class="tags">{tags[entry.id].join(' · ')}</span>{/if}
            <small>Deleted {formatRaceTime(item.deletedAt)}</small>
          </div>
          {#if confirming===item.token}
            <div class="confirm">
              <strong>Permanently delete this race?</strong>
              <div class="actions"><button onclick={()=>confirming=''}>Cancel</button>
                <button class="danger" onclick={()=>apply('purge',item.token)}>Delete forever</button></div>
            </div>
          {:else}
            <div class="actions">
              <button class="restore" disabled={busy} onclick={()=>apply('restore',item.token)}>
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M4 4v6h6M4 10a8 8 0 1 1 1 7"/></svg>
                Restore
              </button>
              <button class="discard" title="Delete permanently" aria-label="Delete permanently" disabled={busy} onclick={()=>confirming=item.token}><LibraryIcon name="trash" size={16}/></button>
            </div>
          {/if}
        </div>
      {:else}<p class="placeholder">No matching races.</p>{/each}
    </div>
  {/if}
  <div class="bin-footer">
    {#if confirming==='empty'}
      <strong>Delete all {items.length} {items.length===1?'race':'races'} forever?</strong>
      <div class="actions"><button onclick={()=>confirming=''}>Cancel</button>
        <button class="danger" onclick={()=>apply('empty')}>Delete all forever</button></div>
    {:else}
      <span role="status">{status}</span>
      {#if items.length&&!query.trim()&&!unreadable}<button class="discard" disabled={busy||!!failure} onclick={()=>confirming='empty'}>Empty Recycle Bin…</button>{/if}
    {/if}
  </div>
</LibraryDialog>

<style>
  .bin-policy{margin-bottom:14px}
  .tools,.bin-row,.heading,.actions,.bin-footer{display:flex;align-items:center;gap:10px}
  .tools,.bin-row,.bin-footer{justify-content:space-between}
  .tools,.identity,.bin-footer,.confirm,.placeholder{font-size:var(--font-12);line-height:1.5}
  .tools,.identity,.placeholder{color:var(--muted)}
  .tools{margin-bottom:12px}
  .tools input{flex:1;min-width:0}
  .bin-list{max-height:clamp(160px,55vh,580px);overflow-y:auto;border-block:1px solid var(--border);overscroll-behavior:contain}
  .bin-row{padding:14px 6px 14px 1px;flex-wrap:wrap}
  .bin-row+.bin-row{border-top:1px solid var(--border)}
  .identity{min-width:0;display:grid;gap:2px;overflow-wrap:anywhere}
  .heading{line-height:1.35;margin-bottom:3px;font-size:var(--font-14);color:var(--text)}
  .kind{font-size:var(--font-10);font-weight:750;letter-spacing:.06em;text-transform:uppercase;background:var(--panel-raised);padding:3px 7px;border-radius:5px;white-space:nowrap}
  small{font-size:var(--font-11)}
  .actions{gap:7px;flex-shrink:0}
  .actions button,.bin-footer button{font-size:var(--font-12);min-height:32px;padding:6px 10px}
  .restore{background:var(--accent-soft);border-color:transparent;color:var(--accent);font-weight:650}
  .restore:hover{border-color:var(--accent)}
  .discard{color:var(--muted);border:1px solid transparent;background:transparent}
  .discard:hover,.bin-error{color:#e37970}
  .confirm{display:grid;gap:6px;justify-items:end}
  .bin-footer{margin-top:12px;flex-wrap:wrap}
  .bin-footer:empty{display:none}
  .bin-footer span,.tags{color:var(--accent)}
  .placeholder{padding:38px 16px;display:grid;justify-items:center;gap:8px;text-align:center}
  .placeholder strong{font-size:var(--font-15);color:var(--text)}
</style>
