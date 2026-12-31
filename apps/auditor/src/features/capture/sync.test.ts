import { expect,it } from "vitest";
import { captureApi } from "./api";
import { freshCapture } from "./model";
import { syncCaptures } from "./sync";
import type { CaptureStorage,PendingCapture } from "./storage";
import type { CaptureData } from "./contracts";
import type { Point } from "../../domain/schemas";

function gate<T>() {
  let resolve:(value:T)=>void;
  const promise=new Promise<T>(done=>{resolve=done;});
  return {promise,open:(value:T)=>{resolve(value);}};
}
it("delivers a newly committed intent that arrived during an already running empty drain",async()=>{
  const scan=gate<PendingCapture[]>(),started=gate<boolean>();let first=true;
  let rows:PendingCapture[]=[];
  const point:Point={id:"P_a",code:"P",zone:"a",title:"Point",process:"Process",process_code:"G",
    levels:["D1"],criteria:"Criterion",criteria_hash:"hash",guidance:"",required:false};
  const draft={...freshCapture("run","edition"),pointId:point.id,words:"Human facts",text:"Confirmed wording",
    acceptedLevel:"D1",assignmentConfirmed:true,selectedRefs:["server-photo"],photos:[{id:"local-photo",blob:new Blob(["photo"]),ref:"server-photo"}]};
  const store:CaptureStorage={runId:"run",pending:()=>{if(first){first=false;started.open(true);return scan.promise;}return Promise.resolve(rows);},
    acknowledge:entry=>{rows=rows.map(row=>row.draft.clientId===entry.draft.clientId?entry:row);return Promise.resolve();},
    load:()=>Promise.resolve(null),walk:()=>Promise.resolve(null),saveWalk:()=>Promise.resolve(),
    enqueue:()=>Promise.resolve(),save:()=>Promise.resolve("run"),close:()=>undefined,knownStores:()=>true};
  const data:CaptureData={state:"active",key:"key",run_id:"run",checklist_version:"edition",sealed:false,current_photos:[],
    zones:[{code:"a",title:"Zone",recorded:[],previous:[]}]};
  const received:string[]=[];
  const api={...captureApi("current"),data:()=>Promise.resolve(data),add:(input:Parameters<ReturnType<typeof captureApi>["add"]>[0])=>{
    if(!input.request_id)throw new Error("Missing durable operation ID");
    received.push(input.request_id);return Promise.resolve({...data,zones:[{...data.zones[0],code:"a",title:"Zone",previous:[],recorded:[{...input,n:1,photos:input.photos.map(ref=>({ref}))}]}]});
  }};
  const running=syncCaptures(store,api,[point],new AbortController().signal);await started.promise;
  rows=[{draft,status:"pending"}];
  const overlapping=syncCaptures(store,api,[point],new AbortController().signal);scan.open([]);
  await Promise.all([running,overlapping]);
  expect(received).toEqual([draft.clientId]);expect(rows[0]?.status).toBe("accepted");
});
