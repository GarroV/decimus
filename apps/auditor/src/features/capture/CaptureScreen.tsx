import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation } from "react-router";
import type { ReactNode } from "react";
import type { CapturePhoto } from "./model";
import { saveProblem } from "./model";
import { CurrentPhotos } from "./CurrentPhotos";
import { RecordOversight } from "../oversight/RecordOversight";
import { ConflictCard, ConflictArchive } from "./ConflictCard";
import { useCapture } from "./useCapture";
import { useSession } from "../../session/SessionProvider";
import { useI18n, type Key } from "../../i18n";
import { useNav } from "../../shared/useNav";
import { Screen, FooterHint } from "../../shared/Screen";
import { Button, Card, H1, Label, Note } from "../../shared/ui";
import { VoiceInput } from "../../shared/VoiceInput";
import { matchesQuery } from "../../domain/catalogue";

function Photo({photo,children}:{photo:CapturePhoto;children:ReactNode}) {
  const url=useMemo(()=>URL.createObjectURL(photo.blob),[photo.blob]);
  useEffect(()=>()=>{URL.revokeObjectURL(url);},[url]);
  return <div className="min-w-0 rounded-lg border border-line p-s3"><img src={url} alt="" className="h-24 w-full rounded object-cover"/>{children}</div>;
}
export function CaptureScreen() {
  const {state,index,method,ctrl,preparedCapture,completion}=useSession();const nav=useNav();
  const location=useLocation();const context=new URLSearchParams(location.search).get("context")??"";
  const changed=useCallback(async()=>{await ctrl.refreshOnFocus();},[ctrl]);
  const runId=state.run?.id??"";
  return <CaptureForm key={runId} runId={runId} contextId={context} method={method} points={index.items} changed={changed} back={nav.back} boot={preparedCapture} readOnly={!!completion.context&&completion.context.phase!=="open"}/>;
}
type CaptureFormProps = {
  runId:string;contextId:string;method:Parameters<typeof useCapture>[0];points:Parameters<typeof useCapture>[3];changed:()=>Promise<void>;back:()=>void;
  boot?:Parameters<typeof useCapture>[5];readOnly:boolean;
};
function CaptureForm({runId,contextId,method,points,changed,back,boot,readOnly}:CaptureFormProps) {
  const {t,lang}=useI18n();const c=useCapture(method,runId,contextId,points,changed,boot);
  const {draft:d,data}=c;const camera=useRef<HTMLInputElement>(null);const gallery=useRef<HTMLInputElement>(null);
  const [voiceBusy,setVoiceBusy]=useState(false);const [manual,setManual]=useState(true);const [answer,setAnswer]=useState("");
  const [query,setQuery]=useState("");
  const point=points.find(p=>p.id===d?.pointId);const problem=d?saveProblem(d,point):null;
  const model=data?.model_service;const available=model?.available!==false;
  const frozen=readOnly||c.busy||voiceBusy||!!d?.uncertain||c.saved;
  const photosReady=!!d?.photos.length&&d.photos.every(p=>!!p.ref);
  const nf=new Intl.NumberFormat(lang);
  const readyPhotos=d?.photos.map(p=>({...p,ref:p.ref??p.id}))??[];
  const confirmClass=()=>{if(d?.classResult)c.patch({acceptedLevel:d.classResult.level},false);};
  const addAnswer=()=>{const question=d?.classResult?.need_fact;if(d&&question&&answer.trim()){c.patch({clarifications:[...d.clarifications,{question,answer:answer.trim()}]});setAnswer("");}};
  const errorKey=c.error?`capture.error.${c.error}` as Key:null;
  const pickedFiles=(input:HTMLInputElement)=>{const files=Array.from(input.files??[]);input.value="";if(files.length)void c.addPhotos(files);};
  const footer=d&&!readOnly?<>
    {d.uncertain?<Button wide variant="primary" disabled={c.busy} onClick={()=>{void c.reconcile();}}>{t("capture.reconcile")}</Button>:
      c.saved?<Button wide variant="primary" disabled={c.busy} onClick={()=>{void c.reset();}}>{t("capture.next")}</Button>:
      <Button wide variant="primary" disabled={frozen||!!problem} onClick={()=>{void c.save();}}>{t(c.busy?"capture.working":"capture.save")}</Button>}
    {problem&&!c.saved?<FooterHint>{t(`capture.need.${problem}`)}</FooterHint>:null}
  </>:null;
  return <Screen footer={footer} compact>
    <div className="flex items-center justify-between gap-s3"><H1>{t("capture.title")}</H1><Button small disabled={c.busy||voiceBusy} onClick={back}>{t("capture.back")}</Button></div>
    {errorKey?<Note tone="error" role="alert">{t(errorKey)}</Note>:null}
    {!d?<p>{t("capture.loading")}</p>:<>
      {c.saved?<Note tone={c.delivery==="conflict"?"error":"ok"} role="status">{t(c.delivery==="accepted"?"capture.saved":c.delivery==="superseded"?"capture.keptServer":c.delivery==="conflict"?"capture.conflict":"capture.localSaved")}</Note>:null}
      {c.saved&&c.delivery==="pending"?<Button small disabled={c.syncBusy} onClick={()=>{void c.syncQueue();}}>{t("capture.sync")}</Button>:null}
      <p className="text-meta text-ink-2">{t("capture.hint")}</p>
      {!available?<Note>{model.label||t("capture.aiNone")} {model.help}</Note>:null}
      <fieldset disabled={readOnly||c.busy||!!d.uncertain||c.saved} className="min-w-0 space-y-s4 border-0 p-0 m-0">
        <div className="grid grid-cols-2 gap-s3">
          <Button disabled={voiceBusy} onClick={()=>{camera.current?.click();}}>{t("capture.camera")}</Button>
          <Button disabled={voiceBusy} onClick={()=>{gallery.current?.click();}}>{t("capture.gallery")}</Button>
        </div>
        <input ref={camera} type="file" accept="image/*" capture="environment" className="hidden" onChange={e=>{pickedFiles(e.currentTarget);}}/>
        <input ref={gallery} type="file" accept="image/*" multiple className="hidden" onChange={e=>{pickedFiles(e.currentTarget);}}/>
        <CurrentPhotos photos={data?.current_photos??[]} zone={point?.zone??""} selected={d.photos.flatMap(p=>p.ref?[p.ref]:[])} disabled={frozen} onPick={ref=>{void c.reusePhoto(ref);}}/>
        <p className="text-meta">{t("capture.photos",{n:nf.format(d.photos.length),max:nf.format(20)})}</p>
        <div className="grid grid-cols-3 gap-s3">{d.photos.map((photo,i)=><Photo key={photo.id} photo={photo}>
          <p className="text-meta text-ink-2">{t(photo.ref?"capture.uploaded":"capture.waiting")}</p>
          <Button small aria-label={t("capture.remove",{n:nf.format(i+1)})} onClick={()=>{c.patch({photos:d.photos.filter(p=>p.id!==photo.id),selectedRefs:d.selectedRefs.filter(ref=>ref!==(photo.ref??photo.id)),assignmentConfirmed:false});}}>×</Button>
        </Photo>)}</div>
        {d.photos.some(p=>!p.ref)?<Button small onClick={()=>{void c.uploadPending();}}>{t("capture.retry")}</Button>:null}
        <Label htmlFor="capture-facts">{t("capture.facts")}</Label>
        <textarea id="capture-facts" className="input min-h-24 w-full" maxLength={4000} value={d.words} placeholder={t("capture.factsPlaceholder")} onChange={e=>{c.patch({words:e.target.value,clarifications:[]});}}/>
        </fieldset>
      <VoiceInput disabled={readOnly||c.busy||!!d.uncertain||c.saved||!available||model?.voice===false} onBusy={value=>{c.recording(value);setVoiceBusy(value);}} onText={c.appendWords}/>
      <fieldset disabled={frozen} className="min-w-0 space-y-s4 border-0 p-0 m-0">
        <Button wide disabled={!available||!photosReady||voiceBusy||(model?.photo===false&&!d.words.trim())} onClick={()=>{void c.suggest();}}>{t("capture.analyze")}</Button>
        {c.suggestion?<Card className="p-s4 space-y-s3">
          <h2 className="font-bold">{t("capture.proposals")}</h2>
          {c.suggestion.question?<p>{c.suggestion.question}</p>:null}
          {c.suggestion.photos_omitted?<Note tone="warn">{t("capture.omitted",{n:nf.format(c.suggestion.photos_omitted)})}</Note>:null}
          {c.suggestion.candidates.map((candidate,i)=>{
            const matching=points.filter(p=>p.code===candidate.code&&candidate.resolution.options.includes(p.zone));
            const resolved=matching.find(p=>p.zone===candidate.resolution.zone);
            return <div key={`${candidate.code}:${candidate.resolution.zone}:${String(i)}`} className="rounded-lg border border-line p-s3 space-y-s3">
              <p className="font-bold">{resolved?.title??matching[0]?.title??candidate.code}</p><p className="text-meta">{candidate.wording}</p>
              {candidate.flags.map(flag=><p key={flag} className="text-meta text-ink-2">{flag}</p>)}
              {resolved?<Button small onClick={()=>{c.select(candidate,resolved);}}>{t("capture.pick")} · {data?.zones.find(z=>z.code===resolved.zone)?.title}</Button>:
                <label className="block text-meta">{t("capture.pickZone")}<select className="input w-full" value="" onChange={e=>{const p=matching.find(p=>p.id===e.target.value);if(p)c.select(candidate,p);}}><option value="">{t("capture.choosePoint")}</option>{matching.map(p=><option key={p.id} value={p.id}>{data?.zones.find(z=>z.code===p.zone)?.title??p.zone}</option>)}</select></label>}
            </div>;
          })}
          <p className="text-meta text-ink-2">{t("capture.shared")}</p>
        </Card>:null}
        <Label htmlFor="capture-point">{t("capture.point")}</Label>
        <input className="input w-full" aria-label={t("capture.search")} placeholder={t("capture.search")} value={query} onChange={e=>{setQuery(e.target.value);}}/>
        <select id="capture-point" className="input w-full" value={d.pointId} onChange={e=>{c.patch({pointId:e.target.value,candidate:null,via:"manual",clarifications:[],text:d.text||d.words});}}><option value="">{t("capture.choosePoint")}</option>
          {data?.zones.map(zone=><optgroup key={zone.code} label={zone.title}>{points.filter(p=>p.zone===zone.code&&(p.id===d.pointId||matchesQuery(p,query))).map(p=><option value={p.id} key={p.id}>{p.code} · {p.title}</option>)}</optgroup>)}
        </select>
        {point?<>
          {data?.zones.find(z=>z.code===point.zone)?.previous.filter(p=>p.code===point.code).map((p,i)=><Note key={i}>{t("capture.previousFinding")}: {p.text}</Note>)}
          <Label htmlFor="capture-text">{t("capture.text")}</Label><textarea id="capture-text" className="input w-full min-h-20" maxLength={4000} value={d.text} onChange={e=>{c.patch({text:e.target.value},false);}}/>
          <fieldset className="min-w-0 rounded-lg border border-line p-s4"><legend>{t("capture.assignment")}</legend>
            <div className="flex flex-wrap gap-s4">{readyPhotos.map((photo,i)=><label key={photo.id} className="flex items-center gap-s3 p-s3"><input type="checkbox" checked={d.selectedRefs.includes(photo.ref)} onChange={e=>{c.patch({selectedRefs:e.target.checked?[...d.selectedRefs,photo.ref]:d.selectedRefs.filter(ref=>ref!==photo.ref),assignmentConfirmed:false});}}/>{nf.format(i+1)}</label>)}</div>
            <label className="flex items-center gap-s3 py-s3"><input type="checkbox" checked={d.assignmentConfirmed} disabled={!d.selectedRefs.length} onChange={e=>{c.patch({assignmentConfirmed:e.target.checked});}}/>{t("capture.assignmentConfirm")}</label>
          </fieldset>
          {!manual?<details><summary>{t("capture.criteria")}</summary><p className="whitespace-pre-wrap text-meta py-s3">{point.criteria}</p></details>:null}
          <Label htmlFor="capture-reading">{t("capture.reading")}</Label><input id="capture-reading" inputMode="decimal" className="input w-full" value={d.reading} onChange={e=>{c.patch({reading:e.target.value,readingConfirmed:false,readingSource:"human"});}}/>
          {d.reading.trim()?<label className="flex items-center gap-s3 py-s3"><input type="checkbox" checked={d.readingConfirmed} onChange={e=>{c.patch({readingConfirmed:e.target.checked});}}/>{t("capture.readingConfirm")}</label>:null}
          {d.selectedRefs.length>10?<Note tone="warn">{t("capture.classLimit")}</Note>:null}
          <Button wide disabled={!available||!photosReady||!d.assignmentConfirmed||!d.selectedRefs.length||d.selectedRefs.length>10||!!(d.reading.trim()&&!d.readingConfirmed)} onClick={()=>{void c.checkClass();}}>{t("capture.checkClass")}</Button>
          {d.classResult?<Note>
            <p>{d.classResult.reason}</p>
            {d.classResult.status==="ready"?<Button small className="mt-s3" aria-pressed={d.acceptedLevel===d.classResult.level} onClick={confirmClass}>{t("capture.acceptClass",{level:d.classResult.level??""})}</Button>:null}
            {d.classResult.status==="not_established"?<p>{t("capture.notEstablished")}</p>:null}
            {d.classResult.status==="needs_fact"?<><p>{d.classResult.need_fact}</p><Label htmlFor="capture-answer">{t("capture.answer")}</Label><textarea id="capture-answer" className="input w-full" value={answer} onChange={e=>{setAnswer(e.target.value);}}/><Button small disabled={!answer.trim()} onClick={addAnswer}>{t("capture.addAnswer")}</Button></>:null}
          </Note>:null}
          <Button small aria-expanded={manual} onClick={()=>{setManual(!manual);}}>{t("capture.manualClass")}</Button>
          {manual?<div className="rounded-lg border border-line p-s4"><p className="whitespace-pre-wrap text-meta">{point.criteria}</p><div className="mt-s3 flex flex-wrap gap-s3">{point.levels.filter(l=>["D1","D2","D3"].includes(l)).map(level=><Button key={level} small aria-pressed={d.acceptedLevel===level} onClick={()=>{c.patch({acceptedLevel:level},false);}}>{level}</Button>)}</div></div>:null}
          {d.acceptedLevel&&["D1","D2"].includes(d.acceptedLevel)&&data?.zones.find(z=>z.code===point.zone)?.previous.some(p=>p.code===point.code)?<label className="flex items-center gap-s3 py-s3"><input type="checkbox" checked={d.repeat} onChange={e=>{c.patch({repeat:e.target.checked},false);}}/>{t("capture.repeat")}</label>:null}
        </>:null}
      </fieldset>
      <p className="text-meta text-ink-2">{t("capture.draftHint")}</p>
      {c.queue.length?<details><summary>{t("capture.queue",{n:nf.format(c.queue.length)})}</summary>
        {c.queue.map(entry=><Card key={entry.draft.clientId} className="my-s3 p-s3">
          <p>{data?.zones.flatMap(zone=>zone.recorded).find(record=>record.n===entry.number)?.text??entry.draft.text}</p><p className="text-meta">{t(entry.status==="accepted"?"capture.saved":entry.status==="superseded"?"capture.keptServer":entry.status==="conflict"?"capture.conflict":"capture.localSaved")}</p>
          {entry.status==="conflict"?<ConflictCard entry={entry} busy={c.busy||c.syncBusy} resolve={c.resolveConflict}/>:null}
          <ConflictArchive entry={entry}/>
          {data&&entry.status==="accepted"&&entry.number!==undefined?<RecordOversight key={data.zones.flatMap(zone=>zone.recorded).find(record=>record.n===entry.number)?.revision??entry.number} method={method} data={data} number={entry.number} points={points} onChanged={()=>{void c.refresh();}}/>:null}
          <p className="text-meta">{t(entry.ai?.status==="checked"?"capture.aiChecked":entry.ai?.status==="pending"?"capture.aiPending":"capture.aiNone")}</p>
        </Card>)}
      </details>:null}
      <Button small disabled={frozen} onClick={()=>{if(c.saved||window.confirm(t("capture.resetConfirm")))void c.reset();}}>{t("capture.next")}</Button>
    </>}
  </Screen>;
}
