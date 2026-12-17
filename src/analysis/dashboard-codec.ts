import {formattedTick,tickPattern} from '../simulation/speed-explanations';
import type {PreparedRace} from './prepared';
import type {SpeedChange} from '../data/speed-changes';

type Text = [number, ...string[]];
interface Changes {patterns:string[];rows:[number,number,number,number,{label:Text;evidence:SpeedChange['reasons'][number]['evidence'];bounds?:[number,number];detail?:Text}[]][]}
function packChanges(changes:SpeedChange[]):Changes{
  const patterns:string[]=[],indices=new Map<string,number>();
  const repeated=new Map<string,Text>();
  const encode=(pattern:string,numbers:string[]):Text=>{
    let index=indices.get(pattern);
    if(index===undefined){index=patterns.length;patterns.push(pattern);indices.set(pattern,index);}
    const result:Text=[index];
    for(let i=0;i<numbers.length;i++)result.push(numbers[i]);
    return result;
  };
  const text=(value:string):Text=>{
    const prior=repeated.get(value);if(prior)return prior;
    const numbers:string[]=[],pattern=value.replace(/\u0001/g,'\u0001e').replace(/[-+]?\d+(?:\.\d+)?/g,n=>{numbers.push(n);return '\u0001n';});
    const result=encode(pattern,numbers);
    if(repeated.size<2048)repeated.set(value,result);
    return result;
  };
  return {patterns,rows:changes.map(c=>[c.start,c.end,c.from,c.to,c.reasons.map(r=>{
    const label=text(r.label),numbers=formattedTick(r);
    const detail=numbers?encode(tickPattern,numbers):r.detail===undefined?undefined:text(r.detail);
    return {label,evidence:r.evidence,...(r.start!==c.start||r.end!==c.end?{bounds:[r.start,r.end] as [number,number]}:{}),
      ...(detail===undefined?{}:{detail})};
  })])};
}
function unpackChanges(value:Changes):SpeedChange[]{
  const text=([index,...numbers]:Text)=>{let n=0;return value.patterns[index].replace(/\u0001([en])/g,(_,kind)=>kind==='e'?'\u0001':numbers[n++]);};
  return value.rows.map(([start,end,from,to,reasons])=>({start,end,from,to,reasons:reasons.map(r=>{
    const reason={label:text(r.label),evidence:r.evidence,start:r.bounds?.[0]??start,end:r.bounds?.[1]??end};
    if(r.detail!==undefined)lazyProperty(reason,'detail',()=>text(r.detail!));
    return reason;
  })}));
}
function lazyProperty(object:object,key:string,read:()=>unknown){
  Object.defineProperty(object,key,{configurable:true,enumerable:true,get(){const value=read();Object.defineProperty(object,key,{configurable:true,enumerable:true,writable:true,value});return value;}});
}

