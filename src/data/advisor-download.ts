export const opponentProvider='\u0048akuraku';

export type SkillAvailability='supported'|'condition'|'effect'|'unavailable'|'unknown';

export function availabilityLabel(status?:SkillAvailability){
  switch(status){
    case 'supported':return 'Now supported';
    case 'condition':return 'Unsupported activation rule';
    case 'effect':return 'Unsupported effect or targeting';
    case 'unknown':return 'Missing definition';
    default:return 'Unavailable in this simulator';
  }
}

export function skippedSkills(counts:Record<number,number>,status?:Record<number,SkillAvailability>){
  return Object.entries(counts)
    .map(([key,count])=>({id:Number(key),count,status:status?.[Number(key)]}))
    .filter(row=>Number.isSafeInteger(row.id)&&row.id>0&&Number.isSafeInteger(row.count)&&row.count>0)
    .sort((a,b)=>b.count-a.count||a.id-b.id);
}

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
