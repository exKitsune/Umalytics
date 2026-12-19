import {api} from './api';
import {libraryDatabase, type LibraryEntry} from './library';

export type DesktopSummary = Omit<LibraryEntry,'remoteId'|'race'|'title'> & {title?:string;filename:string};
export function desktopEntry({id,filename,title,...rest}:DesktopSummary):LibraryEntry {
  return {...rest,id:id.startsWith('local-')?id:`capture-${id}`,remoteId:id,title:title??filename};
}

export interface DeletedRace {
  token:string;
  deletedAt:string;
  entry:LibraryEntry;
}
type Snapshot<T=LibraryEntry>={items:{entry:T;token:string;deletedAt:string}[];revision:string;unreadable?:number};
const endpoint='races/recycle-bin';

// A browser move must either update both stores or leave both unchanged.
// Keep migration's acknowledged delete separate from a user's removal.
async function transaction<T>(mode:IDBTransactionMode, run:(
  races:IDBObjectStore, bin:IDBObjectStore, done:(value:T)=>void, fail:(why:string)=>void
)=>void):Promise<T>{
  const database=await libraryDatabase();
  return new Promise((resolve,reject)=>{
    const tx=database.transaction(['races','recycle'],mode);
    let value:T, failure:Error|undefined;
    tx.oncomplete=()=>resolve(value);
    tx.onabort=()=>reject(failure??tx.error??new Error('Library update interrupted.'));
    run(tx.objectStore('races'),tx.objectStore('recycle'),v=>value=v,why=>{
      failure=new Error(why);
      tx.abort();
    });
  });
}

// A null session is the standalone browser viewer. A disconnected desktop
// must never silently switch to the browser's unrelated library.
export type Session={csrfToken?:string}|null;
function token(session:NonNullable<Session>){
  if(!session.csrfToken)throw new Error('Reconnect to the desktop library and try again.');
  return session.csrfToken;
}

export type BinDays=0|30;
const month=30*24*60*60*1000;

// Serialize the preference and expiry with browser moves/restores, including
// across tabs. Key cursors avoid reading the full replay payloads.
export async function browserBinRetention(days?:BinDays):Promise<BinDays>{
  const db=await libraryDatabase();
  return new Promise((resolve,reject)=>{
    const tx=db.transaction(['recycle','preferences'],'readwrite');
    const prefs=tx.objectStore('preferences');
    let saved:BinDays=0;
    tx.oncomplete=()=>resolve(saved);
    tx.onabort=()=>reject(tx.error??new Error('Unable to update the Recycle Bin.'));
    if(days!==undefined)prefs.put(days,'recycleBinDays');
    const read=prefs.get('recycleBinDays');
    read.onsuccess=()=>{
      if(read.result!==30)return;
      saved=30;
      const bin=tx.objectStore('recycle');
      const cutoff=new Date(Date.now()-month).toISOString();
      const cursor=bin.index('deletedAt').openKeyCursor(IDBKeyRange.upperBound(cutoff));
      cursor.onsuccess=()=>{
        const row=cursor.result;
        if(!row)return;
        const stamp=row.key;
        if(typeof stamp==='string'&&Number.isFinite(Date.parse(stamp))&&new Date(stamp).toISOString()===stamp){
          bin.delete(row.primaryKey);
        }
        row.continue();
      };
    };
  });
}

export async function recycleRace(entry:LibraryEntry,session:Session):Promise<string>{
  if(session){
    if(!entry.remoteId)throw new Error('Wait for the desktop library to finish importing your races.');
    const result=await api<{token:string}>(endpoint,{action:'move',id:entry.remoteId,sha256:entry.sha256},token(session));
    return result.token;
  }
  return transaction('readwrite',(races,bin,done,fail)=>{
    const read=races.get(entry.id);
    read.onsuccess=()=>{
      if(!read.result)return fail('This race is no longer in the library.');
      const item={token:crypto.randomUUID(),deletedAt:new Date().toISOString(),entry:read.result};
      bin.add(item);
      races.delete(entry.id);
      done(item.token);
    };
  });
}

export async function readBin(session:Session):Promise<Snapshot>{
  if(session){
    const data=await api<Snapshot<DesktopSummary>>(endpoint,{action:'list'},token(session));
    return {...data,items:data.items.map(item=>({...item,entry:desktopEntry(item.entry)}))};
  }
  await browserBinRetention();
  return transaction('readonly',(_,bin,done)=>{
    const items:DeletedRace[]=[];
    const cursor=bin.openCursor();
    cursor.onsuccess=()=>{
      const row=cursor.result;
      if(!row){
        const revision=items.map(i=>i.token).join(',');
        items.sort((a,b)=>b.deletedAt.localeCompare(a.deletedAt));
        done({items,revision});
        return;
      }
      const {token,deletedAt,entry:{race,...entry}}=row.value as DeletedRace;
      if(race)Object.assign(entry,{courseId:race.courseId,distance:race.distance,racedAt:race.racedAt,
        raceMode:race.raceMode,conditions:race.conditions,courseIdentity:race.courseIdentity});
      items.push({token,deletedAt,entry});
      row.continue();
    };
  });
}

export async function restoreRace(key:string,session:Session):Promise<LibraryEntry>{
  if(session){
    const data=await api<{entry:DesktopSummary}>(endpoint,{action:'restore',token:key},token(session));
    return desktopEntry(data.entry);
  }
  return transaction('readwrite',(races,bin,done,fail)=>{
    const read=bin.get(key);
    read.onsuccess=()=>{
      if(!read.result)return fail('This race is no longer in the Recycle Bin.');
      const entry:LibraryEntry=read.result.entry;
      const live=races.get(entry.id);
      live.onsuccess=()=>{
        if(live.result)return fail('This race is already in the library. Both copies have been kept.');
        races.add(entry);
        bin.delete(key);
        done(entry);
      };
    };
  });
}

export async function discardRace(target:{token:string}|{revision:string},session:Session):Promise<void>{
  const action='token' in target?'purge':'empty';
  if(session){
    await api(endpoint,{action,confirm:action,...target},token(session));
    return;
  }
  return transaction('readwrite',(_,bin,done,fail)=>{
    if('token' in target){bin.delete(target.token);done();return;}
    const keys=bin.getAllKeys();
    keys.onsuccess=()=>{
      if(keys.result.join(',')!==target.revision)return fail('The Recycle Bin changed. Review its contents again.');
      bin.clear();
      done();
    };
  });
}
