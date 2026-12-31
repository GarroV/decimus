import { useCallback, useMemo, useEffect, useState } from "react";
import type { Method, Point } from "../../domain/schemas";
import { useI18n, type Key } from "../../i18n";
import { captureApi } from "../capture/api";
import type { CaptureData } from "../capture/contracts";
import { reading, type Copy } from "./contracts";
import { OversightPanel } from "./OversightPanel";

export function RecordOversight({method,data,number,points,onChanged}:{method:Method;data:CaptureData;
  number:number;points:readonly Point[];onChanged:()=>void|Promise<void>}) {
  const {t}=useI18n();
  const transport=useMemo(()=>captureApi(method).oversight,[method]);
  const itemLabel=useCallback((code:string)=>points.find(point=>point.code===code)?.title??code,[points]);
  const copy:Copy={
    title:t("oversight.title"),refresh:t("oversight.refresh"),recover:t("oversight.recover"),accept:t("oversight.accept"),reject:t("oversight.reject"),
    apply:t("oversight.apply"),candidate:t("oversight.candidate"),code:t("oversight.code"),propose:t("oversight.propose"),
    error:t("oversight.error"),stale:t("oversight.stale"),
    coverage:Object.fromEntries(["no_support","partial","pending","checked","unavailable"].map(key=>[key,t(`oversight.coverage.${key}` as Key)])) as Copy["coverage"],
    status:Object.fromEntries(["pending","accepted_pending","rejected","applied","published"].map(key=>[key,t(`oversight.status.${key}` as Key)])) as Copy["status"],
  };
  return <OversightPanel runId={data.run_id} recordId={String(number)} checklistVersion={data.checklist_version}
    transport={transport} copy={copy} itemLabel={itemLabel} onChanged={onChanged}
    canReview={data.oversight?.can_review===true&&!data.sealed} canAdmin={data.oversight?.can_admin===true}/>;
}

/** Derived from current server revisions, with explicit unsupported photo/audio stages. */
export function WalkCoverage({method,data}:{method:Method;data:CaptureData}) {
  const {t,lang}=useI18n();const [result,setResult]=useState<{checked:number;total:number}|null>(null);
  const number=data.zones.flatMap(zone=>zone.recorded)[0]?.n;
  useEffect(()=>{
    if(number===undefined)return;
    const abort=new AbortController();
    void captureApi(method).oversight({run_id:data.run_id,record_id:String(number)},abort.signal).then(raw=>{
      if(!abort.signal.aborted)setResult(reading(raw).ai_coverage?.text??null);
    }).catch(()=>undefined);
    return ()=>{abort.abort();};
  },[method,data.run_id,number]);
  const nf=new Intl.NumberFormat(lang);
  return <p className="text-meta" role="status">{result?t("oversight.walkCoverage",{checked:nf.format(result.checked),total:nf.format(result.total)}):t("oversight.coverage.unavailable")}</p>;
}
