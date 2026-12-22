import { useState } from "react";
import { useSession } from "../../session/SessionProvider";
import { useI18n } from "../../i18n";
import { Button, Label } from "../../shared/ui";
import { VoiceInput } from "../../shared/VoiceInput";

export function VisitNotes() {
  const {state,ctrl,busy,notify}=useSession();
  const {t,lang}=useI18n();
  const number=new Intl.NumberFormat(lang);
  const [open,setOpen]=useState(false);
  const [voiceBusy,setVoiceBusy]=useState(false);
  const run=state.run;
  if(!run)return null;
  const notes=(run.extras??[]).filter(note=>note.code==="NOTE"&&note.level==="R");
  const text=run.visit_note_draft??"";
  const update=(value:string)=> { ctrl.update(current=>current.run?{...current,run:{...current.run,visit_note_draft:value}}:current); };
  async function save() {
    try {await ctrl.saveNote({text,number:run?.visit_note_number,expected:run?.visit_note_expected});}
    catch(error){notify(error instanceof Error && error.message !== "note-unavailable"?error.message:t("error.generic"));}
  }
  return <details className="card p-s4 my-s4" open={open} onToggle={event=> { setOpen(event.currentTarget.open); }}>
    <summary className="cursor-pointer font-semibold">{t("notes.title")} · {number.format(notes.length)}</summary>
    {open?<div>
      <p className="text-meta text-ink-2 mt-s3">{t("notes.hint")}</p>
      {notes.map(note=><div key={note.id} className="mt-s4">
        <p className="whitespace-pre-wrap">{note.text}</p>
        <Button small disabled={busy||voiceBusy} onClick={()=> { ctrl.update(current=>current.run?{...current,run:{...current.run,visit_note_draft:note.text,visit_note_number:note.server_n,visit_note_expected:note.note_revision}}:current); }}>{t("notes.edit")}</Button>
      </div>)}
      <Label htmlFor="visit-note-text">{t(run.visit_note_number?"notes.edit":"notes.add")}</Label>
      <textarea id="visit-note-text" className="input w-full mt-s3" rows={3} value={text} disabled={busy}
        onChange={event=> { update(event.target.value); }} aria-describedby="visit-note-limit"/>
      <p id="visit-note-limit" className="text-meta text-ink-2">{t("notes.limit",{n:number.format(text.length),max:number.format(1000)})}</p>
      <VoiceInput onBusy={setVoiceBusy} onText={words=>{const current=ctrl.getSnapshot().state.run?.visit_note_draft??"";update(current+(current&&!/\s$/.test(current)?" ":"")+words);}}/>
      <div className="mt-s4 flex flex-wrap gap-s3">
        <Button variant="primary" disabled={busy||voiceBusy||!text.trim()||text.length>1000} onClick={()=>{void save();}}>{t("notes.save")}</Button>
        {run.visit_note_number?<Button disabled={busy||voiceBusy} onClick={()=> { ctrl.update(current=>current.run?{...current,run:{...current.run,visit_note_draft:"",visit_note_number:null,visit_note_expected:null}}:current); }}>{t("notes.cancel")}</Button>:null}
      </div>
    </div>:null}
  </details>;
}