interface Column {
  key:string;constant:boolean;band:boolean;values:unknown[];
  // End-exclusive run boundaries for slowly changing columns. A repeated
  // column can point at an earlier column in this runner's table.
  // Long scalar columns can travel as little-endian IEEE 754 doubles.
  // NaN is the wire sentinel for a JSON null.
  doubles?:string;
  ends?:number[];
  source?:number;
}
interface Table {columns:Column[];length:number}
function tableKeys(rows:Record<string,any>[]){
  const names=new Set<string>();
  for(const row of rows)for(const key of Object.keys(row))names.add(key);
  return [...names];
}
function sameCells(a:Record<string,unknown>,b:Record<string,unknown>){
  if(Array.isArray(a))return Array.isArray(b)&&a.length===b.length&&a.every((v,i)=>v===b[i]);
  if(Array.isArray(b))return false;
  const keys=Object.keys(a),other=Object.keys(b);
  return keys.length===other.length&&keys.every((k,i)=>k===other[i]&&a[k]===b[k]);
}
function pack(rows:Record<string,any>[],matched=false):Table{
  // The serial matched worker emits a fixed set of keys for every chart
  // sample. Sparse captures and older artifacts still use the full union.
  const keys=matched&&rows.length?Object.keys(rows[0]):tableKeys(rows);
  const columns:Column[]=[];
  const candidates=new Map<unknown,number[]>();
  for(const key of keys){
    const firstCell=rows[0][key];
    let values:unknown[],band:boolean;
    if(matched&&typeof firstCell?.mid==='number'){
      // Matched velocity, target and cumulative columns have no spread.
      band=true;
      values=rows.map(row=>row[key].mid);
    }else{
      const cells=rows.map(row=>row[key]);
      band=cells.some(Boolean)&&cells.every(v=>v==null||typeof v==='object'&&Object.keys(v).length===3&&v.min===v.mid&&v.mid===v.max);
      values=band?cells.map(v=>v?.mid??null):cells;
    }
    // Adjacent inferred samples often repeat the same collision explanation.
    // Coalesce those runs before comparing and shortening columns.
    if(!matched && (key==='constraint'||key==='assumptions'||key==='reasons')){
      for(let i=1;i<values.length;i++){
        const a=values[i-1],b=values[i];
        if(a&&b&&a!==b&&typeof a==='object'&&typeof b==='object'&&sameCells(a as Record<string,unknown>,b as Record<string,unknown>))values[i]=a;
      }
    }
    const first=values[0];
    const scalar=(v:unknown)=>v===null||v===undefined||typeof v==='string'||typeof v==='boolean'||typeof v==='number'&&Number.isFinite(v);
    // Exact scalar equality has the same JSON representation (including -0).
    // Keep JSON comparison for objects and nonfinite numbers as before.
    const encoded=scalar(first)?undefined:JSON.stringify(first);
    const constant=scalar(first)?values.every(value=>value===first||!scalar(value)&&JSON.stringify(value)===JSON.stringify(first)):values.every(value=>value===first||JSON.stringify(value)===encoded);
    const column:Column={key,band,constant,values:constant?[first]:values};
    if(!constant&&values.length>=16){
      const middle=values[values.length>>>1];
      let matches=candidates.get(middle);
      if(!matches)candidates.set(middle,matches=[]);
      const source=matches.find(i=>columns[i].values[0]===first&&columns[i].values.every((v,j)=>v===values[j]));
      if(source!==undefined){column.source=source;column.values=[];}
      else matches.push(columns.length);
    }
    columns.push(column);
  }
  // Use exact identity, never rounding. Avoid expanding highly variable
  // columns such as position and clock time.
  for(const column of columns){
    const values=column.values;
    if(values.length<16)continue;
    const ends:number[]=[];
    for(let i=1;i<values.length&&ends.length<values.length/4;i++){
      if(values[i]!==values[i-1])ends.push(i);
    }
    if(ends.length>=values.length/4)continue;
    ends.push(values.length);
    column.ends=ends;
    column.values=ends.map(end=>values[end-1]);
  }
  return {length:rows.length,columns};
}
function decodeDoubles(text:string,length:number){
  const binary=atob(text);
  if(binary.length!==length*8)throw new Error('Invalid dashboard column length.');
  const bytes=new Uint8Array(binary.length);
  for(let i=0;i<binary.length;i++)bytes[i]=binary.charCodeAt(i);
  const raw=new DataView(bytes.buffer),values=new Array<number|null>(length);
  for(let i=0;i<length;i++){
    const x=raw.getFloat64(i*8,true);
    values[i]=Number.isFinite(x)?x:null;
  }
  return values;
}
function unpack(table:Table):Record<string,any>[] {
  const rows=Array.from({length:table.length},()=>({}) as Record<string,any>);
  for(const column of table.columns){
    const source=column.source===undefined?column:table.columns[column.source];
    if(source.doubles!==undefined&&!source.values.length){
      source.values=decodeDoubles(source.doubles,source.ends?.length??table.length);
      delete source.doubles;
    }
    let run=0;
    for(let i=0;i<table.length;i++){
      if(source.ends&&i===source.ends[run])run++;
      const value=source.values[source.constant?0:source.ends?run:i];
      rows[i][column.key]=column.band&&value!==null?{min:value,mid:value,max:value}:value;
    }
  }
  return rows;
}
/** Compact repeated display rows, preserving exact doubles and null values. */
export function packDashboard(value:PreparedRace,matched=false){
  const tables:Record<string,{motion:Table;inferred:Table|null;samples:Table;changes?:Changes}>={};
  for(const [id,runner] of Object.entries(value.runners)){
    tables[id]={motion:pack(runner.motion.samples,matched),inferred:runner.inferredMotion===runner.motion?null:pack(runner.inferredMotion.samples),samples:pack(value.analysis.runners[id].samples,matched)};
    tables[id].changes=packChanges(runner.speedChanges);runner.speedChanges=[];
    runner.motion={...runner.motion,samples:[]};
    runner.inferredMotion=tables[id].inferred?{...runner.inferredMotion,samples:[]}:runner.motion;
    value.analysis.runners[id].samples=[];
  }
  return {value,tables};
}
// Service snapshots can defer parsing the dense trajectory columns as well
// as unpacking them. Legacy objects and browser cache entries still work.
function decodeTable(table:Table|string):Table{return typeof table==='string'?JSON.parse(table):table;}
export function restoreDashboard(saved:{value:PreparedRace;tables:Record<string,{motion:Table|string;inferred:Table|string|null;samples:Table;changes?:Changes}>},lazy=false):PreparedRace{
  const set=(object:object,key:string,read:()=>unknown)=>lazy?lazyProperty(object,key,read):Object.assign(object,{[key]:read()});
  for(const [id,table] of Object.entries(saved.tables)){
    const runner=saved.value.runners[id];
    set(runner.motion,'samples',()=>unpack(decodeTable(table.motion)));
    if(table.inferred)set(runner.inferredMotion,'samples',()=>unpack(decodeTable(table.inferred!)));
    else runner.inferredMotion=runner.motion;
    set(saved.value.analysis.runners[id],'samples',()=>unpack(table.samples));
    if(table.changes)set(runner,'speedChanges',()=>unpackChanges(table.changes!));
  }
  return saved.value;
}

