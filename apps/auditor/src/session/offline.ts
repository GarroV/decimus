/** Explicit prepared entry: private snapshots in IDB, never in shared HTTP caches. */
import type { Catalogue } from "../domain/schemas";
import type { ServerSnapshot } from "../api/stand";
import type { CaptureData } from "../features/capture/contracts";
export type PreparedIdentity={actorId:string;tenantId:string};
export type PreparedContract={shell:number;snapshot:number;catalogue:string;rules:string};
export type Prepared={version:1;catalogue:Catalogue;server:ServerSnapshot;capture:CaptureData;lang:string;
  lifecycle?:{identity:PreparedIdentity;contract:PreparedContract;locked?:boolean}};
/** Unknown includes unavailable storage and a missing capture adapter. Never infer empty. */
export type PendingSummary="empty"|"pending"|"unknown";
export type PendingSummaryPort=(runId:string)=>Promise<PendingSummary>;
export type LifecycleReason="ready"|"identity"|"legacy"|"locked"|"incompatible"|"pending"|"unknown"|"missing";
export const sameIdentity=(a:PreparedIdentity,b:PreparedIdentity)=>
  !!a.actorId&&!!a.tenantId&&a.actorId===b.actorId&&a.tenantId===b.tenantId;
export function compatiblePrepared(a:PreparedContract,b:PreparedContract):boolean {
  return a.shell===b.shell&&a.snapshot===b.snapshot&&a.catalogue===b.catalogue&&a.rules===b.rules;
}
/** Legacy snapshots remain readable by the old API; scoped entry requires verified migration. */
export function preparedAccess(value:Prepared,identity:PreparedIdentity,contract:PreparedContract):LifecycleReason {
  const meta=value.lifecycle;
  if(!meta)return "legacy";
  if(!sameIdentity(meta.identity,identity))return "identity";
  if(meta.locked)return "locked";
  return compatiblePrepared(meta.contract,contract)?"ready":"incompatible";
}
export function lifecycleDecision(action:"logout"|"clear"|"update",pending:PendingSummary,confirmed=false):LifecycleReason {
  if(action==="logout")return pending==="empty"||confirmed?"ready":pending;
  return pending==="empty"?"ready":pending;
}
export const offlineId=()=>new URLSearchParams(location.search).get("offline");
async function database() {
  return new Promise<IDBDatabase>((resolve,reject)=>{
    const r=indexedDB.open("decimus-prepared-v1",1);
    r.onupgradeneeded=()=>{r.result.createObjectStore("prepared");};
    r.onsuccess=()=>{resolve(r.result);};r.onerror=()=>{reject(r.error??new Error("storage"));};
  });
}
export async function prepared(id:string,value?:Prepared,identity?:PreparedIdentity):Promise<Prepared|null> {
  const db=await database();
  try {return await new Promise<Prepared|null>((resolve,reject)=>{
    const tx=db.transaction("prepared",value?"readwrite":"readonly");
    const store=tx.objectStore("prepared");
    const r=value?store.put(value,id):store.get(id);
    tx.oncomplete=()=>{const data=value??r.result as Prepared|undefined;
      const allowed=value||!data?.lifecycle||(identity&&sameIdentity(data.lifecycle.identity,identity));
      resolve(data?.version===1&&!data.lifecycle?.locked&&allowed?data:null);};
    tx.onabort=tx.onerror=()=>{reject(tx.error??new Error("storage"));};
  });}finally{db.close();}
}

export async function pendingSummary(runId:string,read?:PendingSummaryPort):Promise<PendingSummary> {
  try {const result=await read?.(runId);return result==="empty"||result==="pending"?result:"unknown";}
  catch {return "unknown";}
}
/** Read and authorize before returning private payloads to the session. */
export async function preparedFor(id:string,identity:PreparedIdentity,contract:PreparedContract):Promise<Prepared|null> {
  const value=await prepared(id,undefined,identity);
  return value&&preparedAccess(value,identity,contract)==="ready"?value:null;
}
/** Caller supplies a fresh server-authorized run; no stored credential can unlock another run. */
export async function restorePrepared(id:string,identity:PreparedIdentity,contract:PreparedContract,runId:string):Promise<boolean> {
  const db=await database();
  try{return await new Promise<boolean>((resolve,reject)=>{
    const tx=db.transaction("prepared","readwrite"),store=tx.objectStore("prepared"),r=store.get(id);
    let restored=false;
    r.onsuccess=()=>{
      const current=r.result as Prepared|undefined;
      if(!current||current.capture.run_id!==runId||current.capture.checklist_version!==contract.rules)return;
      if(current.lifecycle&&!sameIdentity(current.lifecycle.identity,identity))return;
      if(current.lifecycle&&!compatiblePrepared(current.lifecycle.contract,contract))return;
      store.put({...current,lifecycle:{identity,contract,locked:false}},id);restored=true;
    };
    tx.oncomplete=()=>{resolve(restored);};
    tx.onabort=tx.onerror=()=>{reject(tx.error??new Error("storage"));};
  });}finally{db.close();}
}
/** No capture store is ever deleted. Lock and clear are atomic against this snapshot. */
export async function changePrepared(id:string,identity:PreparedIdentity,action:"logout"|"clear",
  read?:PendingSummaryPort,confirmed=false):Promise<LifecycleReason> {
  const value=await prepared(id,undefined,identity);
  if(!value)return "missing";
  if(!value.lifecycle)return "legacy";
  if(!sameIdentity(value.lifecycle.identity,identity))return "identity";
  const originalContract=value.lifecycle.contract;
  const decision=lifecycleDecision(action,await pendingSummary(value.capture.run_id,read),confirmed);
  if(decision!=="ready")return decision;
  const db=await database();
  try {return await new Promise<LifecycleReason>((resolve,reject)=>{
    const tx=db.transaction("prepared","readwrite"),store=tx.objectStore("prepared"),r=store.get(id);
    let result:LifecycleReason="missing";
    r.onsuccess=()=>{
      const current=r.result as Prepared|undefined;
      if(!current)return;
      if(!current.lifecycle||!sameIdentity(current.lifecycle.identity,identity)){result="identity";return;}
      // Do not apply a stale pending check to a replaced snapshot.
      if(current.capture.run_id!==value.capture.run_id||!compatiblePrepared(current.lifecycle.contract,originalContract)){
        result="incompatible";return;
      }
      if(action==="clear")store.delete(id);
      else store.put({...current,lifecycle:{...current.lifecycle,locked:true}},id);
      result="ready";
    };
    tx.oncomplete=()=>{resolve(result);};
    tx.onabort=tx.onerror=()=>{reject(tx.error??new Error("storage"));};
  });}finally{db.close();}
}
