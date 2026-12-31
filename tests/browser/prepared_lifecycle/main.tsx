/** Synthetic fixture only; no server accounts, auth or capture transport. */
import { createRoot } from "react-dom/client";
import { PreparedLifecycle, type PreparedLifecycleKey } from "../../../apps/auditor/src/session/PreparedLifecycle";
import * as offline from "../../../apps/auditor/src/session/offline";
import { captureStorage } from "../../../apps/auditor/src/features/capture/storage";
import { freshCapture } from "../../../apps/auditor/src/features/capture/model";
import "../../../apps/auditor/src/styles.css";

const identity={actorId:"synthetic-lifecycle-a",tenantId:"synthetic-lifecycle-space"};
const contract={shell:1,snapshot:1,catalogue:"pinned-7",rules:"rules-7"};
const runId="synthetic-lifecycle-run";
const value={version:1,lang:"en",catalogue:{},server:{},capture:{run_id:runId},lifecycle:{identity,contract}} as offline.Prepared;
const messages:Record<PreparedLifecycleKey,string>={
  "preparedLifecycle.clear":"Clear local preparation", "preparedLifecycle.logout":"Sign out",
  "preparedLifecycle.confirmLogout":"Keep local data and sign out", "preparedLifecycle.update":"Apply update",
  "preparedLifecycle.updateReady":"An app update is available.", "preparedLifecycle.ready":"Prepared data stays on this device.",
  "preparedLifecycle.identity":"This preparation belongs to another account or workspace.",
  "preparedLifecycle.legacy":"Verify ownership online before using this older preparation.",
  "preparedLifecycle.locked":"Sign in to the same account to restore local access.",
  "preparedLifecycle.incompatible":"Finish and sync this inspection before changing its pinned version.",
  "preparedLifecycle.pending":"Unsynced data remains on this device. Sync it before clearing or updating.",
  "preparedLifecycle.unknown":"Cannot verify unsynced data. Clearing and updates are blocked; signing out keeps local data.",
  "preparedLifecycle.missing":"Preparation is unavailable.", "preparedLifecycle.error":"Action failed. Local data has been kept.",
};
let pending:offline.PendingSummary="pending",applied=0,exited=0,changed=0;
const root=createRoot(document.getElementById("root")!);
function render(next=contract){root.render(<PreparedLifecycle key={JSON.stringify(next)} runId={runId} preparedId="scoped" identity={identity} contract={contract}
  t={key=>messages[key]} pending={async()=>pending} onChanged={()=>{changed++;}} onLogout={()=>{exited++;}}
  update={{contract:next,apply:()=>{applied++;}}}/>);}
Object.assign(window,{lifecycleFixture:{...offline,identity,contract,value,runId,render,
  setPending:(state:offline.PendingSummary)=>{pending=state;},counts:()=>({applied,exited,changed}),
  seed:async()=>{await offline.prepared("scoped",value);await offline.prepared("legacy",{...value,lifecycle:undefined});
    const storage=await captureStorage(runId);
    try {await storage.enqueue({...freshCapture(runId,"pinned-7"),clientId:"synthetic-entry",photos:[{id:"photo-1",ref:null,blob:new Blob(["synthetic-photo"],{type:"image/jpeg"})}],text:"synthetic unsent"});}
    finally{storage.close();}},
  photo:async()=>{const storage=await captureStorage(runId);try{
    const entry=(await storage.pending())[0];return {status:entry?.status,text:entry?.draft.text,
      photo:await (entry?.draft.photos[0] as unknown as {blob:Blob}).blob.text()};
  }finally{storage.close();}},
}});
render();
