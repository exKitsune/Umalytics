import {ungzip} from 'pako';

async function read(url:string,message:string){
  const response=await fetch(url);
  if(!response.ok)throw new Error(message);
  if(response.body&&typeof DecompressionStream!=='undefined'){
    const json=response.body.pipeThrough(new DecompressionStream('gzip'));
    return new Response(json).json();
  }
  return JSON.parse(new TextDecoder().decode(ungzip(new Uint8Array(await response.arrayBuffer()))));
}

self.onmessage=async(event:MessageEvent)=>{
  try{
    const {url,referenceUrl}=event.data;
    const [saved,reference]=await Promise.all([
      read(url,'Saved analysis changed or was cleared.'),
      referenceUrl?read(referenceUrl,'Reference bundle is unavailable.'):undefined
    ]);
    self.postMessage({type:'complete',saved,referenceData:saved.referenceData??reference});
  }catch(error){self.postMessage({type:'error',error:String(error)});}
};
