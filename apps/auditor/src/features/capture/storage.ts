/** A separate, versioned draft. Never reads, overwrites or clears legacy drafts/queues. */
import { captureDraftSchema } from "./draftSchema";
import type { CaptureDraft } from "./model";
import type { Suggestion, CanonicalRecord } from "./contracts";
export type ConflictSnapshot={record:CanonicalRecord;photos:{ref:string;blob:Blob}[]};
export type PendingCapture={draft:CaptureDraft;status:"pending"|"accepted"|"conflict"|"superseded";number?:number;
  conflicts?:ConflictSnapshot[];replacement?:{record:CanonicalRecord;requestId:string};
  resolution?:"keep_server"|"keep_local";reason?:"record"|"version"|"run"|"sealed"|"validation";
  ai?:{status:"pending"|"checked"|"no_support";suggestion?:Suggestion}};
const DB="decimus-react-capture-v1";
function open():Promise<IDBDatabase> {
  return new Promise((resolve,reject)=>{
    const request=indexedDB.open(DB,2);
    request.onupgradeneeded=()=>{
      if(!request.result.objectStoreNames.contains("drafts"))request.result.createObjectStore("drafts");
      if(!request.result.objectStoreNames.contains("outbox"))request.result.createObjectStore("outbox");
    };
    request.onsuccess=()=>{resolve(request.result);};
    request.onerror=()=>{reject(request.error??new Error("capture-storage"));};
  });
}
export async function captureStorage(runId:string) {
  const db=await open();
  async function transaction<T>(mode:IDBTransactionMode,work:(store:IDBObjectStore)=>IDBRequest<T>):Promise<T> {
    return new Promise((resolve,reject)=>{
      const tx=db.transaction("drafts",mode);const result=work(tx.objectStore("drafts"));
      tx.oncomplete=()=>{resolve(result.result);};
      tx.onerror=tx.onabort=()=>{reject(tx.error??new Error("capture-storage"));};
    });
  }
  return {
    runId,
    async enqueue(draft:CaptureDraft):Promise<void> {
      // Blob, selected local IDs and intent commit together, before any transport.
      return new Promise((resolve,reject)=>{
        const tx=db.transaction(["drafts","outbox"],"readwrite");
        tx.objectStore("drafts").put(draft,runId);
        tx.objectStore("outbox").put({draft,status:"pending"} satisfies PendingCapture,runId+":"+draft.clientId);
        tx.oncomplete=()=>{window.dispatchEvent(new Event("decimus:capture-delivery"));resolve();};
        tx.onabort=tx.onerror=()=>{reject(tx.error??new Error("capture-storage"));};
      });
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
      return new Promise((resolve,reject)=>{
        const tx=db.transaction("outbox","readwrite");
        tx.objectStore("outbox").put(value,runId+":"+value.draft.clientId);
        tx.oncomplete=()=>{window.dispatchEvent(new Event("decimus:capture-delivery"));resolve();};
        tx.onabort=tx.onerror=()=>{reject(tx.error??new Error("capture-storage"));};
      });
    },
    async load():Promise<CaptureDraft|null> {
      const value:unknown=await transaction("readonly",store=>store.get(runId));
      if(!value)return null;
      // A mismatching/corrupt draft remains untouched for recovery, never silently reset.
      const parsed=captureDraftSchema.parse(value);
      if(parsed.runId!==runId)throw new Error("capture-storage-invalid");
      return parsed;
    },
    save:(draft:CaptureDraft)=>transaction("readwrite",store=>store.put(draft,runId)),
    close:()=>{db.close();},
  };
}
export type CaptureStorage=Awaited<ReturnType<typeof captureStorage>>;
export async function hasUnsentCaptures(runId:string):Promise<boolean> {
  const store=await captureStorage(runId);
  try {return (await store.pending()).some(entry=>entry.status==="pending"||entry.status==="conflict");}
  finally {store.close();}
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
