/** Local completion freezes human-confirmed inputs; the pinned server engine owns numeric results. */
import type { CatalogueIndex } from "../../domain/catalogue";
import type { Focus, FocusAnswer, SessionState } from "../../domain/schemas";
import type { PreparedIdentity } from "../../session/offline";
import type { ServerSnapshot } from "../../api/stand";
import { finishBlock } from "../../domain/review";
import { saveProblem, type CaptureDraft } from "../capture/model";
import type { PendingCapture } from "../capture/storage";

export type CheckIntent=FocusAnswer & {photoIds:string[]};
export type WalkContext={version:1;runId:string;edition:string;identity:PreparedIdentity;
  clientId:string;cycle:number;phase:"open"|"closed_local"|"ready"|"finalizing"|"completed"|"conflict";
  registered?:boolean;
  base:ServerSnapshot;focus:Focus;checks:Record<string,CheckIntent>;
  completionId:string;closedState?:SessionState;remoteState?:SessionState;problem?:string;
  reportLang?:string;photos?:{id:string;blob:Blob;ref:string|null}[];
  history?:{completionId:string;local:SessionState;remote?:SessionState}[];
  remoteRevision?:number;remoteDigest?:string;
  resolution?:{keep:"local"|"server";revision:number;digest:string};
  review?:{revision:string;reportLang:string;summary:{pct:number|null;grade:string|null;total:number}};
};
export type CompletionProblem="unsaved"|"conflict"|"rules"|"unanswered"|"unconfirmed"|"photos"|null;
export const terminalEntry=(entry:PendingCapture)=>entry.status==="accepted"||entry.status==="superseded";

export function localFocus(context:WalkContext):Focus {
  const checks=context.focus.checks.map(check=>{
    const intent=context.checks[check.id+":"+check.zone];
    if(!intent)return check;
    const terminal=(intent.status==="ok"||intent.status==="recorded"||intent.status==="issue")&&
      (!(check.requires_photo||check.kind==="info")||intent.photoIds.length>0);
    return {...check,status:intent.status,terminal};
  });
  return {...context.focus,checks,required_pending:checks.filter(check=>check.required&&!check.terminal).length};
}
export function completionProblem(context:WalkContext,state:SessionState,index:CatalogueIndex,
  entries:readonly PendingCapture[],draft:CaptureDraft|null):CompletionProblem {
  if(!state.run||state.run.id!==context.runId)return "rules";
  if(draft&&!entries.some(entry=>entry.draft.clientId===draft.clientId)&&
    (draft.words.trim()||draft.text.trim()||draft.photos.length))return "unsaved";
  if(state.draft&&(state.draft.text.trim()||state.draft.photos.length))return "unsaved";
  if(state.run.visit_note_draft?.trim())return "unsaved";
  if(entries.some(entry=>entry.status==="conflict"))return "conflict";
  if(entries.some(entry=>entry.draft.edition!==context.edition||
    saveProblem(entry.draft,index.byId.get(entry.draft.pointId))))return "rules";
  const focus=localFocus(context);
  if(focus.enabled&&focus.required_pending)return "unanswered";
  // Virtual records only validate the frozen local review; they never enter the legacy draft API.
  const recorded=new Set(state.run.records.map(record=>record.server_n));
  const extra=entries.filter(entry=>entry.status!=="superseded"&&(entry.number===undefined||!recorded.has(entry.number))).map(entry=>{
    const d=entry.draft;const point=index.byId.get(d.pointId);
    return {id:"offline:"+d.clientId,server_n:entry.number,text:d.text,zone:point?.zone??"",context:d.pointId,
      revision:1,photos:d.photos.map(photo=>({id:photo.id,ref:photo.ref??photo.id,data:""})),
      analysis:{item:d.pointId,zone:point?.zone??"",level:d.acceptedLevel??"",revision:1,confirmed:true,
        criteria_hash:point?.criteria_hash??""}};
  });
  const answers={...state.run.answers};
  for(const record of extra)answers[record.context]={type:"issue",recordId:record.id};
  for(const check of context.focus.checks) {
    const intent=context.checks[check.id+":"+check.zone];if(!intent)continue;
    for(const point of index.items.filter(p=>check.item_codes.includes(p.code)&&check.zones.includes(p.zone))) {
      if(intent.status==="ok") {
        if(answers[point.id]?.type==="issue")return "conflict";
        answers[point.id]={type:"good"};
      }
    }
  }
  for(const check of focus.checks) {
    if(!["issue","recorded"].includes(check.status))continue;
    const matches=[...state.run.records,...extra].some(record=>{
      const point=index.byId.get(record.analysis?.item??record.context);
      return record.analysis?.confirmed&&!!point&&check.item_codes.includes(point.code)&&check.zones.includes(point.zone);
    });
    if(!matches)return "unconfirmed";
  }
  const block=finishBlock({...state,run:{...state.run,answers,records:[...state.run.records,...extra]}},index,false,focus);
  return block==="busy"?"unconfirmed":block;
}

