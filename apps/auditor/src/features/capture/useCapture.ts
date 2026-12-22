import { useEffect, useEffectEvent, useMemo, useRef, useState } from "react";
import { ApiError } from "../../api/stand";
import type { Point, Method } from "../../domain/schemas";
import { captureApi } from "./api";
import { type CaptureData, type CaptureCandidate, type Suggestion } from "./contracts";
import { captureStorage, compressCapture, type CaptureStorage } from "./storage";
import { freshCapture, invalidate, classInput, validClass, chooseCandidate, saveProblem, findingInput, receipt, type CaptureDraft } from "./model";

export function useCapture(method:Method,runId:string,contextId:string,points:readonly Point[],changed:()=>Promise<void>) {
  const api=useMemo(()=>captureApi(method),[method]);
  const [draft,setDraft]=useState<CaptureDraft|null>(null);
  const current=useRef<CaptureDraft|null>(null);
  const storage=useRef<CaptureStorage|null>(null);
  const alive=useRef(false);
  const generation=useRef(0);
  const request=useRef<AbortController|null>(null);
  const working=useRef(false);
  const voiceActive=useRef(false);
  const active=()=>alive.current;
  const [busy,setBusy]=useState(false);
  const [data,setData]=useState<CaptureData|null>(null);
  const [suggestion,setSuggestion]=useState<Suggestion|null>(null);
  const [error,setError]=useState<string|null>(null);
  const [saved,setSaved]=useState(false);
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
        const canonical=await api.data(abort.signal);
        if(canonical.run_id!==runId||canonical.sealed)throw new Error("changed");
        local=await captureStorage(runId);const recovered=await local.load();
        if(recovered&&recovered.edition!==canonical.checklist_version)throw new Error("changed");
        if(abort.signal.aborted){local.close();return;}
        storage.current=local;setData(canonical);
        const restored=recovered??freshCapture(runId,canonical.checklist_version,contextId);
        publish(restored);
        restoreAcknowledgement(restored,canonical);
      } catch(e) {if(!abort.signal.aborted&&active())setError(e instanceof Error&&e.message==="changed"?"changed":"load");}
    })();
    return ()=>{alive.current=false;abort.abort();request.current?.abort();local?.close();storage.current=null;};
  },[api,runId,contextId]);
  async function task(work:()=>Promise<void>,failure:string) {
    if(working.current||!active())return;
    working.current=true;setBusy(true);setError(null);
    try{await work();}catch(e){if(alive.current&&!(e instanceof DOMException&&e.name==="AbortError"))setError(e instanceof Error&&["changed","duplicate","uncertain","storage","limit"].includes(e.message)?e.message:failure);}
    finally{working.current=false;if(active())setBusy(false);}
  }
  async function uploadPending() {
    if(voiceActive.current)return;
    await task(async()=>{
      const initial=current.current;if(!initial)return;
      for(const photo of initial.photos.filter(p=>!p.ref)) {
        const abort=new AbortController();request.current=abort;
        const ref=await api.upload(runId,photo.blob,abort.signal);
        if(!active()||current.current?.runId!==runId)return;
        const next=invalidate(current.current,{photos:current.current.photos.map(p=>p.id===photo.id?{...p,ref}:p)});
        publish(next);await retain(next);
      }
    },"upload");
  }
  const retryPending=useEffectEvent(()=>{void uploadPending();});
  const initialized=draft!==null;
  useEffect(()=>{if(initialized)retryPending();},[initialized]);
  useEffect(()=>{
    const online=()=>{retryPending();};window.addEventListener("online",online);
    return ()=>{window.removeEventListener("online",online);};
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
    if(active())await uploadPending();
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
  async function save() {
    await task(async()=>{
      const d=current.current;const point=points.find(p=>p.id===d?.pointId);
      if(!d||!point||saveProblem(d,point)||saved)return;
      const canonical=await api.data();
      if(canonical.run_id!==runId||canonical.sealed)throw new Error("changed");
      // Existing findings remain canonical; never silently overwrite or duplicate them.
      if(canonical.zones.flatMap(z=>z.recorded).some(r=>r.code===point.code&&r.zone===point.zone))throw new Error("duplicate");
      const op=findingInput(d,point);const intent={...d,uncertain:op};
      await retain(intent);publish(intent);
      let result:CaptureData;
      try{result=await api.add(op);}catch{throw new Error("uncertain");}
      const n=receipt(result,op);if(n===null)throw new Error("uncertain");
      const next={...d,uncertain:null,savedNumbers:[...d.savedNumbers,n]};await retain(next);
      if(!active())return;
      publish(next);setData(result);setSaved(true);await changed();
    },"save");
  }
  async function reset() {
    await task(async()=>{
      const d=current.current;if(!d||d.uncertain)return;
      const next=freshCapture(runId,d.edition,contextId);await retain(next);publish(next);setSaved(false);setSuggestion(null);
    },"storage");
  }
  function appendWords(text:string) {
    const d=current.current;if(d)patch({words:[d.words.trim(),text].filter(Boolean).join("\n"),clarifications:[]});
  }
  function recording(value:boolean) {
    voiceActive.current=value;
    if(!value)queueMicrotask(()=>{if(active())void uploadPending();});
  }
  return {draft,data,busy,error,saved,suggestion,patch,appendWords,recording,addPhotos,uploadPending,reusePhoto,suggest,select,checkClass,save,reconcile,reset};
}
