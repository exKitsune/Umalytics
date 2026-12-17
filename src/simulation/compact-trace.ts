import type {DecisionTrace,DecisionEvent} from './trace';

export const COMPACT_TRACE_SCHEMA='umalytics-decisions-v2';
const core=[0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,17,18,19,20,21,22,32];
const states=[23,28,29,30,31,34,35,40,41];
const columns=['tick','time','horseIndex','dt','position','hp','lane','targetSpeed','baseTarget','sectionModifier','paceCoefficient','acceleration','unclampedSelfSpeed','blockingCap','minimumSpeed','blockerIndex','blockerGap','selfSpeed','skillAdjustedSpeed','actualSpeed','selfClampLoss','finalClampLoss','phase','lastSpurt','spurtStart','spurtSpeed','spurtResult','spurtCalculations','rushing','downhill','paceMode','forceIn','forceInCoefficient','laneTarget','spotStruggle','duel','conservePower','blockedFrontSeconds','blockedSideSeconds','blockedAllSeconds','nearFrontSeconds','nearBehindSeconds','overtakeTargetSeconds'];
const cache=new WeakMap<object,DecisionTrace>();
const invalid=():never=>{throw new Error('Invalid compact simulator trace.');};
const integer=(v:unknown,min:number,max:number):v is number=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const finite=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
const same=(a:unknown,b:number[])=>Array.isArray(a)&&a.length===b.length&&a.every((v,i)=>v===b[i]);

/** Expand exact ticks for the existing calculations. No state interpolation,
 * formula reconstruction or changes to the immutable wire payload.
 * A serial service worker may lend rows until its next call. A borrowed
 * trace never enters the decoded trace cache or a stored dashboard. */
export function expandTrace(input:unknown,runners?:number,scratch?:number[][]):DecisionTrace {
  const t=input as Record<string,any>;
  if(runners!==undefined&&!integer(runners,1,64))invalid();
  if(t?.schema!==COMPACT_TRACE_SCHEMA)return input as DecisionTrace;
  const saved=!scratch&&runners===undefined&&cache.get(t);if(saved)return saved;
  const n=t.motionCount,encoded=t.motionData;
  if(t.complete!==true||t.dropped!==0||!integer(n,1,100000)||t.motionEncoding!=='f64le-base64'||!same(t.motionIndices,core)||!same(t.stateIndices,states))invalid();
  const length=n*core.length*8;
  const maxRunner=(runners??64)-1;
  let bytes:Uint8Array;
  if(typeof encoded!=='string'||encoded.length!==4*Math.ceil(length/3))invalid();
  try{
    if(typeof Buffer!=='undefined'){
      // Node accepts whitespace and malformed padding. Require the exact
      // standard encoding and use the native base64 implementation both ways.
      const decoded=Buffer.from(encoded,'base64');
      if(decoded.length!==length||decoded.toString('base64')!==encoded)invalid();
      bytes=decoded;
    }else{
      if(!/^[A-Za-z0-9+/]*={0,2}$/.test(encoded))invalid();
      bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0));
    }
  }catch{invalid();}
  if(bytes!.byteLength!==length)invalid();
  const view=new DataView(bytes!.buffer,bytes!.byteOffset,bytes!.byteLength);
  if(!Array.isArray(t.strings)||t.strings.length>100000||t.strings.some((s:unknown)=>typeof s!=='string')
    ||t.strings.reduce((n:number,s:string)=>n+s.length,0)>2*1024*1024
    ||!Array.isArray(t.events)||!t.events.length||t.events.length>250000
    ||!Array.isArray(t.states)||t.states.length>100000)invalid();
  let previous=0,observations=0;
  const max=Number.MAX_SAFE_INTEGER,lastString=t.strings.length-1;
  const events:DecisionEvent[]=t.events.map((r:unknown[])=>{
    if(!Array.isArray(r)||r.length!==13)invalid();
    const [sequence,lastSequence,tick,lastTick,time,lastTime,count,horseIndex,stage,skill,detail,kind,data]=r;
    if(!integer(sequence,previous+1,max)||!integer(lastSequence,sequence,max)
      ||!integer(tick,0,max)||!integer(lastTick,tick,max)||!integer(count,1,max)||lastTick-tick+1!==count
      ||!finite(time)||time<0||!finite(lastTime)||lastTime<time
      ||horseIndex!==null&&!integer(horseIndex,0,maxRunner)||!integer(detail,0,max)
      ||!integer(stage,0,lastString)||!integer(skill,0,lastString)||!integer(kind,0,lastString)
      ||!data||typeof data!=='object'||Array.isArray(data))return invalid();
    previous=sequence;
    observations+=count;
    return {sequence,lastSequence,tick,lastTick,time,lastTime,count,horseIndex,stage:t.strings[stage],
      skillId:t.strings[skill],detail,kind:t.strings[kind],data} as DecisionEvent;
  });
  const histories=new Map<number,number[][]>();
  for(const r of t.states){
    if(!Array.isArray(r)||r.length!==12||!r.every(finite)||!integer(r[0],0,Number.MAX_SAFE_INTEGER)||r[1]<0||!integer(r[2],0,maxRunner)||![3,5,7,8,9,10,11].every(i=>r[i]===0||r[i]===1)||!integer(r[4],0,4)||!integer(r[6],0,5))invalid();
    const history=histories.get(r[2])??[];if(history.length&&r[0]<=history.at(-1)![0])invalid();history.push(r);histories.set(r[2],history);
  }
  const cursors=new Map<number,number>(),ticks=new Map<number,number>(),motion:number[][]=[];
  decodeMotion(view,n,maxRunner,scratch,histories,cursors,ticks,motion);
  if((runners!==undefined&&ticks.size!==runners)||histories.size!==ticks.size
    ||[...histories].some(([horse,history])=>cursors.get(horse)!==history.length)
    ||observations+n!==t.observations)invalid();
  const result={schema:'umalytics-decisions-v1',complete:true,dropped:0,observations:t.observations,events,motion,motionColumns:columns} as DecisionTrace;
  if(!scratch&&runners===undefined)cache.set(t,result);
  return result;
}

/** Dense movement validation is separate from the sparse event decoder. */
function decodeMotion(view:DataView,n:number,maxRunner:number,scratch:number[][]|undefined,histories:Map<number,number[][]>,
  cursors:Map<number,number>,ticks:Map<number,number>,motion:number[][]){
  const max=Number.MAX_SAFE_INTEGER;
  for(let i=0,offset=0;i<n;i++){
    const r=scratch?.[i]??Array(columns.length).fill(0);
    if(scratch)scratch[i]=r;
    for(const column of core){const v=view.getFloat64(offset,true);offset+=8;if(!Number.isFinite(v))invalid();r[column]=v;}
    const horse=r[2],tick=r[0];
    if(!integer(horse,0,maxRunner)||!integer(tick,0,max)||tick<=(ticks.get(horse)??-1)
      ||r[3]<=0||r[20]<0||r[21]<0||!integer(r[15],-1,maxRunner))invalid();
    ticks.set(horse,tick);
    const history=histories.get(horse)??[];let index=cursors.get(horse)??0;
    while(index<history.length&&history[index][0]<=tick){if(history[index][0]!==tick||history[index][1]!==r[1])invalid();index++;}
    if(!index)invalid();cursors.set(horse,index);
    const state=history[index-1];
    for(let j=0;j<states.length;j++)r[states[j]]=state[j+3];
    motion.push(r);
  }
}
