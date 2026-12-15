export const opponentProvider='\u0048akuraku';

export type OpponentCache={
  event?:string;
  complete:boolean;
  local?:boolean;
  checkedAt?:string;
  retrieved?:string;
};

export function canUseSavedTeams(pool:OpponentCache|null|undefined,event:string){
  return !!event&&pool?.event===event&&!pool.local;
}

export function needsOpponentUpdate(pool:OpponentCache|null|undefined,now:number){
  // Keep an explicit import offline until the user switches to the public feed.
  if(pool?.local)return false;
  if(!pool?.complete)return true;
  // An unchanged manifest renews the check without changing the download date.
  const age=now-Date.parse(pool.checkedAt??pool.retrieved??'');
  return !Number.isFinite(age)||age<0||age>=24*60*60*1000;
}