// The service writes one JSON property per runner on its own line. A whole
// snapshot is still valid JSON. On the UI thread only the header is needed
// until a panel asks for a runner's charts.
type PackedTables = ReturnType<typeof packDashboard>['tables'];
export function readSnapshot(bytes:Uint8Array){
  const decoder=new TextDecoder(),boundary=bytes.indexOf(10);
  const marker='{"dashboardFormat":2,';
  if(boundary<0||decoder.decode(bytes.subarray(0,marker.length))!==marker){
    return JSON.parse(decoder.decode(bytes));
  }
  const saved=JSON.parse(decoder.decode(bytes.subarray(0,boundary))+'}}');
  const encoder=new TextEncoder(),ids=Object.keys(saved.value.runners);
  let start=boundary+1;
  for(const [i,id] of ids.entries()){
    const end=bytes.indexOf(10,start);
    const prefix=JSON.stringify(id)+':';
    const offset=start+encoder.encode(prefix).length;
    const limit=end-(i+1<ids.length?1:0);
    if(limit<=offset||(limit<end&&bytes[limit]!==44)||decoder.decode(bytes.subarray(start,offset))!==prefix)throw new Error('Invalid dashboard section.');
    const runner=saved.value.runners[id],detail=saved.value.analysis.runners[id];
    let parsed:PackedTables[string]|undefined;
    const table=()=>parsed??=JSON.parse(decoder.decode(bytes.subarray(offset,limit))) as PackedTables[string];
    lazyProperty(runner.motion,'samples',()=>unpack(table().motion));
    if(runner.inferredMotion)lazyProperty(runner.inferredMotion,'samples',()=>unpack(table().inferred!));
    else runner.inferredMotion=runner.motion;
    lazyProperty(detail,'samples',()=>unpack(table().samples));
    lazyProperty(runner,'speedChanges',()=>unpackChanges(table().changes!));
    start=end+1;
  }
  if(start!==bytes.length-2||bytes[start]!==125||bytes[start+1]!==125)throw new Error('Incomplete dashboard.');
  return saved;
}
