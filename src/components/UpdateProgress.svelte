<script lang="ts">
  import type { UpdateStatus } from '../api';
  export let status:UpdateStatus;

  function mb(bytes:number) {
    return (bytes / 1_000_000).toFixed(1);
  }
  function eta(seconds:number) {
    if (seconds < 1) return 'Almost done';
    const rounded = Math.ceil(seconds);
    if (rounded < 60) return rounded + 's left';
    const minutes = Math.floor(rounded / 60);
    return minutes + 'm ' + String(rounded % 60).padStart(2,'0') + 's left';
  }

  $: total = status.downloadTotal ?? 0;
  $: received = status.downloadBytes ?? 0;
  $: speed = status.downloadBytesPerSecond ?? 0;
  $: planning = status.downloadStage === 'planning';
  $: verifying = status.downloadStage === 'verifying';
  $: retrying = status.downloadStage === 'retrying';
  $: percent = total && !planning ? Math.min(100, Math.floor(received / total * 100)) : undefined;
  $: label = planning ? 'Checking local files' : verifying ? 'Verifying update'
    : retrying ? 'Reconnecting…' : status.downloadResumed ? 'Resuming update' : 'Downloading update';
  $: reuse = status.downloadReused ?? 0;
  $: saved = status.downloadResumed ?? 0;
</script>

<div class="transfer">
  <div class="row">
    <strong role="status">{label}</strong>
    {#if percent !== undefined}<b>{percent}%</b>{/if}
  </div>
  <progress aria-label="Update download" value={percent} max="100"></progress>
  {#if !planning && total}
    <div class="row">
      <span>{mb(received)} / {mb(total)} MB</span>
      {#if speed > 0}<span>{(speed * 8 / 1_000_000).toFixed(1)} Mbps</span>{/if}
    </div>
  {/if}
  {#if !planning}
    <div class="row">
      {#if reuse || saved}
        <span title={'Installed files ' + mb(reuse) + ' MB · Previous download ' + mb(saved) + ' MB'}>
          {#if reuse}{mb(reuse)} MB reused{:else}{mb(saved)} MB resumed{/if}
        </span>
      {/if}
      {#if speed > 0 && received < total}<span class="eta">{eta((total-received)/speed)}</span>{/if}
    </div>
  {/if}
</div>

<style>
  .transfer{font-variant-numeric:tabular-nums;display:grid;gap:5px;min-width:0}
  .row{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:2px 8px;font-size:var(--font-10);line-height:1.35;color:var(--muted)}
  .row:empty{display:none}
  strong,b{font-size:var(--font-12);font-weight:600;color:var(--accent-text,var(--accent))}
  .eta{margin-left:auto}
  progress{width:100%;height:6px;margin:2px 0;border:0;border-radius:6px;overflow:hidden;accent-color:var(--accent)}
  progress::-webkit-progress-bar{background:color-mix(in srgb,var(--muted) 20%,transparent)}
  progress::-webkit-progress-value{background:var(--accent);border-radius:6px;transition:width .3s}
</style>
