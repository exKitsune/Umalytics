import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import type {ReferenceData} from '../src/data/reference';
import {changeOutfit,customRunner,learn,priceSteps,removeOffer} from '../src/data/advisor-custom';
import {applySelection,mergeSelection,selectionReady,type SelectionReading} from '../src/ocr/selection';
import {findSelection,readSelection,lineHeight} from '../src/ocr/selection-layout';

const ref={metadata:JSON.parse(readFileSync('public/data/metadata.json','utf8'))} as ReferenceData;
const sky={text:'Sky-High Teio Step',badge:true,level:1,discount:10,price:180};
const pages:SelectionReading[]=[
  {image:0,points:3026,obtained:['A Kiss for Courage'],rows:[
    {text:'Red Shift/LP1211-M',badge:true,level:1,price:180},sky]},
  {image:1,obtained:[],rows:[sky,
    {text:'Angling and Scheming',badge:true,discount:20,price:160},
    {text:'Right-Handed O',badge:true,level:1,price:81}]},
  {image:2,points:3026,obtained:[],rows:[
    {text:'Corner Recovery ©',badge:true,level:1,price:153},
    {text:'Rushing Gale!',badge:true,level:3,discount:30,price:289},
    {text:'Straightaway Acceleration',badge:false,price:170}]}
];
const review=mergeSelection(pages,ref,false);
assert.equal(review.outfit,100402);
assert.equal(review.points,3026);
assert.ok(selectionReady(review));
assert.deepEqual(review.rows[1].sources,[0,1]);
assert.deepEqual(review.rows.map(r=>[r.id,r.hint]),[
  [900041,1],[900031,1],[900201,2],[200012,1],[200352,1],[200371,3],[200372,0]
]);
const d=customRunner(ref);
changeOutfit(d,review.outfit!,ref,false); // OCR keeps exactly the reviewed offers.
d.uma.stats.speed=1420;
assert.equal(applySelection(d,review).size,0);
assert.equal(d.budget,3026);
assert.equal(d.uma.stats.speed,1420);
assert.equal(d.offers.length,6);
assert.equal(applySelection(d,review).size,0);
assert.equal(d.offers.length,6);
const chain=d.offers.find(o=>o.id===200371)!;
assert.deepEqual(priceSteps(d,chain).map(s=>[s.id,s.price]),[[200372,170],[200371,119]]);
chain.white=2;
removeOffer(d,chain.id);
assert.deepEqual(chain,{id:200372,hint:2,white:0});
assert.deepEqual(priceSteps(d,chain).map(s=>s.price),[136]);
const upgrade=mergeSelection([{...pages[2],rows:[pages[2].rows[1]],points:undefined}],ref,false);
d.budget=500;
assert.equal(applySelection(d,upgrade).size,1); // 255 SP for this draft vs 289 in the capture
assert.equal(d.budget,500);
const gold=d.offers.find(o=>o.id===200371)!;
assert.equal(gold.white,2);
learn(d,200372);
assert.deepEqual(priceSteps(d,gold).map(s=>s.price),[119]);
removeOffer(d,200371);
assert.ok(!d.offers.some(o=>o.id===200372||o.id===200371));

const conflict=mergeSelection([pages[0],{...pages[1],points:302,rows:[{...sky,level:2,discount:20,price:160}]}],ref,false);
assert.equal(conflict.points,undefined);
assert.equal(conflict.rows[1].hint,undefined);
assert.ok(!selectionReady(conflict));
conflict.points=3026;
assert.ok(!selectionReady(conflict));
conflict.rows[1].hint=1;
assert.ok(selectionReady(conflict));
const partial=mergeSelection([{image:0,points:0,obtained:[],rows:[
  {...sky,level:undefined,discount:undefined,price:160},
  {text:'Angling and Scheming',badge:true,level:1,discount:30},
  {text:'???',badge:false}
]}],ref,true);
assert.equal(partial.rows[0].hint,1); // single unambiguous price with Fast Learner
assert.equal(partial.rows[1].hint,undefined);
assert.equal(partial.rows[2].id,undefined);
assert.ok(!selectionReady(partial));
partial.rows[1].include=partial.rows[2].include=false;
assert.ok(selectionReady(partial));
d.fast=true;
assert.equal(applySelection(d,partial).size,0);
assert.equal(d.budget,0);

// A synthetic row tests the image landmarks and the fixed OCR line mapping
// without storing any screenshot or requiring the OCR runtime.
const width=1040,height=460,data=new Uint8ClampedArray(width*height*4).fill(255);
function rect(x:number,y:number,w:number,h:number,r:number,g:number,b:number){
  for(let j=y;j<y+h;j++)for(let i=x;i<x+w;i++)data.set([r,g,b,255],(j*width+i)*4);
}
rect(415,24,231,36,159,209,39);
rect(899,277,62,66,115,193,0);
assert.equal(findSelection({width,height,data}),undefined);
rect(703,277,60,66,146,143,153);
rect(723,311,23,6,75,39,19);
assert.equal(findSelection({width,height,data})?.cards[0]?.hint,undefined);
rect(738,206,192,65,255,146,27);
const layout=findSelection({width,height,data})!;
assert.equal(layout.cards.length,1);
assert.ok(layout.points&&layout.cards[0].hint);
const page=await readSelection({width,height,data},layout,2,async (_,digits)=>
  (digits?['3026','160','','20']:['Angling and Scheming']).flatMap((text,i)=>text?[{
    text,confidence:98,bbox:{x0:20,x1:90,y0:i*lineHeight+20,y1:i*lineHeight+60},words:[]
  }]:[]));
assert.equal(page.points,3026);
assert.equal(page.rows[0].level,undefined);
assert.equal(page.rows[0].discount,20);
assert.equal(mergeSelection([page],ref,false).rows[0].hint,2);
console.log('Advisor skill selection checks passed.');
