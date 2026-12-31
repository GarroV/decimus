import { WalkCoverage } from "../oversight/RecordOversight";
import { useRef, useState } from "react";
import { useI18n, type Key } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Button, Card, H1, Note } from "../../shared/ui";
import { Screen } from "../../shared/Screen";
import { useNav } from "../../shared/useNav";
import { Link } from "react-router";
import { paths } from "../../shared/paths";
import { privateFile } from "../../shared/miniHost";

/** One review surface for locally closed walks and the existing authoritative report pipeline. */
export function CompletionScreen() {
  const {completion:c,method}=useSession();const {t,lang}=useI18n();const nav=useNav();
  const [skip,setSkip]=useState(false);const gallery=useRef<HTMLInputElement>(null);
  const context=c.context;if(!context)return null;
  const open=context.phase==="open",nf=new Intl.NumberFormat(lang);
  const photos=[...context.focus.checks.flatMap(check=>check.photos.flatMap(photo=>photo.ref?[{id:photo.ref}]:[])),...(context.photos??[]).map(photo=>({id:photo.id})),
    ...c.entries.flatMap(entry=>entry.draft.photos.map(photo=>({id:photo.ref??photo.id})))];
  const unique=[...new Map(photos.map(photo=>[photo.id,photo])).values()];
  const review=c.review;
  const errorKeys=["unsaved","conflict","rules","unanswered","unconfirmed","photos","storage","auth"];
  const errorKey=c.error&&errorKeys.includes(c.error)?`completion.error.${c.error}` as Key:"completion.error.server";
  async function download() {
    const response=await privateFile("/api/current/report.pdf");
    const blob=await response.blob(),url=URL.createObjectURL(blob);
    const a=document.createElement("a");a.href=url;a.download="inspection-report.pdf";a.click();URL.revokeObjectURL(url);
  }
  const footer=<>
    {open?<Button wide variant="primary" disabled={c.busy} onClick={()=>{void c.close();}}>{t("completion.closeLocal")}</Button>:null}
    {context.phase==="closed_local"?<Button wide variant="primary" disabled={c.busy} onClick={()=>{void c.sync();}}>{t("completion.sync")}</Button>:null}
    {context.phase==="ready"&&!review?<Button wide variant="primary" disabled={c.busy} onClick={()=>{void c.loadReview();}}>{t("completion.review")}</Button>:null}
    {context.phase==="ready"&&review?<Button wide variant="primary" disabled={c.busy} onClick={()=>{if(window.confirm(t("completion.submitConfirm")))void c.submit(skip);}}>{t("completion.submit")}</Button>:null}
    {context.phase==="finalizing"?<Button wide disabled={c.busy} onClick={()=>{void c.status();}}>{t("completion.checkStatus")}</Button>:null}
    {context.phase==="completed"?<Button wide variant="primary" onClick={()=>{void download();}}>{t("completion.pdf")}</Button>:null}
  </>;
  return <Screen compact footer={footer}>
    <div className="flex items-center justify-between gap-s3"><H1>{t("completion.title")}</H1>{open?<Button small onClick={nav.backToWalk}>{t("completion.back")}</Button>:null}</div>
    <Note role="status">{t(`completion.phase.${context.phase}`)}</Note>
    {c.error?<Note tone="error" role="alert">{t(errorKey)}</Note>:null}
    <p className="text-meta">{t("completion.localOnly")}</p>
    <p>{t("completion.entries",{n:nf.format(c.entries.length)})}</p>
    {open&&c.focus?.enabled?<>
      <Button small disabled={c.busy} onClick={()=>{gallery.current?.click();}}>{t("completion.addPhoto")}</Button>
      <input ref={gallery} type="file" className="hidden" accept="image/*" onChange={event=>{
        const file=event.currentTarget.files?.[0];event.currentTarget.value="";if(file)void c.addPhoto(file);
      }}/>
      {c.focus.checks.filter(check=>check.required||!check.terminal).map(check=>{
        const key=check.id+":"+check.zone,intent=context.checks[key];
        const selected=intent?.photoIds??check.photos.flatMap(photo=>photo.ref?[photo.ref]:[]);
        const pick=(status:"ok"|"issue",photoIds=selected)=>{void c.setCheck(key,{check_id:check.id,zone:check.zone,status,photos:[],photoIds});};
        return <Card key={key} className="p-s4 space-y-s3">
          <p className="font-bold">{check.title}</p><p className="text-meta">{check.guidance}</p>
          {(check.requires_photo||check.kind==="info")?<p className="text-meta">{t("completion.photoRequired")}</p>:null}
          <div className="flex flex-wrap gap-s3">{unique.map((photo,i)=><label key={photo.id} className="flex items-center gap-s3 p-s3"><input type="checkbox" disabled={c.busy} checked={selected.includes(photo.id)} onChange={event=>{
            pick(intent?.status==="issue"?"issue":"ok",event.target.checked?[...selected,photo.id]:selected.filter(id=>id!==photo.id));
          }}/>{t("completion.photoNumber",{n:nf.format(i+1)})}</label>)}</div>
          <div className="flex flex-wrap gap-s3">
            <Button small disabled={c.busy} aria-pressed={(intent?.status??check.status)==="ok"} onClick={()=>{pick("ok");}}>{t("completion.checkOk")}</Button>
            {check.kind==="violation"?<Button small disabled={c.busy} aria-pressed={(intent?.status??check.status)==="issue"} onClick={()=>{pick("issue");}}>{t("completion.checkIssue")}</Button>:null}
          </div>
        </Card>;
      })}
    </>:null}
    {context.phase==="conflict"?<Note tone="warn"><p>{t("completion.conflict")}</p>
      {c.entries.some(entry=>entry.status==="conflict")?<Link to={paths.capture(method)} className="underline">{t("capture.conflict")}</Link>:null}
      <details><summary>{t("completion.bothStates")}</summary><p>{context.closedState?.run?.records.map(row=>row.text).join(" · ")}</p><p>{context.remoteState?.run?.records.map(row=>row.text).join(" · ")}</p></details>
      {context.problem==="state"?<div className="flex flex-wrap gap-s3">
        <Button small disabled={c.busy} onClick={()=>{void c.resolveState("server");}}>{t("capture.keepServer")}</Button>
        <Button small disabled={c.busy} onClick={()=>{if(window.confirm(t("capture.replaceConfirm")))void c.resolveState("local");}}>{t("capture.keepLocal")}</Button>
      </div>:<Button small disabled={c.busy} onClick={()=>{void c.retry();}}>{t("completion.retry")}</Button>}
    </Note>:null}
    {context.phase==="ready"&&review?<Card className="p-s4 space-y-s3">
      <h2 className="font-bold">{t("completion.authoritative")}</h2>
      <WalkCoverage method={method} data={review.data}/>
      <p>{review.summary.pct===null?t("completion.scoreUnknown"):new Intl.NumberFormat(lang,{style:"percent",maximumFractionDigits:2}).format(review.summary.pct/100)} · {review.summary.grade}</p>
      <p className="text-meta">{t("completion.manualLanguage")}</p>
      <label>{t("completion.reportLanguage")}<select className="input w-full" value={context.reportLang} disabled={c.busy} onChange={event=>{void c.loadReview(event.target.value);}}>
        {review.report_langs.map(language=><option key={language.code} value={language.code}>{language.label}</option>)}
      </select></label>
      {review.data.zones.flatMap(zone=>zone.recorded).map(record=><p key={record.n}>{record.code} · {record.level} · {record.text}</p>)}
      {review.data.offline_clients?.filter(client=>client.status==="open"&&client.client_id!==context.clientId).map(client=><Note key={client.client_id} tone="warn"><p>{t("completion.otherDevice")}</p>
        <Button small disabled={c.busy} onClick={()=>{if(window.confirm(t("completion.abandonConfirm")))void c.abandon(client.client_id);}}>{t("completion.abandon")}</Button>
      </Note>)}
      <label className="flex items-center gap-s3"><input type="checkbox" checked={skip} onChange={event=>{setSkip(event.target.checked);}}/>{t("completion.skipInfo")}</label>
    </Card>:null}
    {["closed_local","ready","conflict"].includes(context.phase)?<Button small disabled={c.busy||!navigator.onLine} onClick={()=>{if(window.confirm(t("completion.reopenConfirm")))void c.reopen();}}>{t("completion.reopen")}</Button>:null}
  </Screen>;
}
