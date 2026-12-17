/** Headless display calculations. Python owns selection, authorization and IO. */
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {gzipSync} from 'node:zlib';
import {createInterface} from 'node:readline';
import {createHash} from 'node:crypto';
import {parseRaceJson} from '../src/data/import';
import {assembleReferenceData} from '../src/data/reference';
import {readGeometry} from '../src/data/geometry';
import {projectWithTrace,projectModeledRace,ProjectionWorkspace} from '../src/simulation/project';
import {initialRace,summarize} from '../src/sandbox/results';
import {decodeSimulatorFrames} from '../src/sandbox/binary-frames';
import {expandTrace} from '../src/simulation/compact-trace';
import {decodeSandboxTrace} from './sandbox-reply';
import {encodeSnapshot,summarizeField} from './dashboard-snapshot';
import {packDashboard} from '../src/analysis/dashboard-codec';
import {MotionWorkspace} from '../src/simulation/replay-motion';
import {enrichSimulation} from '../src/simulation/enrich';

// A request is fully serialized before the next is read. Dashboard charts
// have their own layout and must never borrow summary-only bands.
const buffers={frames:[] as ReturnType<typeof decodeSimulatorFrames>,motion:[] as number[][],
  projection:new ProjectionWorkspace(),summary:new MotionWorkspace(),dashboard:new MotionWorkspace('dashboard')};
