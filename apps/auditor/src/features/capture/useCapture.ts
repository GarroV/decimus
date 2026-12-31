import { useEffect, useEffectEvent, useMemo, useRef, useState } from "react";
import { ApiError } from "../../api/stand";
import type { Point, Method } from "../../domain/schemas";
import { captureApi } from "./api";
import { type CaptureData, type CaptureCandidate, type Suggestion } from "./contracts";
import { captureStorage, compressCapture, type CaptureStorage, type PendingCapture } from "./storage";
import { ensureWalkContext } from "../completion/effects";
import { syncCaptures } from "./sync";
import { freshCapture, validSuggestion, invalidate, classInput, validClass, chooseCandidate, saveProblem, findingInput, receipt, type CaptureDraft } from "./model";

export function useCapture(method:Method,runId:string,contextId:string,points:readonly Point[],changed:()=>Promise<void>,boot?:CaptureData|null) {
  const api=useMemo(()=>captureApi(method),[method]);
  const [draft,setDraft]=useState<CaptureDraft|null>(null);
  const current=useRef<CaptureDraft|null>(null);
  const storage=useRef<CaptureStorage|null>(null);
  const alive=useRef(false);
  const generation=useRef(0);
  const request=useRef<AbortController|null>(null);
  const uploadRequest=useRef<AbortController|null>(null),uploading=useRef(false);
  const working=useRef(false);
  const syncing=useRef(false);
  const syncAgain=useRef(false);
  const [syncBusy,setSyncBusy]=useState(false);
  const voiceActive=useRef(false);
  const active=()=>alive.current;
  const [busy,setBusy]=useState(false);
  const [data,setData]=useState<CaptureData|null>(null);
  const [suggestion,setSuggestion]=useState<Suggestion|null>(null);
  const [error,setError]=useState<string|null>(null);
  const [saved,setSaved]=useState(false);
  const [queue,setQueue]=useState<PendingCapture[]>([]);
  const [delivery,setDelivery]=useState<PendingCapture["status"]|null>(null);
  const publish=(next:CaptureDraft)=>{current.current=next;setDraft(next);};
  const retain=async(next:CaptureDraft)=>{
    if(!storage.current)throw new Error("storage");
    try {await storage.current.save(next);}catch {throw new Error("storage");}
  };
  const patch=(delta:Partial<CaptureDraft>,invalidateClass=true)=>{
    const d=current.current;if(!d||working.current||d.uncertain)return;
    generation.current++;request.current?.abort();
    if("words" in delta||"photos" in delta)setSuggestion(null);
    const next=invalidateClass?invalidate(d,delta):{...d,...delta};publish(next);setSaved(false);
    void retain(next).catch(()=>{if(active())setError("storage");});
  };
  const restoreAcknowledgement=useEffectEvent((restored:CaptureDraft,canonical:CaptureData)=>{
    const point=points.find(p=>p.id===restored.pointId);
    if(point&&restored.acceptedLevel&&!restored.uncertain) {
      const acknowledged=receipt(canonical,findingInput(restored,point));
      setSaved(acknowledged!==null&&restored.savedNumbers.includes(acknowledged));
    }
  });
  useEffect(()=>{
    alive.current=true;const abort=new AbortController();let local:CaptureStorage|null=null;
    void (async()=>{
      try {
        const canonical=boot??await api.data(abort.signal);
        if(canonical.run_id!==runId||canonical.sealed)throw new Error("changed");
        local=await captureStorage(runId);
        await ensureWalkContext(local,api,method,document.documentElement.lang,canonical);
        const recovered=await local.load();
        if(recovered&&recovered.edition!==canonical.checklist_version)throw new Error("changed");
        if(abort.signal.aborted){local.close();return;}
        storage.current=local;setData(canonical);
        if(recovered?.scope&&(recovered.scope.actorId!==canonical.identity?.actorId||recovered.scope.tenantId!==canonical.identity.tenantId))throw new Error("changed");
        const restored={...(recovered??freshCapture(runId,canonical.checklist_version,contextId)),scope:canonical.identity};
        publish(restored);
        restoreAcknowledgement(restored,canonical);
        const pending=await local.pending();setQueue(pending);
        const queued=pending.find(x=>x.draft.clientId===restored.clientId);
        if(queued){publish(queued.draft);setSaved(true);setDelivery(queued.status);}
      } catch(e) {if(!abort.signal.aborted&&active())setError(e instanceof Error&&e.message==="changed"?"changed":"load");}
    })();
    return ()=>{alive.current=false;abort.abort();request.current?.abort();uploadRequest.current?.abort();local?.close();storage.current=null;};
  },[api,runId,contextId,method,boot]);
  async function task(work:()=>Promise<void>,failure:string) {
    if(working.current||!active())return;
    working.current=true;setBusy(true);setError(null);
    try{await work();}catch(e){if(alive.current&&!(e instanceof DOMException&&e.name==="AbortError"))setError(e instanceof Error&&["changed","duplicate","uncertain","storage","limit"].includes(e.message)?e.message:failure);}
    finally{working.current=false;if(active())setBusy(false);}
  }
  async function uploadPending() {
    if(voiceActive.current||uploading.current||!navigator.onLine)return;
    uploading.current=true;
    try {
      const initial=current.current;if(!initial)return;
      for(const photo of initial.photos.filter(p=>!p.ref)) {
        const abort=new AbortController();uploadRequest.current=abort;
        const ref=await api.upload(runId,photo.blob,abort.signal);
        if(!active()||current.current?.runId!==runId)return;
        const next={...current.current,photos:current.current.photos.map(p=>p.id===photo.id?{...p,ref}:p),selectedRefs:current.current.selectedRefs.map(id=>id===photo.id?ref:id)};
        publish(next);await retain(next);
      }
    }catch(reason){if(active()&&!(reason instanceof DOMException&&reason.name==="AbortError"))setError("upload");}
    finally{uploading.current=false;}
  }
  const retryPending=useEffectEvent(()=>{void syncQueue();void uploadPending();});
  const initialized=draft!==null;
  useEffect(()=>{if(initialized)retryPending();},[initialized]);
  useEffect(()=>{
    const online=()=>{void syncQueue();};window.addEventListener("online",online);
    const visible=()=>{if(document.visibilityState==="visible")online();};document.addEventListener("visibilitychange",visible);
    return ()=>{window.removeEventListener("online",online);document.removeEventListener("visibilitychange",visible);};
  },[]);
  async function addPhotos(files:File[]) {
    await task(async()=>{
      const initial=current.current;if(!initial||initial.uncertain)return;
      if(initial.photos.length+files.length>20)throw new Error("limit");
      for(const file of files) {
        const blob=await compressCapture(file);if(!active())return;
        const d=current.current;if(!d)return;const next=invalidate(d,{photos:[...d.photos,{id:crypto.randomUUID(),blob,ref:null}],assignmentConfirmed:false});
        publish(next);await retain(next);
      }
    },"upload");
    // Optional online upload follows durable storage and never locks the input form.
    if(active())void uploadPending();
  }
  async function reusePhoto(ref:string) {
    await task(async()=>{
      const d=current.current;if(!d||d.uncertain)return;
      if(d.photos.some(p=>p.ref===ref))return;
      if(d.photos.length>=20)throw new Error("limit");
      const abort=new AbortController();request.current=abort;
      const canonical=await api.data(abort.signal);
      if(canonical.run_id!==runId||canonical.sealed)throw new Error("changed");
      if(!canonical.current_photos.some(p=>p.ref===ref))throw new Error("changed");
      const blob=await api.photo(ref,abort.signal);
      if(!active()||current.current?.runId!==runId)return;
      const next=invalidate(current.current,{photos:[...current.current.photos,{id:crypto.randomUUID(),blob,ref}],assignmentConfirmed:false});
      await retain(next);publish(next);setData(canonical);setSaved(false);
    },"upload");
  }
  async function suggest() {
    await task(async()=>{
      const d=current.current;if(!d||d.uncertain)return;
      if(d.photos.some(p=>!p.ref))throw new Error("photos");
      const expected=++generation.current;const abort=new AbortController();request.current=abort;
      const zone=points.find(p=>p.id===d.pointId)?.zone??"";
      const result=await api.suggest(runId,d.words,d.photos.flatMap(p=>p.ref?[p.ref]:[]),zone,abort.signal);
      if(!validSuggestion(result,points))throw new Error("suggest");
      if(alive.current&&generation.current===expected)setSuggestion(result);
    },"suggest");
  }
  function select(candidate:CaptureCandidate,point:Point) {
    const d=current.current;if(!d||working.current||d.uncertain)return;
    generation.current++;setSaved(false);
    const next=chooseCandidate(d,candidate,point,suggestion?.via??"manual");publish(next);
    void retain(next).catch(()=>{if(active())setError("storage");});
  }
  async function checkClass() {
    await task(async()=>{
      const d=current.current;const point=points.find(p=>p.id===d?.pointId);
      if(!d||!point||d.uncertain)return;
      const input=classInput(d,point,crypto.randomUUID());
      const expected=++generation.current;const abort=new AbortController();request.current=abort;
      const result=await api.level(input,abort.signal);
      if(!active()||expected!==generation.current)return;
      if(!validClass(result,input,point))throw new Error("class");
      const next={...d,acceptedLevel:null,classResult:result};await retain(next);publish(next);
    },"class");
  }
  async function reconcile() {
    await task(async()=>{
      const d=current.current;if(!d?.uncertain)return;
      let canonical=await api.data();if(!active())return;
      if(canonical.run_id!==runId||canonical.sealed)throw new Error("changed");
      let n=receipt(canonical,d.uncertain);
      if(n===null) {
        const op=d.uncertain;
        if(canonical.zones.flatMap(z=>z.recorded).some(r=>r.code===op.code&&r.zone===op.zone)) {
          const editable={...d,uncertain:null};await retain(editable);publish(editable);throw new Error("duplicate");
        }
        // The domain serializes writes and enforces one code+zone pair. A concurrent
        // first attempt can only win the same pair; a retry cannot add a duplicate.
        try {canonical=await api.add(op);}catch(e) {
          if(e instanceof ApiError&&e.status>=400&&e.status<500) {
            canonical=await api.data();
            n=receipt(canonical,op);
            if(n===null){const editable={...d,uncertain:null};await retain(editable);publish(editable);throw e;}
          } else throw e;
        }
        n=receipt(canonical,op);
      }
      if(n===null)throw new Error("uncertain");
      const next={...d,uncertain:null,savedNumbers:[...d.savedNumbers,n]};
      await retain(next);publish(next);setData(canonical);setSaved(true);await changed();
    },"uncertain");
  }
  async function syncQueue() {
    const store=storage.current;if(!store||!navigator.onLine)return;
    if(syncing.current){syncAgain.current=true;return;}
    syncing.current=true;if(active())setSyncBusy(true);
    try {
      await syncCaptures(store,api,points,new AbortController().signal);
      const pending=await store.pending();if(active())setQueue(pending);
      const entry=pending.find(x=>x.draft.clientId===current.current?.clientId);
      if(active()&&entry){publish(entry.draft);setSaved(true);setDelivery(entry.status);}
      // A prepared bootstrap can be old; foreground refresh is optional, never a cold-start prerequisite.
      const canonical=await api.data();
      const d=current.current;
      if(active()&&d&&canonical.run_id===runId&&canonical.checklist_version===d.edition&&
        canonical.identity?.actorId===d.scope?.actorId&&canonical.identity?.tenantId===d.scope?.tenantId)setData(canonical);
      if(active())await changed();
    } catch { /* Durable outbox remains pending until the next foreground retry. */ }
    finally {
      syncing.current=false;if(active())setSyncBusy(false);
      if(syncAgain.current&&active()){syncAgain.current=false;void syncQueue();}
    }
  }
  async function save() {
    await task(async()=>{
      const d=current.current;const point=points.find(p=>p.id===d?.pointId);
      if(!d||!point||saveProblem(d,point)||saved)return;
      if(!storage.current)throw new Error("storage");
      try {await storage.current.enqueue(d);}catch(reason) {throw new Error(reason instanceof Error&&reason.message==="changed"?"changed":"storage",{cause:reason});}
      if(!active())return;
      setSaved(true);setDelivery("pending");setQueue(await storage.current.pending());
      void syncQueue();
    },"save");
  }
  async function reset() {
    await task(async()=>{
      const d=current.current;if(!d||d.uncertain)return;
      const next={...freshCapture(runId,d.edition,contextId),scope:d.scope};await retain(next);publish(next);setSaved(false);setDelivery(null);setSuggestion(null);
    },"storage");
  }
  async function resolveConflict(clientId:string,choice:"keep_server"|"keep_local"|"retry") {
    await task(async()=>{
      const store=storage.current;if(!store)return;
      const entry=(await store.pending()).find(item=>item.draft.clientId===clientId);
      if(entry?.status!=="conflict")return;
      const snapshots=[...(entry.conflicts??[])];const snapshot=snapshots.at(-1);
      if(choice!=="retry"&&(!snapshot||!snapshot.record.revision))throw new Error("changed");
      if(snapshot&&choice!=="retry") {
        const photos=[];
        for(const photo of snapshot.record.photos) {
          const blob=snapshot.photos.find(p=>p.ref===photo.ref)?.blob??await api.photo(photo.ref,new AbortController().signal);
          photos.push({ref:photo.ref,blob});
        }
        snapshots[snapshots.length-1]={...snapshot,photos};
      }
      const next:PendingCapture={...entry,conflicts:snapshots,
        status:choice==="keep_server"?"superseded":"pending",
        ...(choice!=="retry"?{resolution:choice}:{}),
        ...(choice==="keep_local"&&snapshot?{replacement:{record:snapshot.record,requestId:crypto.randomUUID().replaceAll("-","")}}:{}),
      };
      await store.acknowledge(next);setQueue(await store.pending());
      if(current.current?.clientId===clientId)setDelivery(next.status);
      if(choice!=="keep_server")void syncQueue();
    },"save");
  }
  function appendWords(text:string) {
    const d=current.current;if(d)patch({words:[d.words.trim(),text].filter(Boolean).join("\n"),clarifications:[]});
  }
  function recording(value:boolean) {
    voiceActive.current=value;
    if(!value)queueMicrotask(()=>{if(active())void uploadPending();});
  }
  const refresh=async()=>{const current=await api.data();if(current.run_id!==runId)throw new Error("changed");setData(current);await changed();};
  return {draft,data,busy,error,refresh,saved,delivery,syncQueue,syncBusy,queue,resolveConflict,suggestion,patch,appendWords,recording,addPhotos,uploadPending,reusePhoto,suggest,select,checkClass,save,reconcile,reset};
}
