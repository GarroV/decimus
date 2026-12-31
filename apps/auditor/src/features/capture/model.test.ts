import { describe, expect, it } from "vitest";
import { classInput, chooseCandidate, findingInput, freshCapture, invalidate, parseReading, receipt, saveProblem, validClass, validSuggestion } from "./model";
import { classResultSchema, type CaptureCandidate, type CaptureData } from "./contracts";
import type { Point } from "../../domain/schemas";
const point:Point={id:"P1__a",code:"P1",zone:"a",title:"First",process:"Process",process_code:"P",levels:["D1","D2"],criteria:"Full criterion",criteria_hash:"criterion-sha",guidance:"",required:false};
const candidate:CaptureCandidate={code:"P1",zone:"a",level:"D2",confidence:0.9,wording:"Model report wording",reading_c:4,frame_indices:[0],frame_refs:["photo-a"],flags:[],resolution:{zone:"a",source:"model",options:["a","b"]}};
const draft=()=>({...freshCapture("run-a","edition"),words:"Actual human facts",text:"Human checked wording",pointId:point.id,
  photos:[{id:"1",blob:new Blob(["photo"]),ref:"photo-a"}],selectedRefs:["photo-a"],assignmentConfirmed:true});
function ready(input=classInput(draft(),point,"selection-a")) {
  return classResultSchema.parse({...input,status:"ready",level:"D1",provisional_level:null,need_fact:"",reason:"Criterion matches",
    facts_key:"facts",criteria_hash:point.criteria_hash,clarification_hash:"clarifications",photo_refs:input.photos,
    facts_from:{words:!!input.words.trim(),confirmed_reading:input.reading_c!==null,photos:input.photos.length}});
}
describe("capture confirmation and factual binding",()=>{
 it("rejects model suggestions outside the pinned catalogue",()=>{
   const result={via:"model",candidates:[candidate],also_seen:[],photos_omitted:0};
   expect(validSuggestion({...result,candidates:[{...candidate,resolution:{...candidate.resolution,options:["a"]}}]},[point])).toBe(true);
   expect(validSuggestion({...result,candidates:[{...candidate,code:"UNKNOWN"}]},[point])).toBe(false);
   expect(validSuggestion(result,[point])).toBe(false);
 });
 it("does not treat coarse search class or model reading as confirmed",()=>{
   const selected=chooseCandidate(draft(),candidate,point,"model");
   expect(selected.acceptedLevel).toBeNull();expect(selected.readingConfirmed).toBe(false);
   expect(selected.assignmentConfirmed).toBe(false);expect(saveProblem(selected,point)).toBe("assignment");
   expect(classInput(selected,point,"s").words).toBe("Actual human facts");
   expect(classInput(selected,point,"s").reading_c).toBeNull();
 });
 it("requires an explicit class even when only one class exists",()=>{
   expect(saveProblem(draft(),{...point,levels:["D1"]})).toBe("level");
   expect(saveProblem({...draft(),acceptedLevel:"D1"},point)).toBeNull();
 });
 it.each(["words","pointId","selectedRefs","reading"] as const)("invalidates a confirmed class when %s changes",key=>{
   const d={...draft(),acceptedLevel:"D1",classResult:ready(),repeat:true,clarifications:[{question:"Old photo?",answer:"Old answer"}]};
   const patch=key==="selectedRefs"?{selectedRefs:["photo-b"]}:{[key]:"changed"};
   const next=invalidate(d,patch);expect(next.acceptedLevel).toBeNull();expect(next.classResult).toBeNull();expect(next.repeat).toBe(false);expect(next.clarifications).toEqual([]);
 });
 it("rejects class responses from another run, selection, zone, photo or facts",()=>{
   const input=classInput(draft(),point,"s");const result=ready(input);
   expect(validClass(result,input,point)).toBe(true);
   for(const patch of [{run_id:"other"},{selection_revision:"late"},{zone:"b"},{photo_refs:["other"]},{criteria_hash:""},{facts_from:{words:false,confirmed_reading:false,photos:1}}]) {
     expect(validClass({...result,...patch},input,point)).toBe(false);
   }
 });
 it("retains clarification answers as human facts without adopting the model wording",()=>{
   const d={...chooseCandidate(draft(),candidate,point,"model"),assignmentConfirmed:true,acceptedLevel:"D1",reading:"",clarifications:[{question:"How large?",answer:"5 cm"}]};
   const op=findingInput(d,point);expect(op.words).toBe("Actual human facts\n5 cm");
   expect(op.words).not.toContain("Model");expect(op.class_context?.photo_refs).toEqual(["photo-a"]);
 });
 it("does not permit duplicate send while acknowledgement is unknown",()=>{
   const d={...draft(),acceptedLevel:"D1"};const op=findingInput(d,point);
   expect(saveProblem({...d,uncertain:op},point)).toBe("uncertain");
   const data:CaptureData={current_photos:[],state:"active",key:"key",run_id:"run-a",checklist_version:"edition",sealed:false,zones:[{code:"a",title:"A",previous:[],recorded:[{...op,n:7,photos:[{ref:"photo-a"}]}]}]};
   expect(receipt(data,op)).toBe(7);expect(receipt({...data,run_id:"other"},op)).toBeNull();
   expect(receipt(data,{...op,photos:["different"]})).toBeNull();
 });
 it("accepts decimal comma and rejects malformed or unconfirmed thermometer values",()=>{
   expect(parseReading("−18,5")).toBe(-18.5);expect(parseReading("501")).toBeNull();expect(parseReading("4abc")).toBeNull();
   expect(saveProblem({...draft(),acceptedLevel:"D1",reading:"4,5",readingConfirmed:false},point)).toBe("reading");
 });
});