const references=new Map<string,{data:any;reference:ReturnType<typeof assembleReferenceData>}>();
const inferenceHandlers=new Map<string,(event:any)=>unknown>();
async function prepare(input:any){
let cached=input.referenceKey?references.get(input.referenceKey):undefined;
if(!cached){
  let data=input.data;
  // Paths are selected by the service, never by a capture or browser request.
  // A restarted worker can reload the pinned snapshot without a large transfer.
  if(input.referencePath){
    const raw=readFileSync(input.referencePath);
    if(createHash('sha256').update(raw).digest('hex')!==input.referenceKey)throw new Error('Reference bundle changed.');
    data=JSON.parse(raw.toString('utf8'));
  }
  if(!data)throw new Error('Reference data was not supplied.');
  cached={data,reference:assembleReferenceData(data.metadata,data.courses,data.source,data.skillIds,readGeometry(data.geometry))};
}
if(input.referenceKey){references.delete(input.referenceKey);references.set(input.referenceKey,cached);while(references.size>3)references.delete(references.keys().next().value!);}
// Prime only the trusted display catalog. No race or historical
// artifact is selected until the service authorizes an actual job.
if(input.kind==='prewarm')return;
const {data,reference}=cached;
let recorded:ReturnType<typeof parseRaceJson>[number]|null=null;
let value:any,summary:ReturnType<typeof summarize>|undefined;
if(input.kind==='sandbox'){
  const race=initialRace(input.setup,input.run,input.jobId,input.engineVersion,reference);
  const frames=input.framesPath?decodeSimulatorFrames(readFileSync(input.framesPath),race.runners.map(r=>r.id),buffers.frames):undefined;
  const {modeled,trace}=input.modeledPath?decodeSandboxTrace(readFileSync(input.modeledPath),race.runners.length,buffers.motion):
    {modeled:input.modeled,trace:expandTrace(input.modeled.decisionTrace,race.runners.length,buffers.motion)};
  value=projectModeledRace(race,modeled,trace,reference,input.summaryOnly,frames,buffers.projection);
  await enrichSimulation(value,trace,reference,undefined,input.summaryOnly,input.summaryOnly?buffers.summary:buffers.dashboard);
  summary=summarize(value,input.run);
  if(input.summaryOutput)writeFileSync(input.summaryOutput,JSON.stringify(summary));
  if(input.summaryOnly)return summary;
}else if(input.report.mode==='verified_simulation'){
  recorded=parseRaceJson(input.capture)[0];
  const projected=projectWithTrace(recorded,input.report,reference,buffers.projection,buffers.motion);
  if(!projected)throw new Error('Matched trace unavailable.');
  value=projected.value;
  await enrichSimulation(value,projected.trace,reference,undefined,false,buffers.dashboard);
}else if(input.report.mode==='inference_plan'){
  // Run the exact immutable historical artifact, with service-approved inputs.
  // It cannot fetch arbitrary files, URLs, or a newer reference snapshot.
  globalThis.fetch=(async(url:unknown)=>{
    const path=String(url),endpoint=`/api/simulation/races/${encodeURIComponent(input.raceId)}`;
    if(path===endpoint+'/inference')return Response.json(input.auth);
    // The service has already verified and decoded this exact snapshot.
    // The versioned worker consumes it via the same authorized JSON endpoint.
    if(path===input.auth.dataUrl)return {ok:true,status:200,json:async()=>data} as Response;
    if(path===`/api/races/${encodeURIComponent(input.raceId)}`)return Response.json({data:input.capture,sha256:input.entrySha256});
    throw new Error('Unbound analysis resource.');
  }) as typeof fetch;
  const completed=new Promise<any>((resolve,reject)=>{
    (globalThis as any).self={postMessage:(message:any)=>message.type==='complete'?resolve(message.value):reject(new Error(message.error??message.type))};
  });
  if(!inferenceHandlers.has(input.artifact)){
    await import(pathToFileURL(input.artifact).href);
    inferenceHandlers.set(input.artifact,(globalThis as any).self.onmessage);
  }else (globalThis as any).self.onmessage=inferenceHandlers.get(input.artifact);
  (globalThis as any).self.onmessage({data:{type:'run',headless:true,raceId:input.raceId,entrySha256:input.entrySha256,jobId:'service-owned',cacheKey:input.auth.cacheKey}});
  value=await completed;
}else throw new Error('No authorized analysis engine.');
value.race.raw=undefined;
if(input.kind!=='sandbox')summarizeField(value);
const packed=packDashboard(value,input.kind==='sandbox'||input.report.mode==='verified_simulation');
// Avoid serializing the shared empty path metadata twice.
for(const runner of Object.values(value.runners) as any[])if(runner.motion===runner.inferredMotion)runner.inferredMotion=null;
if(input.kind!=='sandbox')recorded??=parseRaceJson(input.capture)[0];
if(recorded)recorded.raw=undefined;
const header={value,...(input.referenceKey?{referenceKey:input.referenceKey}:{referenceData:data}),recorded};
if(input.kind==='sandbox'){
  // Simulator jobs also serve older clients with the original chart format.
  const tables=Object.fromEntries(Object.entries(packed.tables).map(([id,t])=>[id,{
    ...t,motion:JSON.stringify(t.motion),inferred:t.inferred?JSON.stringify(t.inferred):null
  }]));
  writeFileSync(input.output,gzipSync(JSON.stringify({...header,tables}),{level:1}));
}else{
  writeFileSync(input.output,gzipSync(encodeSnapshot(header,packed.tables),{level:1}));
}
return summary;
}
if(process.argv.includes('--serve')){
  const originalFetch=globalThis.fetch;
  for await(const line of createInterface({input:process.stdin,crlfDelay:Infinity})){
    try{
      const input=JSON.parse(line);
      if(input.kind==='memory'){
        process.stdout.write(JSON.stringify({ok:true,residentBytes:process.memoryUsage.rss()})+'\n');
        continue;
      }
      const summary=await prepare(input);
      process.stdout.write(JSON.stringify({ok:true,summary:input.summaryOutput?undefined:summary})+'\n');
    }
    catch(error){process.stdout.write(JSON.stringify({error:String(error)})+'\n');}
    finally{
      // Release the request-bound fetch stub and the promise holding its result.
      globalThis.fetch=originalFetch;
      delete (globalThis as any).self;
    }
  }
}else await prepare(JSON.parse(readFileSync(0,'utf8')));
