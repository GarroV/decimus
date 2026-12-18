import { useState } from "react";
import { standApi } from "../../api/stand";
import { focusCanSave, focusKey, focusPhotoRefs } from "../../domain/focus";
import { MAX_PHOTO_BYTES, MAX_PHOTOS } from "../../domain/run";
import type { FocusCheck, Photo } from "../../domain/schemas";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { SecureImage } from "../../shared/SecureImage";
import { Button, Tag } from "../../shared/ui";
import { useNav } from "../../shared/useNav";
import { inMiniApp, nativeAction } from "../../shared/miniHost";

/** Shared evidence; informational photos never create a scored observation. */
export function FocusCheckCard({check}: {check: FocusCheck}) {
  const {t} = useI18n();
  const {method, state, index, saveFocus, focusSaving} = useSession();
  const nav = useNav();
  const [added, setAdded] = useState<Photo[]>([]);
  const [removed, setRemoved] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedPhoto, setExpandedPhoto] = useState<string | null>(null);
  const photos = [...check.photos, ...added].filter((photo, i, all) =>
    !removed.includes(photo.ref ?? photo.id) && all.findIndex(p => (p.ref ?? p.id) === (photo.ref ?? photo.id)) === i);
  const busy = uploading || focusSaving;
  const photoRequired = check.kind === "info" || check.requires_photo;
  const status = check.status === "recorded" ? "focus.recorded" : check.status === "issue" ? "focus.issueSaved" : check.status === "ok" ? "focus.goodSaved" : "focus.pending";
  const inputId = "focus-photo-" + focusKey(check);
  const save = async (answer: "ok" | "recorded" | "pending", evidence: readonly Photo[] = photos) => {
    setError(null);
    try {
      await saveFocus({check_id: check.id, zone: check.zone, status: answer, photos: focusPhotoRefs(evidence)});
      setAdded([]); setRemoved([]);
    } catch (failure) {
      setRemoved([]);
      setError(failure instanceof Error ? failure.message : t("error.generic"));
    }
  };
  const upload = async (files: FileList | null) => {
    const list = Array.from(files ?? []);
    if (!list.length) return;
    if (photos.length + list.length > MAX_PHOTOS) { setError(t("editor.errLimit")); return; }
    if (list.some(file => file.size > MAX_PHOTO_BYTES)) { setError(t("editor.errSize")); return; }
    setError(null); setUploading(true);
    try {
      const evidence = [...photos];
      for (const file of list) {
        const photo = await standApi.uploadPhoto(method, file);
        setAdded(before => [...before, photo]);
        evidence.push(photo);
      }
      await save(check.kind === "info" ? "recorded" : "ok", evidence);
    } catch (failure) { setError(failure instanceof Error ? failure.message : t("editor.errUpload")); }
    finally { setUploading(false); }
  };
  const candidates = check.candidate_findings.length ? check.candidate_findings : (state.run?.records ?? []).flatMap(record =>
    record.server_n !== undefined && check.candidate_finding_numbers.includes(record.server_n) ? [{n: record.server_n, text: record.text}] : []);
  const issuePoint = index.items.find(p => check.item_codes.includes(p.code) && check.zones.includes(p.zone) && p.zone === state.run?.zone)
    ?? index.items.find(p => check.item_codes.includes(p.code) && check.zones.includes(p.zone));
  const openIssue = () => {
    if (inMiniApp) {
      void nativeAction("analyze-focus:" + encodeURIComponent(check.id) + ":" + encodeURIComponent(check.zone))
        .catch((reason: unknown) => { setError(reason instanceof Error ? reason.message : t("error.generic")); });
    } else if (issuePoint) nav.openEditor({context: issuePoint.id});
  };
  return <article className="border-b border-line p-s6 last:border-b-0" data-focus-check={focusKey(check)}>
    <div className="flex flex-wrap items-center justify-between gap-s3">
      <h3 className="text-body font-semibold">{check.title}</h3>
      <Tag tone={check.terminal ? "ok" : "neutral"}>{t(status)}</Tag>
    </div>
    <p className="mt-s2 text-meta text-ink-2">{t(check.required ? "focus.required" : "focus.optional")}{check.kind === "info" ? " · " + t("focus.noScore") : ""}</p>
    {check.guidance ? <details className="mt-s3 text-meta text-ink-2"><summary className="cursor-pointer">{t("focus.guidance")}</summary><p className="mt-s2 whitespace-pre-wrap">{check.guidance}</p></details> : null}
    {check.applicability ? <p className="mt-s2 text-meta text-ink-2">{check.applicability}</p> : null}
    {photoRequired && !photos.length ? <p className="mt-s3 text-meta">{t("focus.photoAlways")}</p> : null}
    {photoRequired || photos.length ? <>
      <div className="mt-s4 flex flex-wrap gap-s4">
        {photos.map(photo => <span key={photo.ref ?? photo.id} className="relative">
          <button type="button" aria-label={t("focus.viewPhoto")} onClick={() => { setExpandedPhoto(photo.original ?? photo.data); }}><SecureImage src={photo.data} alt={t("focus.photoAlt")} className="h-[76px] w-[90px] rounded-control border border-line object-cover" /></button>
          <button type="button" disabled={busy} aria-label={t("editor.removePhoto")} className="absolute -right-s2 -top-s2 rounded-full border border-line bg-surface px-s2" onClick={() => {
            const remaining = photos.filter(value => (value.ref ?? value.id) !== (photo.ref ?? photo.id));
            setRemoved(before => [...before, photo.ref ?? photo.id]);
            void save(remaining.length ? check.kind === "info" ? "recorded" : "ok" : "pending", remaining);
          }}>×</button>
        </span>)}
      </div>
      {expandedPhoto ? <div className="mt-s4 space-y-s3"><Button small onClick={() => { setExpandedPhoto(null); }}>{t("focus.closePhoto")}</Button><SecureImage src={expandedPhoto} alt={t("focus.photoAlt")} className="max-h-[65vh] w-full rounded-control object-contain" /></div> : null}
      <label className="mt-s4 inline-flex cursor-pointer rounded-control border border-line px-s5 py-s4 text-meta" htmlFor={inputId}>{t(uploading ? "focus.uploading" : "focus.addPhotos")}</label>
      <input id={inputId} className="sr-only" type="file" accept="image/*" capture="environment" multiple disabled={busy} onChange={event => { void upload(event.target.files); event.target.value = ""; }} />
    </> : null}
    <div className="mt-s4 flex flex-wrap gap-s3">
      {!photoRequired ? <Button small variant="primary" disabled={busy || !focusCanSave(check, photos)} onClick={() => { void save("ok"); }}>{t(focusSaving ? "status.saving" : "point.good")}</Button> : null}
      {error && added.length ? <Button small disabled={busy} onClick={() => { void save(check.kind === "info" ? "recorded" : "ok"); }}>{t("focus.retrySave")}</Button> : null}
      {photos.length ? <Button small disabled={busy} onClick={openIssue}>{t("focus.analyze")}</Button> : null}
    </div>
    {candidates.filter(record => check.finding_numbers.includes(record.n)).map(record => <p key={record.n} className="mt-s3 text-meta text-ink-2">{t("focus.autoLinked", {text: record.text})}</p>)}
    {error ? <p className="mt-s3 text-meta text-err" role="alert">{error}</p> : null}
  </article>;
}
