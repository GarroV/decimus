/** A separate, versioned draft. Never reads, overwrites or clears legacy drafts/queues. */
import { captureDraftSchema } from "./draftSchema";
import type { CaptureDraft } from "./model";
import type { Suggestion, CanonicalRecord } from "./contracts";
import type { WalkContext } from "../completion/model";
import type { PreparedIdentity, PendingSummary } from "../../session/offline";
export type ConflictSnapshot={record:CanonicalRecord;photos:{ref:string;blob:Blob}[]};
export type PendingCapture={draft:CaptureDraft;status:"pending"|"accepted"|"conflict"|"superseded";number?:number;
  conflicts?:ConflictSnapshot[];replacement?:{record:CanonicalRecord;requestId:string};
  resolution?:"keep_server"|"keep_local";reason?:"record"|"version"|"run"|"sealed"|"validation";
  ai?:{status:"pending"|"checked"|"no_support";suggestion?:Suggestion}};
const DB="decimus-react-capture-v1";
const volatile=new Map<string,CaptureDraft>();
const volatileWalks=new Map<string,WalkContext>();
export function hasCaptureLocks():boolean {return typeof navigator!=="undefined"&&"locks" in navigator;}
export function captureExclusive<T>(runId:string,work:()=>Promise<T>):Promise<T> {
  const locks=typeof navigator==="undefined"?undefined:(navigator as {locks?:LockManager}).locks;
  return locks?locks.request("decimus-capture-write:"+runId,work):work();
}
function open():Promise<IDBDatabase> {
  return new Promise((resolve,reject)=>{
    const request=indexedDB.open(DB,3);
    request.onupgradeneeded=()=>{
      if(!request.result.objectStoreNames.contains("drafts"))request.result.createObjectStore("drafts");
      if(!request.result.objectStoreNames.contains("outbox"))request.result.createObjectStore("outbox");
      if(!request.result.objectStoreNames.contains("walks"))request.result.createObjectStore("walks");
    };
    let blocked=false;
    request.onblocked=()=>{blocked=true;reject(new Error("capture-storage-blocked"));};
    request.onsuccess=()=>{if(blocked){request.result.close();return;}request.result.onversionchange=()=>{request.result.close();};resolve(request.result);};
    request.onerror=()=>{reject(request.error??new Error("capture-storage"));};
  });
}
export async function captureStorage(runId:string) {
  const db=await open();
  const writes=new Set<Promise<unknown>>();
  function track<T>(promise:Promise<T>):Promise<T> {
    writes.add(promise);void promise.then(()=>writes.delete(promise),()=>writes.delete(promise));return promise;
  }
  async function transaction<T>(mode:IDBTransactionMode,work:(store:IDBObjectStore)=>IDBRequest<T>,name="drafts"):Promise<T> {
    const perform=()=>new Promise<T>((resolve,reject)=>{
      const tx=db.transaction(name,mode);const result=work(tx.objectStore(name));
      tx.oncomplete=()=>{resolve(result.result);};
      tx.onerror=tx.onabort=()=>{reject(tx.error??new Error("capture-storage"));};
    });
    return mode==="readwrite"?track(captureExclusive(runId,perform)):perform();
  }
  return {
    runId,
    walk:async():Promise<WalkContext|null>=>{
      const raw:unknown=await transaction("readonly",store=>store.get(runId),"walks");
      if(raw===undefined)return null;
      if(!raw||typeof raw!=="object"||!("version" in raw)||raw.version!==1||!("runId" in raw)||raw.runId!==runId||!("identity" in raw)||!raw.identity)throw new Error("capture-walk-version");
      return raw as WalkContext;
    },
    saveWalk:async(context:WalkContext)=>{
      volatileWalks.set(runId,context);
      await transaction("readwrite",store=>store.put(context,runId),"walks");
      if(volatileWalks.get(runId)===context)volatileWalks.delete(runId);
      window.dispatchEvent(new Event("decimus:capture-delivery"));
    },
    async enqueue(draft:CaptureDraft):Promise<void> {
      // Blob, selected local IDs and intent commit together, before any transport.
      volatile.set(runId,draft);
      return track(captureExclusive(runId,()=>new Promise<void>((resolve,reject)=>{
        const tx=db.transaction(["drafts","outbox","walks"],"readwrite");
        let changed=false;
        const current=tx.objectStore("walks").get(runId);
        current.onsuccess=()=>{
          const walk=current.result as WalkContext|undefined;
          if(!walk||walk.phase!=="open"||walk.edition!==draft.edition||walk.identity.actorId!==draft.scope?.actorId||walk.identity.tenantId!==draft.scope.tenantId){changed=true;tx.abort();return;}
          tx.objectStore("drafts").put(draft,runId);
          tx.objectStore("outbox").put({draft,status:"pending"} satisfies PendingCapture,runId+":"+draft.clientId);
        };
        tx.oncomplete=()=>{if(volatile.get(runId)===draft)volatile.delete(runId);window.dispatchEvent(new Event("decimus:capture-delivery"));resolve();};
        tx.onabort=tx.onerror=()=>{reject(changed?new Error("changed"):tx.error??new Error("capture-storage"));};
      })));
    },
    async pending():Promise<PendingCapture[]> {
      return new Promise((resolve,reject)=>{
        const tx=db.transaction("outbox","readonly");
        const result=tx.objectStore("outbox").getAll();
        tx.oncomplete=()=>{resolve((result.result as PendingCapture[]).filter(x=>x.draft.runId===runId));};
        tx.onabort=tx.onerror=()=>{reject(tx.error??new Error("capture-storage"));};
      });
    },
    async acknowledge(value:PendingCapture):Promise<void> {
      return track(captureExclusive(runId,()=>new Promise<void>((resolve,reject)=>{
        const tx=db.transaction("outbox","readwrite");
        tx.objectStore("outbox").put(value,runId+":"+value.draft.clientId);
        tx.oncomplete=()=>{window.dispatchEvent(new Event("decimus:capture-delivery"));resolve();};
        tx.onabort=tx.onerror=()=>{reject(tx.error??new Error("capture-storage"));};
      })));
    },
    async load():Promise<CaptureDraft|null> {
      const value:unknown=await transaction("readonly",store=>store.get(runId));
      if(!value)return null;
      // A mismatching/corrupt draft remains untouched for recovery, never silently reset.
      const parsed=captureDraftSchema.parse(value);
      if(parsed.runId!==runId)throw new Error("capture-storage-invalid");
      return parsed;
    },
    save:async(draft:CaptureDraft)=>{
      volatile.set(runId,draft);
      const result=await transaction("readwrite",store=>store.put(draft,runId));
      if(volatile.get(runId)===draft)volatile.delete(runId);
      return result;
    },
    knownStores:()=>[...db.objectStoreNames].every(name=>["drafts","outbox","walks"].includes(name)),
    close:()=>{if(writes.size)void Promise.allSettled([...writes]).then(()=>{db.close();});else db.close();},
  };
}
export type CaptureStorage=Awaited<ReturnType<typeof captureStorage>>;
export async function hasUnsentCaptures(runId:string):Promise<boolean> {
  const store=await captureStorage(runId);
  try {return (await store.pending()).some(entry=>entry.status==="pending"||entry.status==="conflict");}
  finally {store.close();}
}
export async function capturePendingSummary(runId:string,identity:PreparedIdentity):Promise<PendingSummary> {
  if(!hasCaptureLocks())return "unknown";
  const store=await captureStorage(runId);
  try {
    if(!store.knownStores())return "unknown";
    const [draft,entries,walk]=await Promise.all([store.load(),store.pending(),store.walk()]);
    const scoped=(scope:PreparedIdentity|undefined)=>!!scope&&scope.actorId===identity.actorId&&scope.tenantId===identity.tenantId;
    if((draft&&!scoped(draft.scope))||entries.some(entry=>!scoped(entry.draft.scope))||(walk&&!scoped(walk.identity)))return "unknown";
    if(volatile.has(runId)||volatileWalks.has(runId))return "pending";
    if(entries.some(entry=>!["pending","conflict","accepted","superseded"].includes(entry.status)))return "unknown";
    if(entries.some(entry=>entry.status==="pending"||entry.status==="conflict"))return "pending";
    if(walk&&["ready","completed"].includes(walk.phase)&&!walk.registered)return "unknown";
    if(walk&&!['ready','completed'].includes(walk.phase))return ['open','closed_local','conflict','finalizing'].includes(walk.phase)?"pending":"unknown";
    if(draft&&(draft.words.trim()||draft.text.trim()||draft.photos.length)&&!entries.some(entry=>entry.draft.clientId===draft.clientId))return "pending";
    return "empty";
  }catch{return "unknown";}finally{store.close();}
}

/** Same compression policy as native photo capture, without its DOM editor. */
export async function compressCapture(file:File):Promise<Blob> {
  const parent=window.parent as Window & {DecimusWalk?:{photo?:{compress:(file:File)=>Promise<Blob>}}};
  const compressor=parent.DecimusWalk?.photo?.compress;
  if(compressor)return compressor(file);
  const bitmap=await createImageBitmap(file,{imageOrientation:"from-image"});
  try {
    const ratio=Math.min(1,1600/Math.max(bitmap.width,bitmap.height));
    const canvas=document.createElement("canvas");canvas.width=Math.round(bitmap.width*ratio);canvas.height=Math.round(bitmap.height*ratio);
    const context=canvas.getContext("2d");if(!context)throw new Error("capture-canvas");
    context.drawImage(bitmap,0,0,canvas.width,canvas.height);
    return await new Promise((resolve,reject)=>{canvas.toBlob(blob=>{if(blob)resolve(blob);else reject(new Error("capture-jpeg"));},"image/jpeg",0.82);});
  } finally {bitmap.close();}
}
