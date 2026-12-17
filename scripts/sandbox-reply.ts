import {COMPACT_TRACE_SCHEMA,expandTrace} from '../src/simulation/compact-trace';

function validateUniqueKeys(text:string){
  // JSON.parse validates the grammar but accepts repeated keys. Scan the
  // already valid tokens once, skipping long string payloads with indexOf.
  // Decode escaped names before comparing them (e.g. "x" and "\u0078").
  // Objects at the same depth cannot overlap. Tag names by the opening
  // offset so sibling objects reuse a table without losing parent keys.
  const names:Map<string,number>[]=[],offsets:number[]=[];
  let motionFields=0,depth=-1;
  for(let i=0;i<text.length;i++){
    const c=text.charCodeAt(i);
    if(c===123){offsets[++depth]=i;names[depth]??=new Map();continue;}
    if(c===125){depth--;continue;}
    if(c!==34)continue;
    const start=i;
    while(true){
      i=text.indexOf('"',i+1);
      if(i===-1)throw new Error('Incomplete simulator reply.');
      let p=i-1;
      while(text.charCodeAt(p)===92)p--;
      if((i-1-p)%2===0)break;
    }
    let next=i+1;
    while(text.charCodeAt(next)<=32)next++;
    if(text.charCodeAt(next)!==58)continue;
    const name=text.slice(start+1,i);
    const key=name.includes('\\')?JSON.parse(text.slice(start,i+1)):name;
    if(key==='motionData')motionFields++;
    const keys=names[depth],offset=offsets[depth];
    if(keys.get(key)===offset)throw new Error('Duplicate simulator output key.');
    keys.set(key,offset);
  }
  return motionFields;
}

/** Decode only the pinned GlobalSim binary worker's metadata. Capture
 * verification and historical workers retain the Python evidence gate. */
function parseMetadata(bytes:Uint8Array){
  const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
  const reply=JSON.parse(text);
  if(!reply||typeof reply!=='object'||Array.isArray(reply))throw new Error('Invalid simulator reply.');

  const motionFields=validateUniqueKeys(text);
  if('error' in reply)throw new Error(String(reply.error));
  if('frames' in reply||'_binary_frames' in reply||'_binary_metadata' in reply)throw new Error('Duplicate binary frames or metadata.');
  if(reply.decisionTrace?.schema!==COMPACT_TRACE_SCHEMA)throw new Error('Expected compact simulator decisions.');
  return {reply,motionFields};
}
export function decodeSandboxReply(bytes:Uint8Array){
  return parseMetadata(bytes).reply;
}

const motionKey=Buffer.from('"motionData":"');
/** The compact worker writes one long unescaped, canonical base64 value.
 * Parse the surrounding JSON once. Only the unique decisionTrace field may
 * be detached. expandTrace checks its length and round-trips every byte
 * before we return anything, so invalid UTF-8, escapes or controls cannot
 * be smuggled through the detached string. Other layouts use full JSON. */
export function decodeSandboxTrace(bytes:Buffer,runners:number,scratch?:number[][]){
  const key=bytes.indexOf(motionKey);
  if(key>0&&(bytes[key-1]===44||bytes[key-1]===123)){
    const start=key+motionKey.length,end=bytes.indexOf(34,start);
    if(end>start&&!bytes.subarray(start,end).includes(92)){
      const metadata=Buffer.concat([bytes.subarray(0,start),bytes.subarray(end)]);
      const {reply,motionFields}=parseMetadata(metadata);
      if(motionFields===1&&reply.decisionTrace.motionData===''){
        // latin1 preserves the numeric value of every byte. Only ASCII
        // base64 can pass the compact decoder's exact encoding check.
        reply.decisionTrace.motionData=bytes.toString('latin1',start,end);
        const trace=expandTrace(reply.decisionTrace,runners,scratch);
        return {modeled:reply,trace};
      }
    }
  }
  const modeled=decodeSandboxReply(bytes);
  return {modeled,trace:expandTrace(modeled.decisionTrace,runners,scratch)};
}
