/** Explicit prepared entry: private snapshots in IDB, never in shared HTTP caches. */
import type { Catalogue } from "../domain/schemas";
import type { ServerSnapshot } from "../api/stand";
import type { CaptureData } from "../features/capture/contracts";
export type Prepared={version:1;catalogue:Catalogue;server:ServerSnapshot;capture:CaptureData;lang:string};
export const offlineId=()=>new URLSearchParams(location.search).get("offline");
async function database() {
  return new Promise<IDBDatabase>((resolve,reject)=>{
    const r=indexedDB.open("decimus-prepared-v1",1);
    r.onupgradeneeded=()=>{r.result.createObjectStore("prepared");};
    r.onsuccess=()=>{resolve(r.result);};r.onerror=()=>{reject(r.error??new Error("storage"));};
  });
}
export async function prepared(id:string,value?:Prepared):Promise<Prepared|null> {
  const db=await database();
  try {return await new Promise<Prepared|null>((resolve,reject)=>{
    const tx=db.transaction("prepared",value?"readwrite":"readonly");
    const store=tx.objectStore("prepared");
    const r=value?store.put(value,id):store.get(id);
    tx.oncomplete=()=>{const data=value??r.result as Prepared|undefined;resolve(data?.version===1?data:null);};
    tx.onabort=tx.onerror=()=>{reject(tx.error??new Error("storage"));};
  });}finally{db.close();}
}
