import type {OcrLine} from './recognition';
import type {SelectionReading} from './selection';
import {components,type Pixels,type Box} from './layout';

/** The width of the offer card sets the scale, even for cropped or letterboxed captures. */
export type Crop=Box&{ink:'name'|'points'|'light'|'price'};
export interface ShopCard {title:Crop;hint?:Crop;discount?:Crop;price:Crop}
export interface SelectionScreen {points?:Crop;obtained:Crop[];cards:ShopCard[]}
function box(x:number,y:number,width:number,height:number,ink:Crop['ink']):Crop{
  return {x:Math.round(x),y:Math.round(y),width:Math.round(width),height:Math.round(height),ink};
}

// The separator under a skill name moves with the game's text size.
function nameBox(image:Pixels,x:number,y:number,u:number){
  const {width,data}=image;
  let bottom=y-.052*u,best=27;
  const gap=Math.max(2,Math.round(.007*u));
  for(let j=Math.max(gap,Math.round(y-.073*u));j<y-.018*u;j++){
    let score=0;
    for(let i=0;i<48;i++){
      const k=(j*width+Math.round(x+u*(-.773+i*.0107)))*4;
      const delta=[0,1,2].map(c=>Math.min(data[k+c+gap*width*4]-data[k+c],data[k+c-gap*width*4]-data[k+c]));
      if(Math.max(...delta)>17)score++;
    }
    if(score>best){best=score;bottom=j;}
  }
  return box(x-.786*u,bottom-.063*u,.535*u,.059*u,'name');
}

export function findSelection(image:Pixels):SelectionScreen|undefined{
  const {width,data}=image;
  const green=components(image,(r,g,b)=>g>37&&g>r*1.15&&g>b*2&&g-b>26&&r>g*.36);
  const buttons=green.filter(b=>b.width>=14&&b.width<width*.105&&b.height/b.width>.8&&b.height/b.width<1.27);
  const cards:ShopCard[]=[];
  const anchors:{scale:number;column:number}[]=[];
  for(const b of buttons){
    const x=b.x+b.width/2,y=b.y+b.height/2;
    // Locate the minus sign across from the green plus. Its center is much
    // more reliable than the edges of a darkened or compressed button.
    const rough=b.width/.063;
    if(x<rough*.70||y<rough*.086)continue;
    let min=width,max=0,contrast=0;
    for(let i=Math.round(x-.23*rough);i<x-.166*rough;i++){
      const at=(v:number)=>data[(Math.round(y+rough*v)*width+i)*4+1];
      const base=(at(-.013)+at(.017))/2;
      if(base<60||base>196)continue;
      if(base-Math.min(at(.001),at(.004),at(.006))>base*.29){min=Math.min(min,i);max=i;contrast++;}
    }
    if(contrast<rough*.008||contrast>rough*.038)continue;
    const u=(x-(min+max)/2)/.198;
    if(Math.abs(u/rough-1)>.15||x<.79*u||y<.091*u)continue;
    const rect=(dx:number,dy:number,w:number,h:number,ink:Crop['ink'])=>box(x+dx*u,y+dy*u,w*u,h*u,ink);
    const title=nameBox(image,x,y,u);
    const price=rect(-.147,-.022,.096,.057,'price');
    // A row can be cut off below its price. Only the title and controls are needed.
    let orange=0,pixels=0;
    for(let j=Math.max(0,Math.round(y-u*.12));j<y-u*.025;j++){
      for(let i=Math.round(x-.185*u);i<x-.013*u;i++){
        const q=(j*width+i)*4;
        if(data[q]>213&&data[q+1]>104&&data[q+1]<178&&data[q+2]<102)orange++;
        pixels++;
      }
    }
    const badge=orange>pixels*.21;
    const hint=badge?rect(-.047,-.103,.026,.031,'light'):undefined;
    const discount=badge?rect(-.166,-.072,.041,.030,'light'):undefined;
    cards.push({title,price,hint,discount});
    anchors.push({scale:u,column:x});
  }
  if(!cards.length)return;
  // Prefer the recurring column of purchase controls over stray green icons.
  const groups=anchors.map(({scale,column})=>({
    scale,column,controls:cards.filter(c=>Math.abs(c.title.x+scale*.786-column)<scale*.04&&Math.abs(c.title.width/scale-.535)<.035)
  }));
  const {scale,column,controls}=groups.sort((a,b)=>b.controls.length-a.controls.length)[0];
  const header=green.find(b=>Math.abs(b.width/scale-.233)<.026&&Math.abs(b.x-column+scale*.52)<scale*.035
    &&b.height/b.width>.12&&b.height/b.width<.21&&b.y>0&&b.y<controls[0].title.y);
  const points=header?box(header.x+header.width/2+scale*.136,header.y+header.height/2-scale*.029,.226*scale,.059*scale,'points'):undefined;
  const obtained:Crop[]=[];
  if(header){
    for(const b of components(image,(r,g,b)=>r>190&&g<105&&b>69&&b<180)){
      const y=b.y+b.height/2;
      if(Math.abs(b.x+b.width/2-column+.099*scale)>.022*scale||b.width/scale<.09||b.width/scale>.15||
          y<header.y||y>controls[0].title.y)continue;
      if(!obtained.some(c=>Math.abs(c.y-y+.11*scale)<.07*scale))
        obtained.push(nameBox(image,column,y,scale));
    }
  }
  return {cards:controls,points,obtained};
}

