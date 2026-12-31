import { useEffect, useEffectEvent, useRef, useState } from "react";
import type { CatalogueIndex } from "../../domain/catalogue";
import type { Method } from "../../domain/schemas";
import type { Controller } from "../../session/controller";
import { captureApi } from "../capture/api";
import { captureStorage, compressCapture, type PendingCapture } from "../capture/storage";
import { completionProblem, localFocus, type WalkContext, type CheckIntent } from "./model";
import { synchronizeWalk, walkExclusive } from "./effects";
import { standApi, ApiError } from "../../api/stand";

export function useWalkCompletion(method:Method,lang:string,runId:string|undefined,index:CatalogueIndex,ctrl:Controller) {
  const [context,setContext]=useState<WalkContext|null>(null);
  const [entries,setEntries]=useState<PendingCapture[]>([]);
  const [busy,setBusy]=useState(false),[error,setError]=useState<string|null>(null);
  const [review,setReview]=useState<Awaited<ReturnType<ReturnType<typeof captureApi>["finishReview"]>>|null>(null);
  const lock=useRef(false),alive=useRef(false);
  async function read() {
    if(!runId)return;
    const store=await captureStorage(runId);
    try {const [next,queue]=await Promise.all([store.walk(),store.pending()]);if(alive.current){setContext(next);setEntries(queue);}}
    finally{store.close();}
  }
  const reload=useEffectEvent(()=>{void read().catch(()=>{if(alive.current)setError("storage");});});
  useEffect(()=>{
    alive.current=true;const load=()=>{reload();};
    load();window.addEventListener("decimus:capture-delivery",load);
    return ()=>{alive.current=false;window.removeEventListener("decimus:capture-delivery",load);};
  },[runId]);
  async function task(work:()=>Promise<void>,serialize=true) {
    if(lock.current)return false;lock.current=true;setBusy(true);setError(null);let succeeded=false;
    try{
      const perform=async()=>{
        if(context&&runId){const store=await captureStorage(runId);try{
          const latest=await store.walk();
          if(!latest||latest.phase!==context.phase||latest.cycle!==context.cycle||latest.completionId!==context.completionId)throw new Error("conflict");
        }finally{store.close();}}
        await work();
      };
      if(serialize&&runId)await walkExclusive(runId,perform);else await work();
      succeeded=true;return true;
    }catch(reason){
      const message=reason instanceof Error?reason.message:"storage";
      const known=["unsaved","conflict","rules","unanswered","unconfirmed","photos","storage"];
      const key=reason instanceof ApiError&&[401,403].includes(reason.status)?"auth":
        reason instanceof ApiError&&reason.status===409?"conflict":
        reason instanceof ApiError&&reason.status===422?"unanswered":
        reason instanceof DOMException&&reason.name==="QuotaExceededError"?"storage":known.includes(message)?message:"server";
      if(alive.current)setError(key);return false;
    }
    finally{lock.current=false;if(alive.current){setBusy(false);if(succeeded)void read().catch(()=>{if(alive.current)setError("storage");});}}
  }
  async function change(next:WalkContext) {
    const store=await captureStorage(next.runId);
    try {await store.saveWalk(next);if(alive.current)setContext(next);}finally{store.close();}
  }
  const setCheck=(key:string,intent:CheckIntent)=>task(async()=>{
    if(!context||context.phase!=="open")return;
    await change({...context,checks:{...context.checks,[key]:intent}});
  });
  const addPhoto=(file:File)=>task(async()=>{
    if(!context||context.phase!=="open")return;
    const blob=await compressCapture(file);
    const next={...context,photos:[...(context.photos??[]),{id:crypto.randomUUID(),blob,ref:null}]};
    // Retain the selected photo in memory if durable storage fails; no saved success is shown.
    setContext(next);await change(next);
  });
  const close=async()=>{if(!context||context.phase!=="open")return;const closed=await task(async()=>{
    const store=await captureStorage(context.runId);
    try {
      const [queue,draft]=await Promise.all([store.pending(),store.load()]);
      const state=ctrl.getSnapshot().state;
      const problem=completionProblem(context,state,index,queue,draft);
      if(problem)throw new Error(problem);
      await change({...context,phase:"closed_local",closedState:structuredClone(state),completionId:crypto.randomUUID(),problem:undefined});
    }finally{store.close();}
  });if(closed&&navigator.onLine)void sync();};
  const sync=()=>task(async()=>{
    if(!runId||!navigator.onLine)return;
    const store=await captureStorage(runId);
    let acknowledged:boolean;
    try{acknowledged=(await synchronizeWalk(store,captureApi(method),method,lang,index.items,new AbortController().signal))?.phase==="ready";}
    finally{store.close();}
    if(acknowledged)await ctrl.resolveConflict("server");else await ctrl.refreshOnFocus();
  },false);
  const reopen=()=>task(async()=>{
    if(!context||!navigator.onLine)return;
    const api=captureApi(method);
    let data=await api.data();
    if(data.run_id!==context.runId||data.checklist_version!==context.edition||data.sealed)throw new Error("rules");
    let lease=data.offline_clients?.find(client=>client.client_id===context.clientId);
    if(!lease||lease.cycle!==context.cycle||!["open","closed"].includes(lease.status))throw new Error("conflict");
    if(lease.status==="closed") {
      data=await api.client({op:"offline_prepare",client_id:context.clientId,run_id:context.runId,
        checklist_version:context.edition,reopen:true,confirmed:true});
      lease=data.offline_clients?.find(client=>client.client_id===context.clientId);
    }
    if(!lease)throw new Error("changed");
    const base=await standApi.state(method);
    await change({...context,phase:"open",cycle:lease.cycle,base,completionId:crypto.randomUUID(),closedState:undefined,
      review:undefined,problem:undefined,history:context.closedState?[...(context.history??[]),{completionId:context.completionId,local:context.closedState,remote:context.remoteState}]:context.history});
    setReview(null);
  });
  const retry=()=>task(async()=>{
    if(context?.phase!=="conflict")return;
    await change({...context,phase:"closed_local",completionId:crypto.randomUUID(),problem:undefined});
  });
  const resolveState=(keep:"local"|"server")=>task(async()=>{
    if(!context?.closedState||!context.remoteState||context.remoteRevision===undefined||!context.remoteDigest)return;
    await change({...context,phase:"closed_local",completionId:crypto.randomUUID(),
      resolution:{keep,revision:context.remoteRevision,digest:context.remoteDigest},problem:undefined,
      history:[...(context.history??[]),{completionId:context.completionId,local:context.closedState,remote:context.remoteState}]});
  });
  async function requireAcknowledged() {
    if(!context)throw new Error("conflict");
    const store=await captureStorage(context.runId);
    try {
      const [queue,draft]=await Promise.all([store.pending(),store.load()]);
      if(queue.some(entry=>entry.status==="pending"||entry.status==="conflict"))throw new Error("conflict");
      if(draft&&(draft.text.trim()||draft.words.trim()||draft.photos.length)&&!queue.some(entry=>entry.draft.clientId===draft.clientId))throw new Error("unsaved");
    }finally{store.close();}
  }
  const loadReview=(language?:string)=>task(async()=>{
    if(!context||context.phase!=="ready")return;
    await requireAcknowledged();
    const api=captureApi(method);
    if(language??context.reportLang)await api.finishPrepare(context.runId,language??context.reportLang??lang);
    const result=await api.finishReview(context.runId);
    if(result.run_id!==context.runId)throw new Error("changed");
    const reportLang=result.data.report_lang??language??context.reportLang??result.report_langs[0]?.code;
    if(!reportLang)throw new Error("changed");
    await change({...context,reportLang,review:{revision:result.revision,reportLang,summary:result.summary}});
    setReview(result);
  });
  const submit=(skip:boolean)=>task(async()=>{
    if(!context?.review||context.phase!=="ready")return;
    await requireAcknowledged();
    await change({...context,phase:"finalizing"});
    let result;
    try {result=await captureApi(method).finishSubmit(context.runId,context.review.revision,context.review.reportLang,skip);}
    catch(reason){
      if(reason instanceof ApiError&&reason.status===409){await change({...context,phase:"ready",review:undefined});setReview(null);}
      throw reason;
    }
    if(result.status==="completed"){await change({...context,phase:"completed"});await ctrl.refreshOnFocus();}
  });
  const status=()=>task(async()=>{
    if(!context||context.phase!=="finalizing")return;
    const result=await captureApi(method).finishStatus(context.runId);
    if(result.status==="completed"){await change({...context,phase:"completed"});await ctrl.refreshOnFocus();}
    else if(result.status==="ready")await change({...context,phase:"ready"});
  });
  const abandon=(clientId:string)=>task(async()=>{
    if(!context)return;
    await captureApi(method).client({op:"offline_abandon",run_id:context.runId,checklist_version:context.edition,
      client_id:clientId,reason:"lost_device",confirmed:true});
    setReview(null);
  });
  const foreground=useEffectEvent(()=>{
    if(!navigator.onLine||document.visibilityState!=="visible")return;
    if(context?.phase==="closed_local")void sync();
    else if(context?.phase==="finalizing")void status();
  });
  useEffect(()=>{
    const run=()=>{foreground();};
    run();window.addEventListener("online",run);document.addEventListener("visibilitychange",run);
    return ()=>{window.removeEventListener("online",run);document.removeEventListener("visibilitychange",run);};
  },[runId,context?.phase]);
  return {context,entries,busy,error,review,focus:context?localFocus(context):null,setCheck,addPhoto,close,sync,reopen,retry,resolveState,loadReview,submit,status,abandon};
}
