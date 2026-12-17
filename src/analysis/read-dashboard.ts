import {ungzip} from 'pako';

export async function readDashboardBytes(url:string,message:string){
  const response=await fetch(url);
  if(!response.ok)throw new Error(message);
  if(response.body&&typeof DecompressionStream!=='undefined'){
    const json=response.body.pipeThrough(new DecompressionStream('gzip'));
    return new Uint8Array(await new Response(json).arrayBuffer());
  }
  return ungzip(new Uint8Array(await response.arrayBuffer()));
}

export async function readDashboard(url:string,message:string){
  return JSON.parse(new TextDecoder().decode(await readDashboardBytes(url,message)));
}
