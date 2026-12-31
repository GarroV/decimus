/** Foreground resumable delivery. Remote receipts never delete local evidence. */
import { ApiError } from "../../api/stand";
import type { Point } from "../../domain/schemas";
import type { CaptureApi } from "./api";
import { findingInput, receipt, validSuggestion } from "./model";
import { captureStorage, type CaptureStorage, type PendingCapture } from "./storage";

async function review(api:CaptureApi,entry:PendingCapture,signal:AbortSignal,points:readonly Point[]) {
  if(entry.ai)return;
  const store=await captureStorage(entry.draft.runId);
  try {
    const pending={...entry,ai:{status:"pending" as const}};
    await store.acknowledge(pending);
    try {
      const suggestion=await api.suggest(entry.draft.runId,entry.draft.words,
        entry.draft.selectedRefs,"",signal);
      if(!validSuggestion(suggestion,points))throw new Error("invalid-catalogue-code");
      // Advisory belongs to the submitted revision, never to the current editor.
      await store.acknowledge({...entry,ai:{status:suggestion.via==="model"?"checked":"no_support",suggestion}});
    } catch {
      await store.acknowledge({...entry,ai:{status:"no_support"}});
    }
  } finally {store.close();}
}

const inFlight=new Map<string,Promise<void>>();
export function syncCaptures(store:CaptureStorage,api:CaptureApi,points:readonly Point[],signal:AbortSignal):Promise<void> {
  const running=inFlight.get(store.runId);if(running)return running;
  const perform=()=>deliver(store,api,points,signal);
  const locks=typeof navigator==="undefined"?undefined:(navigator as {locks?:LockManager}).locks;
  const pending=(locks?
    locks.request("decimus-capture:"+store.runId,perform):perform())
    .finally(()=>{inFlight.delete(store.runId);});
  inFlight.set(store.runId,pending);return pending;
}
async function deliver(store:CaptureStorage,api:CaptureApi,points:readonly Point[],signal:AbortSignal) {
  for(const entry of await store.pending()) {
    if(entry.status!=="pending"||signal.aborted)continue;
    let d=entry.draft;
    try {
      const data=await api.data(signal);
      if(data.run_id!==d.runId||data.checklist_version!==d.edition||data.sealed)throw new ApiError("changed",409);
      for(const photo of d.photos) {
        if(photo.ref)continue;
        const ref=await api.upload(d.runId,photo.blob,signal);
        d={...d,photos:d.photos.map(p=>p.id===photo.id?{...p,ref}:p),
          selectedRefs:d.selectedRefs.map(id=>id===photo.id?ref:id)};
        // Persist every upload ack; uploads themselves are content-addressed.
        await store.acknowledge({draft:d,status:"pending"});
      }
      const point=points.find(p=>p.id===d.pointId);
      if(!point)throw new ApiError("changed",409);
      const input=findingInput(d,point);
      // Do not infer success from matching prose: the server commits request_id atomically.
      const result=await api.add(input);
      const number=receipt(result,input);
      if(number===null)throw new Error("uncertain");
      const accepted:PendingCapture={draft:d,status:"accepted",number,
        ...(data.model_service?.available===false?{ai:{status:"no_support"}}:{})};
      await store.acknowledge(accepted);
      // Optional assistance starts after durable save and does not delay core/UI.
      void review(api,accepted,signal,points).catch(()=>undefined);
    } catch(error) {
      if(error instanceof ApiError&&[409,422].includes(error.status)) {
        await store.acknowledge({draft:d,status:"conflict"});
        continue;
      }
      // Auth expiry, network and timeout retain the intent for the next foreground attempt.
      throw error;
    }
  }
}
