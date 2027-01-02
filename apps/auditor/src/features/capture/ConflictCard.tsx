/** A human choice retains the local evidence and the server revision before replacement. */
import { useI18n } from "../../i18n";
import { useEffect, useMemo } from "react";
import { Button, Note } from "../../shared/ui";
import type { PendingCapture } from "./storage";
export function ConflictCard({entry,busy,resolve}:{entry:PendingCapture;busy:boolean;
  resolve:(id:string,choice:"keep_server"|"keep_local"|"retry")=>Promise<void>}) {
  const {t}=useI18n();const remote=entry.conflicts?.at(-1)?.record;
  return <Note tone="warn">
    <p className="font-bold">{t("capture.localRevision")}</p><p>{entry.draft.acceptedLevel} · {entry.draft.text}</p>
    {remote&&entry.reason==="record"?<><p className="font-bold mt-s3">{t("capture.serverRevision")}</p><p>{remote.level} · {remote.text}</p>
      <p className="text-meta my-s3">{t("capture.resolveHint")}</p>
      <div className="flex flex-wrap gap-s3">
        <Button small disabled={busy} onClick={()=>{void resolve(entry.draft.clientId,"keep_server");}}>{t("capture.keepServer")}</Button>
        <Button small disabled={busy||!remote.revision} onClick={()=>{if(window.confirm(t("capture.replaceConfirm")))void resolve(entry.draft.clientId,"keep_local");}}>{t("capture.keepLocal")}</Button>
      </div></>:<Button small disabled={busy} onClick={()=>{void resolve(entry.draft.clientId,"retry");}}>{t("capture.retryConflict")}</Button>}
  </Note>;
}

export function ConflictArchive({entry}:{entry:PendingCapture}) {
  const {t}=useI18n();
  if(!entry.conflicts?.length||entry.status==="conflict")return null;
  return <details className="mt-s3"><summary>{t("capture.resolutionHistory")}</summary>
    <p>{t("capture.localRevision")}: {entry.draft.acceptedLevel} · {entry.draft.text}</p>
    <div className="flex flex-wrap gap-s3">{entry.draft.photos.map(photo=><ArchivePhoto key={photo.id} blob={photo.blob}/>)}</div>
    {entry.conflicts.map((snapshot,i)=><div key={i}><p>{t("capture.serverRevision")}: {snapshot.record.level} · {snapshot.record.text}</p>
      <div className="flex flex-wrap gap-s3">{snapshot.photos.map(photo=><ArchivePhoto key={photo.ref} blob={photo.blob}/>)}</div>
    </div>)}
  </details>;
}
function ArchivePhoto({blob}:{blob:Blob}) {
  const url=useMemo(()=>URL.createObjectURL(blob),[blob]);
  useEffect(()=>()=>{URL.revokeObjectURL(url);},[url]);
  return <img src={url} alt="" className="max-h-24 max-w-36 rounded object-contain"/>;
}