function canonical(value:unknown):string {
  if(Array.isArray(value))return "["+value.map(canonical).join(",")+"]";
  if(value&&typeof value==="object")return "{"+Object.entries(value).sort(([a],[b])=>a.localeCompare(b))
    .map(([key,item])=>JSON.stringify(key)+":"+canonical(item)).join(",")+"}";
  return value===undefined?"undefined":JSON.stringify(value);
}
const same=(left:unknown,right:unknown)=>canonical(left)===canonical(right);
export type MergeResult={ok:true;state:SessionState}|{ok:false;local:SessionState;remote:SessionState};
/** Three-way merge keeps newly acknowledged capture rows and refuses concurrent edits/deletions. */
export function mergeCompletion(base:SessionState,local:SessionState,remote:SessionState,choice?:"local"|"server"):MergeResult {
  if(!base.run||!local.run||!remote.run||base.run.id!==local.run.id||local.run.id!==remote.run.id)
    return {ok:false,local,remote};
  const conflict=()=>({ok:false as const,local,remote});
  const byId=new Map(remote.run.records.map(record=>[record.id,record]));
  const original=new Map(base.run.records.map(record=>[record.id,record]));
  const desired=new Map(local.run.records.map(record=>[record.id,record]));
  for(const [id,old] of original) {
    const next=desired.get(id);if(same(old,next))continue;
    if(!same(old,byId.get(id))&&!same(next,byId.get(id))) {
      if(!choice)return conflict();if(choice==="server")continue;
    }
    if(next)byId.set(id,next);else byId.delete(id);
  }
  for(const [id,next] of desired) {
    if(original.has(id))continue;
    if(byId.has(id)&&!same(next,byId.get(id))) {
      if(!choice)return conflict();if(choice==="server")continue;
    }
    byId.set(id,next);
  }
  let answers={...remote.run.answers};
  for(const key of new Set([...Object.keys(base.run.answers),...Object.keys(local.run.answers)])) {
    const old=base.run.answers[key],next=local.run.answers[key];if(same(old,next))continue;
    if(!same(old,answers[key])&&!same(next,answers[key])) {
      if(!choice)return conflict();if(choice==="server")continue;
    }
    if(next)answers={...answers,[key]:next};else answers=Object.fromEntries(Object.entries(answers).filter(([id])=>id!==key));
  }
  const information={...remote.run.information};
  for(const [key,next] of Object.entries(local.run.information??{})) {
    const old=base.run.information?.[key];if(same(old,next))continue;
    if(!same(old,information[key])&&!same(next,information[key])) {
      if(!choice)return conflict();if(choice==="server")continue;
    }
    information[key]=next;
  }
  return {ok:true,state:{...remote,_pending:true,draft:null,
    run:{...remote.run,records:[...byId.values()],answers,information,saved:false}}};
}
