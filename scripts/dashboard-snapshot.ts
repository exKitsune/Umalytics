import type {PreparedRace} from '../src/analysis/prepared';
import {telemetryEndTime} from '../src/telemetry';
import {trafficDurations,trafficTimeline} from '../src/simulation/traffic-lane';
import {combinedStatusIntervals,substantialNearIntervals} from '../src/data/status-presentation';
import type {packDashboard} from '../src/analysis/dashboard-codec';

export function summarizeField(value:PreparedRace){
  for(const [id,runner] of Object.entries(value.runners)){
    if(value.analysis.source==='simulation'){
      runner.fieldTraffic=trafficDurations(trafficTimeline(runner.motion.samples,telemetryEndTime(value.race,id)));
    }else{
      const intervals=combinedStatusIntervals(value.analysis.runners[id].intervals,{includeModels:true});
      runner.nearSlowdowns=substantialNearIntervals(intervals,runner.inferredMotion.samples)
        .filter(i=>i.kind==='near-slowdown').map(({start,end,evidence})=>({start,end,evidence}));
    }
  }
}

// Keep the metadata and each runner's charts independently readable.
// Dense numeric columns need no decimal conversion or second JSON string.
export function encodeSnapshot(header:object,tables:ReturnType<typeof packDashboard>['tables']){
  const first=JSON.stringify({dashboardFormat:2,...header});
  const lines=[first.slice(0,-1)+',"tables":{'];
  const entries=Object.entries(tables);
  for(const [i,[id,charts]] of entries.entries()){
    for(const table of [charts.motion,charts.samples,charts.inferred]){
      if(!table)continue;
      for(const column of table.columns){
        const values=column.values;
        if(values.length<32||!values.every(v=>v===null||typeof v==='number'))continue;
        const bytes=Buffer.allocUnsafe(values.length*8);
        for(let j=0;j<values.length;j++){
          const x=values[j];
          bytes.writeDoubleLE(typeof x==='number'&&Number.isFinite(x)?x||0:NaN,j*8);
        }
        column.doubles=bytes.toString('base64');
        column.values=[];
      }
    }
    lines.push(JSON.stringify(id)+':'+JSON.stringify(charts)+(i+1<entries.length?',':''));
  }
  lines.push('}}');
  return lines.join('\n');
}
