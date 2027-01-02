/** Foreground resumable delivery. Remote receipts never delete local evidence. */
import { ApiError } from "../../api/stand";
import type { Point } from "../../domain/schemas";
import type { CaptureApi } from "./api";
import type { CaptureData } from "./contracts";
import { findingInput, receipt } from "./model";
import { type CaptureStorage, type PendingCapture } from "./storage";

const inFlight=new Map<string,{promise:Promise<void>;again:boolean}>();
export function syncCaptures(store:CaptureStorage,api:CaptureApi,points:readonly Point[],signal:AbortSignal):Promise<void> {
  const running=inFlight.get(store.runId);if(running){running.again=true;return running.promise;}
  const state={again:false,promise:Promise.resolve()};
  const requestedAgain=()=>state.again;
  const perform=async()=>{
    do {state.again=false;await deliver(store,api,points,signal);}while(requestedAgain()&&!signal.aborted);
  };
  const locks=typeof navigator==="undefined"?undefined:(navigator as {locks?:LockManager}).locks;
  state.promise=(locks?locks.request("decimus-capture:"+store.runId,perform):perform())
    .finally(()=>{inFlight.delete(store.runId);});
  inFlight.set(store.runId,state);return state.promise;
}
async function deliver(store:CaptureStorage,api:CaptureApi,points:readonly Point[],signal:AbortSignal) {
  for(const entry of await store.pending()) {
    if(entry.status!=="pending"||signal.aborted)continue;
    let d=entry.draft;
    let canonical:CaptureData|null=null;
    try {
      const data=await api.data(signal);
      canonical=data;
      if(data.run_id!==d.runId||data.checklist_version!==d.edition||data.sealed)throw new ApiError("changed",409);
      for(const photo of d.photos) {
        if(photo.ref)continue;
        const ref=await api.upload(d.runId,photo.blob,signal);
        d={...d,photos:d.photos.map(p=>p.id===photo.id?{...p,ref}:p),
          selectedRefs:d.selectedRefs.map(id=>id===photo.id?ref:id)};
        // Persist every upload ack; uploads themselves are content-addressed.
        await store.acknowledge({...entry,draft:d,status:"pending"});
      }
      const point=points.find(p=>p.id===d.pointId);
      if(!point)throw new ApiError("changed",409);
      const input=findingInput(d,point);
      // Do not infer success from matching prose: the server commits request_id atomically.
      const replacement=entry.replacement;
      const result=replacement?await api.resolve({...input,op:"resolve",n:replacement.record.n,
        request_id:replacement.requestId,source_revision:replacement.record.revision??"",confirmed:true,
        new_refs:input.photos.filter(ref=>!replacement.record.photos.some(p=>p.ref===ref)),
        remove_photos:replacement.record.photos.filter(p=>!input.photos.includes(p.ref)).map(p=>p.ref),
        resolution_context:{client_id:d.clientId,checklist_version:d.edition,words:input.words},
      }):await api.add(input);
      const number=replacement?result.zones.flatMap(z=>z.recorded).find(r=>r.n===replacement.record.n&&r.text===input.text&&r.level===input.level)?.n??null:receipt(result,input);
      if(number===null)throw new Error("uncertain");
      const accepted:PendingCapture={...entry,draft:d,status:"accepted",number,
        ...(data.model_service?.available===false?{ai:{status:"no_support"}}:{})};
      await store.acknowledge(accepted);
      // Server after-save starts revision-bound parallel review; one provider path.
    } catch(error) {
      if(error instanceof ApiError&&[409,422].includes(error.status)) {
        try {canonical=await api.data(signal);}catch { /* retain last readable revision */ }
        const point=points.find(p=>p.id===d.pointId);
        const remote=canonical?.zones.flatMap(z=>z.recorded).find(r=>r.code===point?.code&&r.zone===point.zone);
        const reason=canonical?.run_id!==d.runId?"run":canonical.checklist_version!==d.edition?"version":canonical.sealed?"sealed":remote?"record":"validation";
        await store.acknowledge({...entry,draft:d,status:"conflict",reason,
          conflicts:remote?[...(entry.conflicts??[]),{record:remote,photos:[]}]:entry.conflicts});
        continue;
      }
      // Auth expiry, network and timeout retain the intent for the next foreground attempt.
      throw error;
    }
  }
}
