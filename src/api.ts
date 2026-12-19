import type { RaceCategory } from './data/types';
export interface CollectionSettings { recycleBinDays:0|30; schemaVersion: number; collectionEnabled: boolean; openAdvisor?: boolean; focusOnCareerEnd?: boolean; categories: Record<RaceCategory, boolean>; anonymizeExports?: boolean; exportDirectory?: string | null; downloadsDirectory?: string }
export interface CertificateStatus { exists: boolean; trusted: boolean; sha256?: string; sha1?: string; subject?: string; expiresAt?: string; replacedLegacy?: boolean; identityMode?: 'hostname-only'|'legacy'; keyProtection?: string|null }
export interface UpdateStatus {
  phase:string; currentVersion?:string; availableVersion:string|null; canInstall?:boolean;
  collectorChanged?:boolean; gameActive?:boolean; reopenGameRequired?:boolean;
  checkedAt?:string|null; nextCheckAt?:string|null; error?:string|null;
  canResume?:boolean;
  downloadStage?:'planning'|'transfer'|'retrying'|'paused'|'verifying';
  downloadBytes?:number; downloadTotal?:number; downloadReused?:number;
  downloadResumed?:number; downloadBytesPerSecond?:number;
}
export interface StorageOptimizationStatus {phase:'pending'|'waiting'|'running'|'complete'|'failed'|'stopped';stage:string;done:number;total:number;reclaimedBytes:number;skipped:number}
export interface Health { advisorOpen?:{career:string;revision:string;openAdvisor?:boolean;evolving?:boolean}|null; debugCapture?:{enabled:boolean;mode?:'permanent'|'30m'|null;sessionMinutes:number|null;expiresAt?:number|null}; storageOptimization?:StorageOptimizationStatus; installedRaceRevision?:string; analysisService?:boolean; analysisBackground?:{available?:boolean;running:boolean;checked:number;total:number;failed:number}; ok: boolean; app?: string; version?: string; mode: string; csrfToken?: string; proxy?: {state:string;port:number;error?:string;running?:boolean;listening?:boolean;gameConnected?:boolean;gameRunning?:boolean|null;activeGameConnections?:number;lastGameTrafficAt?:string|null}; certificate?: CertificateStatus; launchOption?:string; dataDirectory?:string; update?:UpdateStatus }
export const defaultSettings = (): CollectionSettings => ({schemaVersion:1,recycleBinDays:0,collectionEnabled:true,openAdvisor:true,focusOnCareerEnd:false,anonymizeExports:true,categories:{career:false,'team-trials':false,practice:true,'champions-meeting':true,'league-of-heroes':true,other:true}});
export class ApiError extends Error {constructor(message:string,readonly status:number){super(message);}}
export async function api<T>(path: string, body?: unknown, csrfToken?: string): Promise<T> {
  const response = await fetch(`/api/${path}`, { method: body === undefined ? 'GET' : 'POST', headers: body === undefined ? {} : {'Content-Type':'application/json','X-UmaTrace-CSRF':csrfToken ?? ''}, body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(body === undefined ? 15000 : path === 'advisor/refresh' || path === 'advisor/simulator-refresh' ? 600000 : 120000) });
  if (!response.ok) { const detail=await response.json().catch(()=>null); throw new ApiError(detail?.error??`Collector request failed (${response.status}).`,response.status); }
  if (!response.headers.get('content-type')?.includes('application/json')) throw new Error('Desktop collector is unavailable in this viewer.');
  return response.json();
}

export interface SavedExport { filename: string; path: string; revealed: boolean }
export interface Preferences { theme:'dark'|'light'; fontScale:number; courseAssignments:Record<string,number>; browserMigrationComplete:boolean; raceTags?:Record<string,string[]> }
export interface ImportReceipt { id:string; sha256:string; filename:string; receivedAt:string }
export async function saveDesktopExport(filename: string, content: string, csrfToken: string): Promise<SavedExport> {
  return api<SavedExport>('exports', {filename, content}, csrfToken);
}
export async function revealDesktop(target: 'data' | 'exports' | 'diagnostics', csrfToken: string): Promise<SavedExport> {
  return api<SavedExport>('reveal', {target}, csrfToken);
}

