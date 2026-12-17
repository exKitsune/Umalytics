<script lang="ts">
  import type {Setup} from '../sandbox/model';
  import {coursePath,coursePoint,courseMap,type ReferenceData} from '../data/reference';
  import GameIcon from './GameIcon.svelte';
  import SimSymbol from './SimSymbol.svelte';
  export let setup:Setup;
  export let reference:ReferenceData;
  $: courses=Object.values(reference.courses).sort((a,b)=>a.trackName.localeCompare(b.trackName)||a.distance-b.distance);
  $: course=reference.courses[setup.courseId];
  $: mapPath=course?coursePath(course):'';
  $: start=course?coursePoint(course,0):null;
  $: finish=course?coursePoint(course,course.distance):null;
  $: thirdCorner=course?.corners.at(-2);
  $: direction=course?coursePoint(course,thirdCorner?thirdCorner.start+thirdCorner.length/2:course.distance/2,65):null;
  $: phaseMarkers=course?[
    {label:'Early to mid',short:'Mid',distance:course.distance/6},
    {label:'Mid to late',short:'Late',distance:course.distance*2/3},
  ].map(m=>({...m,point:coursePoint(course,m.distance),labelPoint:coursePoint(course,m.distance,105)})):[];
  $: horsePath=course?courseMap(course).map((p,i)=>`${i?'L':'M'}${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(' '):'';
  $: loopSeconds=course?course.distance/400+3:3;
  $: startFraction=1/loopSeconds;
  $: finishFraction=(loopSeconds-2)/loopSeconds;
  $: venues=[...new Map(courses.map(c=>[c.raceTrackId,c.trackName])).entries()];
  $: venueCourses=courses.filter(c=>c.raceTrackId===course?.raceTrackId);
  // SMIL otherwise inherits the enclosing SVG timeline when a new course is mounted.
  function startHorseAnimation(node:SVGAnimationElement){node.beginElement();}
  function changeVenue(id:number){const options=courses.filter(c=>c.raceTrackId===id);setup.courseId=(options.find(c=>c.distance===course?.distance&&c.surface===course?.surface)??options[0]).id;}
  const groups=[
    {key:'weather',label:'Weather',options:['Sunny','Cloudy','Rainy','Snowy'],colors:['#edc35d','#a9bacd','#73b4ee','#b8d9ef']},
    {key:'ground',label:'Ground',options:['Firm','Good','Soft','Heavy'],colors:['#94c979','#b4ba72','#ba9e76','#b58d80']},
    {key:'season',label:'Season',options:['Spring','Summer','Autumn','Winter','Sakura'],colors:['#e6a2c4','#8bce87','#eba567','#a3cbef','#ee8fbf']},
  ] as const;
</script>
<div class="course-row">
  <label class="course-select">Racecourse<select aria-label="Racecourse" value={course?.raceTrackId} onchange={e=>changeVenue(Number(e.currentTarget.value))}>{#each venues as [id,name]}<option value={id}>{name}</option>{/each}</select><span class="course-tags direction-tag">{course?.turn===1?'↻ Right-handed':course?.turn===2?'↺ Left-handed':'Straight course'}</span></label>
  <label>Distance<select aria-label="Course distance" bind:value={setup.courseId}>{#each [[1,'Turf'],[2,'Dirt']] as [surface,name]}{#if venueCourses.some(c=>c.surface===surface)}<optgroup label={String(name)}>{#each venueCourses.filter(c=>c.surface===surface) as c}<option value={c.id}>{c.distance.toLocaleString()} m{c.course===2?' · Inner':c.course===3?' · Outer':c.course===4?' · Outer to inner':''}</option>{/each}</optgroup>{/if}{/each}</select><span class="course-tags surface-tag" class:dirt={course?.surface===2}>{course?.surface===2?'Dirt':'Turf'}</span></label>
  <div class="course-map" class:dirt={course?.surface===2}>
    {#if course&&start&&finish&&direction}<svg viewBox="-50 -60 1100 560" role="img" aria-label={`${course.trackName} ${course.surface===2?'Dirt':'Turf'} ${course.distance} metres course map`}>
      <title>{course.name}{course.gameGeometry?'':' · schematic'}</title>
      <path d={mapPath} fill="none" stroke="var(--border)" stroke-width="40" stroke-linecap="round" stroke-linejoin="round"/>
      <path d={mapPath} fill="none" stroke="var(--surface-color)" stroke-width="25" stroke-linecap="round" stroke-linejoin="round"/>
      <g><title>{thirdCorner?'Direction at corner 3':'Race direction'}</title><path d="M-32,0 H28 M8,-20 L28,0 L8,20" transform={`translate(${direction.x} ${direction.y}) rotate(${direction.angle*180/Math.PI})`} fill="none" stroke="var(--text)" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/></g>
      <circle cx={start.x} cy={start.y} r="17" fill="var(--accent)" stroke="var(--bg)" stroke-width="7"/>
      <text x={Math.max(50,Math.min(950,start.x))} y={Math.max(42,start.y-36)} text-anchor="middle">Start</text>
      <path d={`M${finish.x-Math.sin(finish.angle)*28},${finish.y+Math.cos(finish.angle)*28} l${Math.sin(finish.angle)*56},${-Math.cos(finish.angle)*56}`} stroke="var(--text)" stroke-width="9" stroke-dasharray="7 6"/>
      <text x={Math.max(65,Math.min(935,finish.x))} y={Math.min(420,finish.y+62)} text-anchor="middle">Finish</text>
      {#each phaseMarkers as marker}
        <g class="phase-marker"><title>{marker.label} · {Math.round(marker.distance)} m</title><path d={`M${marker.point.x-Math.sin(marker.point.angle)*24},${marker.point.y+Math.cos(marker.point.angle)*24} l${Math.sin(marker.point.angle)*48},${-Math.cos(marker.point.angle)*48}`} stroke="#f4b25f" stroke-width="10"/><text x={marker.labelPoint.x} y={marker.labelPoint.y+10} text-anchor="middle">{marker.short}</text></g>
      {/each}
      {#key course.id}<g class="map-horse" aria-hidden="true"><text x="0" y="0" text-anchor="middle" dominant-baseline="central">🐎</text><animateMotion use:startHorseAnimation begin="indefinite" path={horsePath} dur={`${loopSeconds}s`} keyTimes={`0;${startFraction};${finishFraction};1`} keyPoints="0;0;1;1" calcMode="linear" repeatCount="indefinite"/></g>{/key}
    </svg>{/if}
  </div>
</div>
<div class="condition-grid">
  {#each groups as group}<fieldset><legend>{group.label}</legend><div class="options">{#each group.options as option,i}<button type="button" class:chosen={setup[group.key]===i+1} aria-pressed={setup[group.key]===i+1} aria-label={`${group.label}: ${option}`} style={`--choice:${group.colors[i]}`} onclick={()=>setup[group.key]=i+1}>{#if group.key==='ground'}<SimSymbol name="ground" size={20}/>{:else if group.key==='season'&&i===4}<SimSymbol name="blossom" size={22}/>{:else}<GameIcon name={`${group.key}-${i+1}`} size={22}/>{/if}<span>{option}</span></button>{/each}</div></fieldset>{/each}
  <fieldset><legend>Time of day</legend><div class="options time-options">{#each ['Any','Morning','Midday','Evening','Night'] as name,i}<button type="button" class:chosen={setup.time===i} aria-pressed={setup.time===i} aria-label={`Time: ${name}`} style={`--choice:${['#9ca7bb','#e7b77b','#edc35d','#d6a1c4','#a8a4e9'][i]}`} onclick={()=>setup.time=i}><SimSymbol name={['clock','dawn','sun','dusk','night'][i]} size={20}/><span>{name}</span></button>{/each}</div></fieldset>
</div>
<div class="grade-row"><SimSymbol name="trophy" size={20}/><span>Race grade</span><div role="group" aria-label="Race grade">{#each [[100,'G1'],[200,'G2'],[300,'G3'],[400,'Open'],[0,'Any']] as [value,label]}<button class:chosen={setup.grade===value} aria-pressed={setup.grade===value} onclick={()=>setup.grade=Number(value)}>{label}</button>{/each}</div></div>
<style>
  .course-row{display:grid;grid-template-columns:minmax(180px,1fr) minmax(180px,1fr) minmax(240px,1.35fr);gap:18px;align-items:center;padding:18px;border:1px solid var(--border);border-radius:10px;background:linear-gradient(120deg,color-mix(in srgb,var(--accent) 7%,var(--bg)),var(--bg))}.course-map{--surface-color:#81b86c;min-width:0;max-width:400px;justify-self:center;width:100%}.course-map.dirt{--surface-color:#cb9c6a}.course-map svg{display:block;width:100%;height:155px}.course-map text{font-size:34px;font-weight:650;fill:var(--text);paint-order:stroke;stroke:var(--bg);stroke-width:7px}.course-map .phase-marker text{fill:#f4b25f;font-size:40px}.course-map .map-horse text{font-size:62px;stroke:none;font-weight:400}@media(prefers-reduced-motion:reduce){.map-horse{display:none}}.course-tags{margin-top:8px;display:flex;align-items:center;width:fit-content;padding:6px 10px;border:1px solid var(--border);border-radius:6px;font-size:13px;font-weight:650}.direction-tag{color:var(--text);background:var(--panel)}.surface-tag{color:#a1d58d;background:#81b86c18;border-color:#81b86c60}.surface-tag.dirt{color:#e2b685;background:#cb9c6a18;border-color:#cb9c6a60}label{display:grid;gap:8px;font-size:12px;color:var(--muted)}select{min-width:0;width:100%;padding:10px;border:1px solid var(--border);border-radius:6px;background:var(--bg);color:var(--text);font:inherit}.condition-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 20px}fieldset{border:0;padding:0;margin:0;min-width:0}legend{font-size:12px;color:var(--muted);margin-bottom:6px}.options{display:flex;gap:4px}.options button{flex:1;min-width:0;display:flex;flex-direction:row;align-items:center;justify-content:center;gap:5px;min-height:36px;background:var(--bg);border:1px solid var(--border);border-radius:6px;color:var(--choice);padding:5px}.options button span{font-size:10px;color:var(--muted);white-space:normal}.options button.chosen{background:color-mix(in srgb,var(--choice) 12%,var(--bg));border-color:var(--choice);box-shadow:inset 0 -2px var(--choice)}.options button.chosen span{color:var(--text)}.options button:hover{border-color:var(--choice)}.grade-row{display:flex;align-items:center;gap:12px;font-size:12px;color:#dec07a}.grade-row>span{color:var(--muted)}.grade-row>div{display:flex;gap:6px}.grade-row button{padding:6px 16px;background:var(--bg)}.grade-row button.chosen{color:#f0d387;border-color:#ba9855;background:#ba98551a}@media(max-width:1023px){.course-row{grid-template-columns:repeat(2,minmax(0,1fr))}.course-map{grid-column:1/-1;max-width:320px}.condition-grid{grid-template-columns:1fr}.grade-row{flex-wrap:wrap}}
</style>
