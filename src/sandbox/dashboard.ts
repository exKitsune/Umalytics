import {readDashboard} from '../analysis/read-dashboard';
import {assembleReferenceData} from '../data/reference';
import {readGeometry} from '../data/geometry';
import {restoreDashboard} from '../analysis/dashboard-codec';
import {attachPrepared} from '../analysis/prepared';
let lastReference:{key:string;refs:ReturnType<typeof assembleReferenceData>}|undefined;
/** Completed dashboards retain the reference snapshot used to calculate them. */
export async function loadSimulationDashboard(jobId:string,index:number){
  const packed=await readDashboard(`/api/simulator/dashboard?id=${encodeURIComponent(jobId)}&index=${index}`,'Could not load the simulation dashboard.');
  const key=packed.referenceKey;
  let refs=lastReference?.key===key?lastReference?.refs:undefined;
  if(!refs){
    const data=await readDashboard(`/api/analysis/reference/${key}`,'The result reference is no longer installed.');
    refs=assembleReferenceData(data.metadata,data.courses,data.source,data.skillIds,readGeometry(data.geometry));
    lastReference={key,refs};
  }
  const value=restoreDashboard(packed,true);attachPrepared(value);return {value,refs};
}
