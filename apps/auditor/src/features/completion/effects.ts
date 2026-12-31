/** Foreground completion: immutable local intent, existing draft CAS, engine review and report jobs. */
import { ApiError, standApi } from "../../api/stand";
import type { CaptureApi } from "../capture/api";
import type { CaptureData } from "../capture/contracts";
import type { CaptureStorage, PendingCapture } from "../capture/storage";
import { syncCaptures } from "../capture/sync";
import type { Method, Point } from "../../domain/schemas";
import { mergeCompletion, terminalEntry, type WalkContext } from "./model";

export async function ensureWalkContext(store:CaptureStorage,api:CaptureApi,method:Method,lang:string,data:CaptureData):Promise<WalkContext> {
  if(!data.identity)throw new ApiError("identity",409);
  const scope=data.identity;
  const check=(identity:typeof scope|undefined)=>!identity||
    (identity.actorId===scope.actorId&&identity.tenantId===scope.tenantId);
  const [draft,queue]=await Promise.all([store.load(),store.pending()]);
  if((draft&&!check(draft.scope))||queue.some(entry=>!check(entry.draft.scope)))throw new ApiError("identity",403);
  if(draft&&!draft.scope)await store.save({...draft,scope});
  for(const entry of queue)if(!entry.draft.scope)await store.acknowledge({...entry,draft:{...entry.draft,scope}});
  const prior=await store.walk();
  if(prior) {
    if(prior.edition!==data.checklist_version||prior.runId!==data.run_id||
      prior.identity.actorId!==data.identity.actorId||prior.identity.tenantId!==data.identity.tenantId)throw new ApiError("changed",409);
    if(prior.registered)return prior;
    const response=await api.client({op:"offline_prepare",client_id:prior.clientId,run_id:prior.runId,checklist_version:prior.edition});
    const lease=response.offline_clients?.find(client=>client.client_id===prior.clientId);
    if(!lease)throw new ApiError("changed",409);
    const next={...prior,registered:true,cycle:lease.cycle};await store.saveWalk(next);return next;
  }
  const [base,focus]=await Promise.all([standApi.state(method),standApi.focus(method,lang)]);
  if(base.active?.runId!==data.run_id||focus.run_id!==data.run_id)throw new ApiError("changed",409);
  const clientId=crypto.randomUUID();
  const context:WalkContext={version:1,runId:data.run_id,edition:data.checklist_version,identity:data.identity,
    clientId,cycle:1,phase:"open",base,focus,checks:{},reportLang:data.report_lang,
    completionId:crypto.randomUUID()};
  await store.saveWalk(context);
  const prepared=await api.client({op:"offline_prepare",client_id:clientId,run_id:data.run_id,checklist_version:data.checklist_version});
  const lease=prepared.offline_clients?.find(client=>client.client_id===clientId);
  if(!lease)throw new ApiError("changed",409);
  const registered={...context,registered:true,cycle:lease.cycle};
  await store.saveWalk(registered);return registered;
}
function refs(entries:readonly PendingCapture[],ids:readonly string[]):string[] {
  return ids.map(id=>entries.flatMap(entry=>entry.draft.photos).find(photo=>photo.id===id||photo.ref===id)?.ref??id);
}
const synchronizing=new Map<string,Promise<WalkContext|null>>();
export function walkExclusive<T>(runId:string,work:()=>Promise<T>):Promise<T> {
  const locks=typeof navigator==="undefined"?undefined:(navigator as {locks?:LockManager}).locks;
  return locks?locks.request("decimus-walk-operation:"+runId,work):work();
}
export function synchronizeWalk(store:CaptureStorage,api:CaptureApi,method:Method,lang:string,
  points:readonly Point[],signal:AbortSignal):Promise<WalkContext|null> {
  const current=synchronizing.get(store.runId);if(current)return current;
  const pending=walkExclusive(store.runId,()=>reconcileWalk(store,api,method,lang,points,signal))
    .finally(()=>{synchronizing.delete(store.runId);});
  synchronizing.set(store.runId,pending);return pending;
}
async function reconcileWalk(store:CaptureStorage,api:CaptureApi,method:Method,lang:string,
  points:readonly Point[],signal:AbortSignal):Promise<WalkContext|null> {
  let context=await store.walk();
  if(!context||context.phase!=="closed_local"||!context.closedState)return context;
  try {
    if(!context.registered) {
      const data=await api.data(signal);
      context=await ensureWalkContext(store,api,method,lang,data);
    }
    await syncCaptures(store,api,points,signal);
    const entries=await store.pending();
    if(entries.some(entry=>!terminalEntry(entry)))return context;
    const server=await standApi.state(method);
    if(server.active?.runId!==context.runId||!context.base.active)throw new ApiError("changed",409);
    if(!context.closedState)throw new ApiError("changed",409);
    const selected=context.resolution;
    if(selected&&(selected.revision!==server.active.revision||selected.digest!==server.active.digest)) {
      context={...context,phase:"conflict",remoteState:server.active.state,remoteRevision:server.active.revision,remoteDigest:server.active.digest,resolution:undefined,problem:"state"};
      await store.saveWalk(context);return context;
    }
    const merged=mergeCompletion(context.base.active.state,context.closedState,server.active.state,selected?.keep);
    if(!merged.ok){context={...context,phase:"conflict",remoteState:server.active.state,remoteRevision:server.active.revision,remoteDigest:server.active.digest,problem:"state"};await store.saveWalk(context);return context;}
    if(merged.state.run?.mode==="true")for(const entry of entries) {
      const n=entry.number??entry.conflicts?.at(-1)?.record.n;
      const record=merged.state.run.records.find(row=>row.server_n===n);
      if(record)merged.state.run.answers[entry.draft.pointId]={type:"issue",recordId:record.id};
    }
    await standApi.saveDraft(method,{run_id:context.runId,revision:server.active.revision,digest:server.active.digest},merged.state);
    for(const photo of context.photos??[]) {
      if(photo.ref)continue;
      const ref=await api.upload(context.runId,photo.blob,signal);
      context={...context,photos:context.photos?.map(p=>p.id===photo.id?{...p,ref}:p)};
      await store.saveWalk(context);
    }
    let focus=await standApi.focus(method,lang);
    for(const intent of Object.values(context.checks)) {
      const photos=refs(entries,intent.photoIds).map(id=>context?.photos?.find(photo=>photo.id===id)?.ref??id);
      const check=focus.checks.find(row=>row.id===intent.check_id&&row.zone===intent.zone);
      if(!check)throw new ApiError("changed",409);
      const numbers=intent.status==="ok"?[]:(merged.state.run?.records??[]).filter(record=>{
        const point=points.find(p=>p.id===(record.analysis?.item??record.context));
        return !!point&&check.item_codes.includes(point.code)&&check.zones.includes(point.zone);
      }).flatMap(record=>record.server_n===undefined?[]:[record.server_n]);
      if(check.status===intent.status&&photos.every(ref=>check.photos.some(photo=>photo.ref===ref)))continue;
      focus=await standApi.saveFocus(method,lang,{run_id:context.runId,revision:focus.revision},
        {check_id:intent.check_id,zone:intent.zone,status:intent.status,photos,finding_numbers:numbers});
    }
    const current=await api.data(signal);
    if(current.run_id!==context.runId||current.checklist_version!==context.edition||!current.revision)throw new ApiError("changed",409);
    const keepServer=[];
    for(const entry of entries.filter(row=>row.status==="superseded")) {
      const selected=entry.conflicts?.at(-1)?.record;
      // A later explicit replacement of this exact revision supersedes the old keep decision.
      if(entries.some(row=>row.status==="accepted"&&row.replacement?.record.n===selected?.n&&
        row.replacement?.record.revision===selected?.revision))continue;
      const actual=current.zones.flatMap(zone=>zone.recorded).find(record=>record.n===selected?.n);
      if(!actual||actual.revision!==selected?.revision) {
        await store.acknowledge({...entry,status:"conflict",reason:"record",
          conflicts:actual?[...(entry.conflicts??[]),{record:actual,photos:[]}]:entry.conflicts});
        context={...context,phase:"conflict",problem:"entries"};await store.saveWalk(context);return context;
      }
      keepServer.push({n:actual.n,revision:actual.revision});
    }
    await api.client({op:"offline_complete",run_id:context.runId,checklist_version:context.edition,
      client_id:context.clientId,cycle:context.cycle,completion_id:context.completionId,
      manifest:{revision:current.revision,request_ids:entries.filter(entry=>entry.status==="accepted")
        .map(entry=>entry.replacement?.requestId??entry.draft.clientId),keep_server:keepServer}});
    context={...context,phase:"ready",focus,problem:undefined};
    await store.saveWalk(context);return context;
  }catch(error) {
    if(error instanceof ApiError&&[409,422].includes(error.status)) {
      context={...context,phase:"conflict",problem:"server"};await store.saveWalk(context);return context;
    }
    throw error;
  }
}
