import { describe,expect,it } from "vitest";
import { indexCatalogue } from "../../domain/catalogue";
import { catalogueSchema,sessionStateSchema,type SessionState } from "../../domain/schemas";
import { freshCapture } from "../capture/model";
import { completionProblem,mergeCompletion,type WalkContext } from "./model";

const index=indexCatalogue(catalogueSchema.parse({points:[{id:"P_a",code:"P",zone:"a",title:"Point",
  process:"Process",process_code:"G",levels:["D1"],criteria:"Confirmed criterion",criteria_hash:"hash",required:false}],
  zones:{a:"Zone"},information:[],requirements:1,rows:1,scoring:{penalty:{D1:0.5},repeat_multiplier:2},method:"current",name:"Pinned"}));
const state=()=>sessionStateSchema.parse({run:{id:"run",mode:"normal",records:[],meta:{unit:"Synthetic"}}});
const runOf=(value:SessionState)=>{if(!value.run)throw new Error("Missing fixture run");return value.run;};
const record=(text:string,id="record")=>({id,text,zone:"a",context:"P_a",revision:1,photos:[],
  analysis:{item:"P_a",zone:"a",level:"D1",revision:1,confirmed:true,criteria_hash:"hash"}});
function context():WalkContext {
  return {version:1,runId:"run",edition:"edition",identity:{actorId:"actor",tenantId:"HQ"},
    clientId:"client",cycle:1,phase:"open",base:{active:null,history:[]},checks:{},completionId:"complete",
    focus:{run_id:"run",revision:"revision",enabled:false,checks:[],required_pending:0}};
}
describe("frozen local completion",()=>{
  it("preserves newly acknowledged captures while refusing concurrent edits",()=>{
    const base=state(),local=state(),remote=state();
    runOf(base).records=[record("Original")];runOf(local).records=[record("Local")];
    runOf(remote).records=[record("Server"),record("New capture","new")];
    expect(mergeCompletion(base,local,remote).ok).toBe(false);
    const choice=mergeCompletion(base,local,remote,"local");
    expect(choice.ok&&choice.state.run?.records.map(row=>row.text)).toEqual(["Local","New capture"]);
    expect(runOf(remote).records[0]?.text).toBe("Server");
  });
  it("blocks local completion for unsaved input and incompatible pinned classes",()=>{
    const d={...freshCapture("run","edition"),words:"Unfinished facts"};
    expect(completionProblem(context(),state(),index,[],d)).toBe("unsaved");
    const note=state();runOf(note).visit_note_draft="Unconfirmed inspection note";
    expect(completionProblem(context(),note,index,[],null)).toBe("unsaved");
    const bad={...d,pointId:"P_a",text:"Text",acceptedLevel:"D3"};
    expect(completionProblem(context(),state(),index,[{draft:bad,status:"pending"}],bad)).toBe("rules");
  });
  it("does not invent a finding from an issues-recorded checkpoint answer",()=>{
    const ctx=context();ctx.focus={...ctx.focus,enabled:true,checks:[{id:"check",zone:"a",title:"Check",guidance:"",
      applicability:"",item_codes:["P"],zones:["a"],required:true,requires_photo:false,kind:"violation",
      status:"pending",terminal:false,photos:[],candidate_finding_numbers:[],finding_numbers:[],candidate_findings:[]}]};
    ctx.checks["check:a"]={check_id:"check",zone:"a",status:"issue",photos:[],photoIds:[]};
    expect(completionProblem(ctx,state(),index,[],null)).toBe("unconfirmed");
    const confirmed=state();runOf(confirmed).records=[record("Confirmed by human")];
    expect(completionProblem(ctx,confirmed,index,[],null)).toBeNull();
  });
});
