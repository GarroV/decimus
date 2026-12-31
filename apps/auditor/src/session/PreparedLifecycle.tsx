import { useRef, useState } from "react";
import { Button, Note } from "../shared/ui";
import { changePrepared, compatiblePrepared, lifecycleDecision, pendingSummary,
  type LifecycleReason, type PendingSummaryPort, type PreparedContract, type PreparedIdentity } from "./offline";

export type PreparedLifecycleKey="preparedLifecycle.clear"|"preparedLifecycle.logout"|
  "preparedLifecycle.confirmLogout"|"preparedLifecycle.update"|"preparedLifecycle.updateReady"|
  "preparedLifecycle.ready"|"preparedLifecycle.identity"|"preparedLifecycle.legacy"|
  "preparedLifecycle.locked"|"preparedLifecycle.incompatible"|"preparedLifecycle.pending"|
  "preparedLifecycle.unknown"|"preparedLifecycle.missing"|"preparedLifecycle.error";
export type PreparedLifecycleProps={
  runId:string;preparedId:string;identity:PreparedIdentity;contract:PreparedContract;
  onChanged:(action?:"clear"|"logout"|"update")=>void|Promise<void>;onLogout:()=>void|Promise<void>;
  t:(key:PreparedLifecycleKey)=>string;
  /** Must include unsaved drafts/photos, non-terminal outbox entries and whole-walk intents. */
  pending?:PendingSummaryPort;
  exclusive?:(work:()=>Promise<void>)=>Promise<void>;
  update?:{contract:PreparedContract;apply:()=>void|Promise<void>};
};

/** Host must flush/freeze capture writers while invoking lifecycle actions. No implicit reload. */
export function PreparedLifecycle(props:PreparedLifecycleProps) {
  const [state,setState]=useState<LifecycleReason|"error">("ready");
  const [busy,setBusy]=useState(false),[confirm,setConfirm]=useState(false);
  const running=useRef(false);
  async function act(action:"clear"|"logout"|"update") {
    if(running.current)return;
    running.current=true;setBusy(true);
    try {
      const work=async()=>{
      let result:LifecycleReason;
      if(action==="update") {
        result=lifecycleDecision("update",await pendingSummary(props.runId,props.pending));
        if(result==="ready"&&props.update&&!compatiblePrepared(props.contract,props.update.contract))result="incompatible";
        if(result==="ready")await props.update?.apply();
      } else {
        result=await changePrepared(props.preparedId,props.identity,action,props.pending,action==="logout"&&confirm);
        if(action==="logout"&&(result==="pending"||result==="unknown"))setConfirm(true);
        if(result==="ready") {
          setConfirm(false);
          if(action==="logout")await props.onLogout();
        }
      }
      setState(result);
      if(result==="ready")await props.onChanged(action);
      };
      if(props.exclusive)await props.exclusive(work);else await work();
    } catch {setState("error");}
    finally {running.current=false;setBusy(false);}
  }
  return <section className="mx-s8 my-s4" aria-busy={busy}>
    <Note tone={state==="ready"?"info":"warn"} role="status">{props.t(`preparedLifecycle.${state}`)}</Note>
    {props.update?<p className="text-meta">{props.t("preparedLifecycle.updateReady")}</p>:null}
    <div className="flex flex-wrap gap-s3 mt-s3">
      <Button small disabled={busy} onClick={()=>{void act("logout");}}>
        {props.t(confirm?"preparedLifecycle.confirmLogout":"preparedLifecycle.logout")}
      </Button>
      <Button small disabled={busy} onClick={()=>{void act("clear");}}>{props.t("preparedLifecycle.clear")}</Button>
      {props.update?<Button small disabled={busy} onClick={()=>{void act("update");}}>{props.t("preparedLifecycle.update")}</Button>:null}
    </div>
  </section>;
}
