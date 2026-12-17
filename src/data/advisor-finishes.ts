import type {FinishProfile} from './advisor-changes';

export function finishClock(s:number){
  const ms=Math.round(s*1000);
  return Math.floor(ms/60000)+':'+((ms%60000)/1000).toFixed(3).padStart(6,'0');
}

export const typicalHelp='Median finish time. Half the runs finished at or before this time.';
export const peakHelp='Average finish time in the fastest 10% of runs. A single lucky run has little effect.';

function valid(counts:number[],n:number){
  return n>0&&counts.every(z=>Number.isInteger(z)&&z>=0)&&counts.reduce((i,j)=>i+j,0)===n;
}

function bars(counts:number[],n:number,first:number,step:number,length:number){
  let total=0;
  return Array.from({length},(_,i)=>{
    const k=first+i*step;
    const hits=counts.slice(k,k+step).reduce((x,y)=>x+y,0);
    total+=hits;
    return {pct:100*hits/n,cumulative:100*total/n,hits,total};
  });
}

function ceiling(series:{bars:{pct:number}[]}[]){
  const max=Math.max(...series.flatMap(s=>s.bars.map(v=>v.pct)));
  const tick=max<=6?1:max<=15?2:max<=36?5:10;
  return Math.ceil(max/tick)*tick;
}

export const hpPercent=(x:number)=>Number(x.toFixed(2))+'%';

/** Bin 0 is a point mass. Each subsequent bar ends at i * width, inclusive.
 * Preserve the same HP scale in both series, even if just one hits zero. */
export function hpChart(a:FinishProfile,b:FinishProfile){
  const x=a.hpBins,y=b.hpBins;
  if(!x||!y||!Number.isInteger(x.width)||x.width<=0||x.width!==y.width||
     x.counts.length!==y.counts.length||x.counts.length>101||
     !valid(x.counts,a.samples)||!valid(y.counts,b.samples))return;
  let length=x.counts.length;
  while(length>1&&!x.counts[length-1]&&!y.counts[length-1])length--;
  const width=x.width;
  const series=[a,b].map(row=>{
    const h=row.hpBins!;
    const position=h.median===0?.5:1+h.median*100/width;
    return {bars:bars(h.counts,row.samples,0,1,length),median:100*position/length,spread:null};
  });
  const time=(boundary:number)=>hpPercent(Math.max(0,boundary-1)*width/100);
  return {series,length,width,ceiling:ceiling(series),time};
}

/** Merge only adjacent whole bins. No interpolation or smoothing of tails. */
export function finishChart(a:FinishProfile,b:FinishProfile){
  const x=a.finishBins,y=b.finishBins;
  if(!x||!y||!a.samples||!b.samples||x.width<=0||x.start!==y.start||x.width!==y.width||
      x.counts.length!==y.counts.length||!x.counts.length||x.counts.length>128)return;
  if(!valid(x.counts,a.samples)||!valid(y.counts,b.samples))return;
  const first=x.counts.findIndex((v,i)=>v+y.counts[i]>0);
  let last=x.counts.length-1;
  while(last>first&&!(x.counts[last]+y.counts[last]))last--;
  const step=Math.ceil((1+last-first)/60);
  const start=x.start+first*x.width,width=step*x.width;
  const length=Math.ceil((1+last-first)/step);
  function column(row:FinishProfile){
    const values=bars(row.finishBins!.counts,row.samples,first,step,length);
    return {bars:values,median:row.medianTime==null?null:100*(row.medianTime*1000-start)/(width*length),
      spread:row.p10==null||row.p90==null?null:Math.round((row.p90-row.p10)*1000)};
  }
  const series=[column(a),column(b)];
  const time=(index:number)=>finishClock((start+index*width)/1000);
  return {series,ceiling:ceiling(series),length,width,time};
}