export const lineHeight=92;
export const sheetWidth=870;
/** Dark on white for Tesseract. Card names can be dimmed. Hint text is
 * white on orange and the point counter uses orange on white. */
export function selectionSheet(image:Pixels,crops:Crop[]){
  const width=sheetWidth,height=lineHeight*crops.length;
  const data=new Uint8ClampedArray(width*height*4).fill(255);
  for(const [n,crop] of crops.entries()){
    const scale=Math.min((width-36)/crop.width,69/crop.height);
    const start=Math.round((width-crop.width*scale)/2);
    for(let j=0;j<Math.round(crop.height*scale);j++){
      const y=crop.y+Math.floor(j/scale);
      if(y<0||y>=image.height)continue;
      for(let i=0;i<Math.round(crop.width*scale);i++){
        const x=crop.x+Math.floor(i/scale);
        if(x<0||x>=image.width)continue;
        const k=(y*image.width+x)*4,r=image.data[k],g=image.data[k+1],b=image.data[k+2];
        const ink=crop.ink==='light'?b>145&&g>191&&r>193:
          crop.ink==='points'?r>203&&r>g*1.20&&g>b*1.27&&b<159:
          r<202&&r>g*1.095&&r>b*1.18&&g<134;
        if(ink){
          const k2=((n*lineHeight+11+j)*width+start+i)*4;
          data[k2]=data[k2+1]=data[k2+2]=0;
        }
      }
    }
  }
  return {width,height,data};
}

/** Keep the origin of each title, price and badge together even if OCR skips
 * a line. A cropped header is never interpreted as a zero balance. */
export async function readSelection(image:Pixels,layout:SelectionScreen,index:number,
  read:(sheet:ReturnType<typeof selectionSheet>,digits:boolean)=>Promise<OcrLine[]>):Promise<SelectionReading>{
  const map=new Map<Crop,string>();
  async function recognize(crops:Crop[],digits:boolean){
    for(let start=0;start<crops.length;start+=36){
      const set=crops.slice(start,start+36);
      const lines=await read(selectionSheet(image,set),digits);
      for(const [i,crop] of set.entries()){
        const parts=lines.filter(l=>Math.floor((l.bbox.y0+l.bbox.y1)/2/lineHeight)===i)
          .filter(l=>digits||l.confidence>=35).sort((a,b)=>a.bbox.x0-b.bbox.x0);
        if(digits&&parts.length!==1)continue;
        if(crop.ink==='points'&&(!parts.length||parts[0].confidence<55))continue;
        map.set(crop,parts.map(l=>l.text.trim()).join(' ').trim());
      }
    }
  }
  await recognize([...layout.obtained,...layout.cards.map(c=>c.title)],false);
  await recognize([layout.points,...layout.cards.flatMap(c=>[c.price,c.hint,c.discount])].filter((c):c is Crop=>!!c),true);
  function number(crop?:Crop){
    const s=crop&&map.get(crop)?.replace(/\s/g,'');
    if(s&&/^\d{1,5}$/.test(s))return Number(s);
  }
  return {image:index,points:number(layout.points),obtained:layout.obtained.map(c=>map.get(c)??''),
    rows:layout.cards.map(c=>({text:map.get(c.title)??'',price:number(c.price),badge:!!c.hint,
      level:number(c.hint),discount:number(c.discount)}))};
}
