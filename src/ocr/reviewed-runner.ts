import type {ReferenceData} from '../data/reference';
import {aptitudeGroups,defaultAptitudes} from '../sandbox/aptitudes';
import {blankUma,type UmaBuild} from '../sandbox/model';
import {withOwnUnique} from '../sandbox/editor';
import type {ImportResult,RecognizedSkill} from './recognition';

/** Convert the user's reviewed result into the same runner for either editor. */
export function reviewedRunner(result:ImportResult,kept:RecognizedSkill[],reference:ReferenceData):UmaBuild{
  const cardId=result.cardId;
  if(!cardId)throw new Error('Choose an outfit first.');
  const charaId=Math.floor(cardId/100);
  const aptitudes=defaultAptitudes(cardId);
  for(const group of aptitudeGroups)for(const [key,label] of group.keys){
    const grade=result.aptitudes[label];
    if(grade&&/^[GFEDCBAS]$/.test(grade))aptitudes[key]=grade as typeof aptitudes[typeof key];
  }
  return withOwnUnique({...blankUma(),cardId,charaId,name:reference.metadata.characters[charaId]??'Imported Uma',
    stats:{...result.stats},aptitudes,skills:kept.map(({id,level})=>({id,level}))},reference);
}
