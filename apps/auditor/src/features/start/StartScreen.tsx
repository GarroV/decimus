import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { ApiError, standApi, type StartInput } from "../../api/stand";
import type { Mode } from "../../domain/schemas";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { today } from "../../shared/dates";
import { inMiniApp } from "../../shared/miniHost";
import { Screen } from "../../shared/Screen";
import { Button, H1, Label, Note } from "../../shared/ui";
import { ModeCard } from "./ModeCard";

export function StartScreen() {
  const { t,lang }=useI18n();
  const {method,state,busy,ctrl,notify}=useSession();
  const navigate=useNavigate();
  const options=useQuery({queryKey:["start-options",lang],queryFn:()=>standApi.options(method)});
  const [unit,setUnit]=useState("");
  const [checklist,setChecklist]=useState("");
  const [kind,setKind]=useState("");
  const [speech,setSpeech]=useState("");
  const mode=state.preferred;
  const choose=(next:Mode) => { ctrl.update(s=>({...s,preferred:next})); };
  const begin=async () => {
    if (!options.data) return;
    const input:StartInput={unit:unit.trim(), date:today(), auditor:options.data.auditor, mode,
      checklist:checklist || options.data.checklists[0]?.code,
      kind:kind || options.data.kinds[0]?.code,
      speech_lang:speech || options.data.default_lang || options.data.langs[0]?.code};
    for (let attempt=0;attempt<3;attempt++) {
      try {
        await ctrl.start(input);
        if (inMiniApp) { window.location.reload(); return; }
        void navigate("walk"); return;
      } catch(error) {
        if (error instanceof ApiError && (error.need === "replace" || error.need === "unit_new")) {
          if (!window.confirm(error.message)) return;
          if (error.need === "replace") input.replace=true;
          else input.add_unit=true;
          continue;
        }
        notify(error instanceof Error ? error.message : t("error.generic")); return;
      }
    }
  };
  return <Screen footer={<Button variant="primary" wide disabled={busy || !unit.trim() || !options.data?.can_start} onClick={()=>{void begin();}} data-testid="start">{t(busy?"start.beginning":"start.begin")}</Button>}>
    <H1>{t("head.newInspection")}</H1>
    <div className="grid grid-cols-2 gap-s4">
      <ModeCard mode="normal" selected={mode === "normal"} onSelect={choose}/>
      <ModeCard mode="true" selected={mode === "true"} onSelect={choose}/>
    </div>
    {options.isError ? <Note tone="error">{options.error.message}</Note> : null}
    {options.data && !options.data.can_start ? <Note>{t("start.noAccess")}</Note> : null}
    <div>
      <Label htmlFor="unit">{t("start.unit")}</Label>
      <input id="unit" list="available-units" className="input" value={unit} placeholder={t("start.unitHint")} maxLength={150} onChange={event=>{setUnit(event.target.value);}}/>
      <datalist id="available-units">{options.data?.units.map(name=><option key={name} value={name}/>)}</datalist>
    </div>
    <p className="text-meta text-ink-3">{options.data?.auditor} {new Intl.DateTimeFormat(lang,{dateStyle:"medium"}).format(new Date())}</p>
    <details className="rounded-control border border-line p-s4">
      <summary className="cursor-pointer text-dense">{t("start.parameters")}</summary>
      <div className="mt-s4 grid gap-s4 sm:grid-cols-3">
        <label className="text-meta">{t("start.checklist")}<select className="input" value={checklist || options.data?.checklists[0]?.code || ""} onChange={event=>{setChecklist(event.target.value);}}>{options.data?.checklists.map(value=><option key={value.code} value={value.code}>{value.name}</option>)}</select></label>
        <label className="text-meta">{t("start.kind")}<select className="input" value={kind || options.data?.kinds[0]?.code || ""} onChange={event=>{setKind(event.target.value);}}>{options.data?.kinds.map(value=><option key={value.code} value={value.code}>{value.title}</option>)}</select></label>
        <label className="text-meta">{t("start.language")}<select className="input" value={speech || options.data?.default_lang || ""} onChange={event=>{setSpeech(event.target.value);}}>{options.data?.langs.map(value=><option key={value.code} value={value.code}>{value.label}</option>)}</select></label>
      </div>
    </details>
  </Screen>;
}
