import {firstSampleAt} from './motion-sample-index';
import type { Race, RunnerSample } from './types';
// Discrete landmarks shared by the spurt, traffic and corner calculations.
// Only the dense, slot-validated simulator timeline has this index.
function landmarks(count:number){
  return {late:count,firstZero:count,firstBlock:count,hpKnown:true,blockKnown:true,progressValid:true,monotone:true,lastDistance:-Infinity};
}
export function simulationLandmarks(race:Race,id:string){return cache.get(race)?.get(id)?.landmarks;}
interface Path {
  landmarks?:ReturnType<typeof landmarks>;
  rows:{time:number;sample:RunnerSample}[];
  lastFrame?:number;
  frameIndex?:Map<number,number>;
  samples:Map<number,RunnerSample>;
}
const cache=new WeakMap<Race,Map<string,Path>>();
/** A GlobalSim frame contains the entire field in the same slot order.
 * Share one exact-time index across runners. Sparse recordings still go
 * through pathFor, including duplicate and missing-runner handling. */
export type SampleRows=Path['rows'][];
export function indexSimulationFrames(race:Race,scratch?:SampleRows){
  if(cache.has(race))return;
  const ids=new Map<string,Path>(),frameIndex=new Map<number,number>();
  const field=race.runners,frames=race.frames,paths:Path[]=[];
  const late=(race.distance??Infinity)*2/3;
  for(let slot=0;slot<field.length;slot++){
    const rows=scratch?(scratch[slot]??=[]):[],path={rows,frameIndex,landmarks:landmarks(frames.length),samples:new Map<number,RunnerSample>()};
    paths.push(path);ids.set(field[slot].id,path);
  }
  if(ids.size!==field.length)return;
  for(let i=0;i<frames.length;i++){
    const frame=frames[i];
    if(frame.runners.length!==field.length)return;
    frameIndex.set(frame.time,i);
    for(let slot=0;slot<field.length;slot++){
      const sample=frame.runners[slot],rows=paths[slot].rows;
      if(sample.runnerId!==field[slot].id)return;
      const marks=paths[slot].landmarks!,d=sample.distance;
      if(sample.hp==null)marks.hpKnown=false;
      else if(sample.hp<=0&&i<marks.firstZero)marks.firstZero=i;
      if(sample.blockFrontRunnerIndex==null)marks.blockKnown=false;
      else if(sample.blockFrontRunnerIndex>=0&&i<marks.firstBlock)marks.firstBlock=i;
      // Crossings include samples after finish. The scan may only be
      // replaced when the entire runner history has continuous progress.
      if(d==null||!Number.isFinite(d)||d<marks.lastDistance)marks.monotone=false;
      if(d!=null){
        if(frame.time<=(field[slot].finishTimeRaw??Infinity)&&(!Number.isFinite(d)||d<marks.lastDistance))marks.progressValid=false;
        if(d>=late&&i<marks.late&&i>0&&(rows[i-1].sample.distance??Infinity)<late)marks.late=i;
        marks.lastDistance=d;
      }
      const row=rows[i];
      if(row){row.time=frame.time;row.sample=sample;}
      else rows[i]={time:frame.time,sample};
    }
  }
  for(const path of paths)path.rows.length=frames.length;
  cache.set(race,ids);
}
export function releaseSimulationFrames(race:Race){cache.delete(race);}
function pathFor(race:Race,id:string){
  let ids=cache.get(race);
  if(!ids){
    ids=new Map();cache.set(race,ids);
    // One pass through the field. A partial frame may omit a runner.
    for(const [index,frame] of race.frames.entries()){
      for(const sample of frame.runners){
        let path=ids.get(sample.runnerId);
        if(!path){path={rows:[],samples:new Map()};ids.set(sample.runnerId,path);}
        if(path.lastFrame===index)continue;
        path.lastFrame=index;
        path.rows.push({time:frame.time,sample});
        path.samples.set(frame.time,sample);
      }
    }
  }
  let path=ids.get(id);
  if(!path){path={rows:[],samples:new Map()};ids.set(id,path);}
  return path;
}
export function trace(race:Race,id:string){return pathFor(race,id).rows;}
const interpolate=(a:number|null,b:number|null,f:number)=>a===null||b===null?null:a+(b-a)*f;
function blankSample(id:string):RunnerSample{
  return {runnerId:id,distance:null,speed:null,hp:null,lane:null,blockFrontRunnerIndex:null,temptationMode:null};
}
function interpolateSample(value:RunnerSample,left:Path['rows'][number],right:Path['rows'][number],time:number){
  const f=(time-left.time)/(right.time-left.time),a=left.sample,b=right.sample;
  value.distance=interpolate(a.distance,b.distance,f);
  value.speed=interpolate(a.speed,b.speed,f);
  value.hp=interpolate(a.hp,b.hp,f);
  value.lane=interpolate(a.lane,b.lane,f);
  value.blockFrontRunnerIndex=a.blockFrontRunnerIndex===b.blockFrontRunnerIndex?a.blockFrontRunnerIndex:null;
  value.temptationMode=a.temptationMode===b.temptationMode?a.temptationMode:null;
  return value;
}
/** Scan a sequence of intervals without caching interpolated samples.
 * at() keeps two consecutive reads. retainedAt() also supports field snapshots. */
