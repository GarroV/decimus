/** Pure capture rules. Coarse candidates never become an accepted class. */
import type { Point } from "../../domain/schemas";
import type { AddFinding, CaptureCandidate, CaptureData, Clarification, ClassInput, ClassResult } from "./contracts";
import type { Suggestion } from "./contracts";
export function validSuggestion(suggestion:Suggestion,points:readonly Point[]):boolean {
  return [...suggestion.candidates,...suggestion.also_seen].every(candidate=>
    /^(D[0-3]|R)$/.test(candidate.level)&&points.some(point=>point.code===candidate.code&&
      (candidate.zone===null||point.zone===candidate.zone))&&
    candidate.resolution.options.every(zone=>points.some(point=>point.code===candidate.code&&point.zone===zone)));
}
export type CapturePhoto = {id:string; blob:Blob; ref:string|null};
export type CaptureDraft = {
  scope?:{actorId:string;tenantId:string};
  clientId:string;
  runId:string; edition:string; words:string; text:string; pointId:string; photos:CapturePhoto[];
  selectedRefs:string[]; assignmentConfirmed:boolean; reading:string; readingConfirmed:boolean;
  readingSource:"human"|"model"; clarifications:Clarification[]; repeat:boolean;
  candidate:CaptureCandidate|null; via:string; acceptedLevel:string|null;
  classResult:ClassResult|null; savedNumbers:number[]; uncertain:AddFinding|null;
};
export function freshCapture(runId:string,edition:string,pointId=""):CaptureDraft {
  return {clientId:crypto.randomUUID(),runId,edition,words:"",text:"",pointId,photos:[],selectedRefs:[],assignmentConfirmed:false,
    reading:"",readingConfirmed:false,readingSource:"human",clarifications:[],repeat:false,
    candidate:null,via:"manual",acceptedLevel:null,classResult:null,savedNumbers:[],uncertain:null};
}
export function invalidate(draft:CaptureDraft,patch:Partial<CaptureDraft>):CaptureDraft {
  const factsChanged=["words","photos","selectedRefs","pointId","reading","readingConfirmed","readingSource"].some(key=>key in patch);
  return {...draft,...patch,clarifications:patch.clarifications??(factsChanged?[]:draft.clarifications),acceptedLevel:null,classResult:null,repeat:false};
}
export function parseReading(value:string):number|null {
  if(!value.trim())return null;
  const parsed=Number(value.trim().replace(/−/g,"-").replace(",","."));
  return Number.isFinite(parsed)&&parsed>=-60&&parsed<=500?parsed:null;
}
export function classInput(d:CaptureDraft,point:Point,revision:string):ClassInput {
  const reading=d.readingConfirmed?parseReading(d.reading):null;
  return {run_id:d.runId,checklist_version:d.edition,code:point.code,zone:point.zone,
    words:d.words.trim(),photos:[...d.selectedRefs],clarifications:d.clarifications,
    reading_c:reading,reading_confirmed:reading!==null,
    ...(reading!==null?{reading_source:d.readingSource}:{}),selection_revision:revision};
}
export function validClass(result:ClassResult,input:ClassInput,point:Point):boolean {
  const same=(a:unknown,b:unknown)=>JSON.stringify(a)===JSON.stringify(b);
  if(result.run_id!==input.run_id||result.checklist_version!==input.checklist_version||
    result.selection_revision!==input.selection_revision||result.code!==input.code||result.zone!==input.zone||
    !same(result.photo_refs,input.photos)||!same(result.clarifications,input.clarifications)||
    !result.criteria_hash||result.measurement_context!=null||
    result.facts_from.words!==!!input.words||result.facts_from.photos!==input.photos.length||
    result.facts_from.confirmed_reading!==(input.reading_c!==null))return false;
  if(result.provisional_level!==null&&!point.levels.includes(result.provisional_level))return false;
  if(result.status==="ready")return result.level!==null&&point.levels.includes(result.level)&&result.need_fact==="";
  if(result.status==="not_established")return result.level===null&&result.provisional_level===null&&result.need_fact===null;
  return result.level===null&&!!result.need_fact?.trim();
}
export function chooseCandidate(d:CaptureDraft,c:CaptureCandidate,point:Point,via:string):CaptureDraft {
  const refs=[...new Set(c.frame_indices?.map(i=>c.frame_refs[i]).filter((x):x is string=>!!x)??[])];
  return invalidate(d,{pointId:point.id,text:c.wording||d.words,candidate:c,via,
    selectedRefs:refs.filter(ref=>d.photos.some(p=>p.ref===ref)),assignmentConfirmed:false,
    reading:c.reading_c===null?"":String(c.reading_c),readingConfirmed:false,readingSource:"model",clarifications:[]});
}
export function saveProblem(d:CaptureDraft,point:Point|undefined):"point"|"photo"|"assignment"|"text"|"level"|"reading"|"uncertain"|null {
  if(d.uncertain)return "uncertain";
  if(!point)return "point";
  if(!d.photos.length)return "photo";
  if(d.photos.length&&(!d.assignmentConfirmed||!d.selectedRefs.length||d.selectedRefs.some(ref=>!d.photos.some(p=>(p.ref??p.id)===ref))))return "assignment";
  if(!d.text.trim())return "text";
  if(d.reading.trim()&&(!d.readingConfirmed||parseReading(d.reading)===null))return "reading";
  if(!d.acceptedLevel||!point.levels.includes(d.acceptedLevel))return "level";
  return null;
}
export function findingInput(d:CaptureDraft,point:Point):AddFinding {
  const level=d.acceptedLevel;
  if(!level||!point.levels.includes(level))throw new Error("unconfirmed-class");
  const facts=[d.words.trim(),...d.clarifications.map(c=>c.answer)].filter(Boolean).join("\n");
  return {op:"add",request_id:d.clientId,checklist_version:d.edition,run_id:d.runId,code:point.code,zone:point.zone,level,
    text:d.text.trim(),words:facts,comment:"",repeat:d.repeat&&["D1","D2"].includes(level),
    photos:[...d.selectedRefs],reading_c:d.readingConfirmed?parseReading(d.reading):null,
    ...(d.clarifications.length?{class_context:{run_id:d.runId,checklist_version:d.edition,code:point.code,
      zone:point.zone,photo_refs:[...d.selectedRefs],clarifications:d.clarifications}}:{}),
    ...(d.candidate?{suggested:{code:d.candidate.code,zone:d.candidate.zone,level:d.candidate.level,
      confidence:d.candidate.confidence,via:d.via}}:{})};
}
export function receipt(data:CaptureData,op:AddFinding):number|null {
  if(data.run_id!==op.run_id)return null;
  const match=data.zones.flatMap(z=>z.recorded).find(r=>r.code===op.code&&r.zone===op.zone&&
    r.level===op.level&&r.text===op.text&&r.words===op.words&&r.repeat===op.repeat&&
    op.photos.length===r.photos.length&&op.photos.every(ref=>r.photos.some(p=>p.ref===ref)));
  return match?.n??null;
}
