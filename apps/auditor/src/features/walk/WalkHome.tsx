import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { nativeAction, technicalChecksAvailable } from "../../shared/miniHost";
import { Button, H1 } from "../../shared/ui";
import { useNav } from "../../shared/useNav";
import { Coverage } from "./Coverage";
import { ZoneList } from "./ZoneList";

export function WalkHome() {
  const {t}=useI18n();
  const {state,ctrl,notify}=useSession();
  const nav=useNav();
  const isTrue=state.run?.mode === "true";
  const open=(action:string)=>{void ctrl.flush().then(()=>nativeAction(action)).catch((error:unknown)=>{notify(error instanceof Error?error.message:t("error.generic"));});};
  return <>
    <H1>{t(isTrue?"walk.titleTrue":"walk.titleNormal")}</H1>
    <div className="flex flex-wrap gap-s3">
      <Button small onClick={()=>{open("information");}}>{t("walk.info")}</Button>
      {technicalChecksAvailable() ? <Button small onClick={()=>{open("technical");}}>{t("head.technical")}</Button> : null}
    </div>
    <div className="grid grid-cols-2 gap-s3">
      <Button variant="primary" wide onClick={()=>{nav.openEditor({});}} data-testid="add-record">{t("walk.add")}</Button>
      <Button wide onClick={()=>{open("extras");}}>{t("walk.quickInput")}</Button>
    </div>
    <Coverage/><ZoneList/>
  </>;
}