export function sampleCursor(race:Race,id:string){
  const rows=trace(race,id),scratch=[blankSample(id),blankSample(id)];
  let next=0,slot=0;
  function after(time:number){
    if(next>0&&rows[next-1].time>time||next+8<rows.length&&rows[next+8].time<=time)
      next=firstSampleAt(rows,time);
    while(next<rows.length&&rows[next].time<=time)next++;
    return next;
  }
  function read(time:number,retain:boolean){
    const index=after(time);
    if(!index)return null;
    const left=rows[index-1];
    if(left.time===time)return left.sample;
    if(index===rows.length)return null;
    return interpolateSample(retain?blankSample(id):scratch[slot^=1],left,rows[index],time);
  }
  return {after,at:(time:number)=>read(time,false),retainedAt:(time:number)=>read(time,true)};
}
export function atTime(race:Race,id:string,time:number):RunnerSample|null {
  const {rows,samples,frameIndex}=pathFor(race,id);
  const index=frameIndex?.get(time);
  if(index!==undefined)return rows[index].sample;
  const known=samples.get(time);if(known)return known;
  if(!rows.length||time<rows[0].time||time>rows[rows.length-1].time)return null;
  let lo=0,hi=rows.length-1;
  while(lo<hi){const mid=(lo+hi+1)>>>1;if(rows[mid].time<=time)lo=mid;else hi=mid-1;}
  const left=rows[lo],right=rows[lo+1];if(!right)return null;
  const value=interpolateSample(blankSample(id),left,right,time);
  // Bound the extra samples used by repeated neighborhood and skill queries.
  if(samples.size<(frameIndex?0:rows.length)+4096)samples.set(time,value);
  return value;
}
export function crossing(race:Race,id:string,distance:number):number|null {
  const {rows,landmarks}=pathFor(race,id);
  let start=1;
  // At the initial distance a stationary start can span several frames.
  // Keep the original first-rising-bracket rule for that boundary.
  if(landmarks?.monotone&&rows.length&&distance>rows[0].sample.distance!){
    let high=rows.length;
    while(start<high){
      const mid=(start+high)>>>1;
      if(rows[mid].sample.distance!<distance)start=mid+1;else high=mid;
    }
  }
  for(let i=start;i<rows.length;i++){
    const a=rows[i-1],b=rows[i],da=a.sample.distance,db=b.sample.distance;
    if(da!==null&&db!==null&&db>da&&da<=distance&&db>=distance)return a.time+(b.time-a.time)*(distance-da)/(db-da);
  }
  return rows[0]?.sample.distance===distance?rows[0].time:null;
}
export function stopTime(race:Race,id:string){const runner=race.runners.find(r=>r.id===id);return Math.min(race.duration,runner?.finishTimeRaw??race.duration);}
export function observedWindow(race:Race,id:string,start:number,end:number){let distance=0,hpConsumed=0,hpRecovered=0,ds=0,hs=0;const rows=trace(race,id);for(let i=Math.max(1,firstSampleAt(rows,start));i<rows.length&&rows[i-1].time<end;i++){const a=rows[i-1],b=rows[i],duration=Math.min(end,b.time)-Math.max(start,a.time);if(duration<=0)continue;const f=duration/(b.time-a.time);if(a.sample.distance!==null&&b.sample.distance!==null){distance+=(b.sample.distance-a.sample.distance)*f;ds+=duration;}if(a.sample.hp!==null&&b.sample.hp!==null){const delta=(b.sample.hp-a.sample.hp)*f;hpConsumed+=Math.max(0,-delta);hpRecovered+=Math.max(0,delta);hs+=duration;}}
  return {observedDistance:Math.abs(ds-(end-start))<1e-5?distance:null,observedHpConsumed:Math.abs(hs-(end-start))<1e-5?hpConsumed:null,observedHpRecovered:Math.abs(hs-(end-start))<1e-5?hpRecovered:null};
}
