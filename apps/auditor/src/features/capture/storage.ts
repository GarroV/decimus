/** A separate, versioned draft. Never reads, overwrites or clears legacy drafts/queues. */
import { captureDraftSchema } from "./draftSchema";
import type { CaptureDraft } from "./model";
const DB="decimus-react-capture-v1";
function open():Promise<IDBDatabase> {
  return new Promise((resolve,reject)=>{
    const request=indexedDB.open(DB,1);
    request.onupgradeneeded=()=>{request.result.createObjectStore("drafts");};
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
