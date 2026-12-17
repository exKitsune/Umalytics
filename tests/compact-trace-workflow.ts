import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {decodeSandboxReply,decodeSandboxTrace} from '../scripts/sandbox-reply';
import {expandTrace} from '../src/simulation/compact-trace';
const fixture=JSON.parse(execFileSync('python',['tests/globalsim/test_compact_trace.py','--fixture'],{encoding:'utf8',windowsHide:true}));
const original=structuredClone(fixture.wire),trace=expandTrace(fixture.wire);
assert.deepEqual(trace.motion,fixture.motion);assert.deepEqual(trace.events,fixture.events);assert.deepEqual(trace.motionColumns,fixture.columns);
assert.deepEqual(fixture.wire,original);assert.equal(expandTrace(fixture.wire),trace);assert.equal(expandTrace(trace),trace);
const changes=[(v:any)=>v.motionCount=true,(v:any)=>v.motionData=v.motionData.slice(0,-4),(v:any)=>v.motionData='!'.repeat(v.motionData.length),
 (v:any)=>v.motionIndices.reverse(),(v:any)=>v.events[0][8]=99,(v:any)=>v.events[0][8]=true,(v:any)=>v.events[0][0]=1.5,(v:any)=>v.events[0][7]=true,(v:any)=>v.states=[],
 (v:any)=>v.states[0][0]=0,(v:any)=>v.states[1][0]=2,(v:any)=>v.states[1][1]=.25,(v:any)=>v.states[1][2]=1,
 (v:any)=>v.states[0][5]=2,(v:any)=>v.observations=6,(v:any)=>v.complete=false];
for(const change of changes){const packet=structuredClone(fixture.wire);change(packet);assert.throws(()=>expandTrace(packet),/Invalid compact/);}
// The headless compact path bypasses Python JSON decoding for synthetic
// jobs. Check its evidence boundary, including escaped duplicate names.
const decode=(s:string)=>decodeSandboxReply(Buffer.from(s));
const body={decisionTrace:original,results:[{label:'" } [ \\ :',empty:[]},{empty:[]}]};
assert.deepEqual(decode(JSON.stringify(body)),body);
const decoded=(bytes:Buffer)=>decodeSandboxTrace(bytes,1);
const document=JSON.stringify(body),encoded=original.motionData;
for(const other of [body,{...body,extra:{motionData:'unused'}},{...body,title:'中山'}]){
  const bytes=Buffer.from(JSON.stringify(other));
  assert.deepEqual(decoded(bytes).modeled,other);
  assert.deepEqual(decoded(bytes).trace.motion,fixture.motion);
}
assert.deepEqual(decoded(Buffer.from(document.replace(encoded,'\\u'+encoded.charCodeAt(0).toString(16).padStart(4,'0')+encoded.slice(1)))).modeled,body);
for(const byte of [0,10,34,92,127,128,255]){
  const bytes=Buffer.from(document);bytes[bytes.indexOf(encoded)]=byte;
  assert.throws(()=>decoded(bytes));
}
assert.throws(()=>decoded(Buffer.from(document.replace('"motionData":','"motion\\u0044ata":"duplicate","motionData":'))),/Duplicate/);
assert.throws(()=>decoded(Buffer.from(document.replace(encoded,encoded.slice(0,-4)))),/Invalid compact/);
for(const invalid of ['{"key":{"key":2},"key":3}','{"a":[{},{"a":1,"a":2}]}','{"x":0,"x":1}','{"x":0,"\\u0078":1}','{"x":[{"n":1,"n":2}]}']){
  assert.throws(()=>decode(invalid),/Duplicate/);
}
assert.throws(()=>decodeSandboxReply(new Uint8Array([255])));
assert.throws(()=>decode('{"decisionTrace":{}}'),/compact/);
assert.throws(()=>decode(JSON.stringify({...body,frames:[]})),/Duplicate/);
assert.throws(()=>expandTrace(fixture.wire,2),/Invalid compact/);
for(const [column,value] of [[0,.5],[2,1],[3,0],[15,1],[20,-1],[21,Infinity]]){
  const raw=Buffer.from(original.motionData,'base64');
  raw.writeDoubleLE(value,8*original.motionIndices.indexOf(column));
  assert.throws(()=>expandTrace({...original,motionData:raw.toString('base64')},1),/Invalid compact/);
}
const scratch:number[][]=[];
const firstRow=expandTrace(original,1,scratch).motion[0];
const next=structuredClone(original);
next.states[0][next.stateIndices.indexOf(29)+3]=0;
const second=expandTrace(next,1,scratch);
assert.equal(firstRow,second.motion[0]);
assert.equal(firstRow[29],0);
assert.equal(trace.motion[0][29],1,'The non-borrowed cache remains immutable');
assert.deepEqual(second.motion,expandTrace(next,1).motion);
console.log('Compact trace: Python/browser agreement, exact state boundaries, immutability and malformed-packet rejection passed.');
