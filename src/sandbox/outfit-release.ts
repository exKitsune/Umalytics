import {catalog as fallback} from '../data/catalog';

import {outfitAvailableFrom} from '../data/installed-master';

const releases:Readonly<Record<string,string|null>>=fallback.outfitGlobalReleases;

/** Prefer the Global banner date. A live Global evolution can fill a missing date. */
export function isOutfitReleased(cardId:number,asOf:Date|string=new Date()):boolean {
  const release=releases[String(cardId)],date=typeof asOf==='string'?new Date(asOf):asOf;
  if(!Number.isFinite(date.getTime()))return false;
  if(release)return release<=date.toISOString().slice(0,10);
  const from=outfitAvailableFrom(cardId);
  return Number.isSafeInteger(from)&&from>0&&from*1000<=date.getTime();
}
