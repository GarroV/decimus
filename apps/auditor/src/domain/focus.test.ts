import { describe, expect, it } from "vitest";
import { checklistAnswer, checksInZone, focusCanSave, focusKey, focusNeedsAnswer } from "./focus";
import { focusSchema, type Point, type Run } from "./schemas";

const point: Point = {id:"OVEN__kitchen",code:"OVEN",zone:"kitchen",title:"Oven",process:"Technical",process_code:"TECH",levels:["D1"],criteria:"Original",criteria_hash:"hash",guidance:"",required:false};
const focus = focusSchema.parse({run_id:"run",revision:"r1",enabled:true,required_pending:1,checks:[{id:"oven",zone:"kitchen",title:"Oven condition",item_codes:["OVEN"],zones:["kitchen","service"],required:true,requires_photo:true,kind:"info",status:"pending",terminal:false}]});
const run = (mode: Run["mode"]): Run => ({id:"run",mode,screen:"walk",tab:"walk",zone:null,answers:{},records:[],saved:false,meta:{unit:"Test",date:"",auditor:""}});

describe("shared required checkpoints", () => {
  it.each(["normal", "true"] as const)("requires pending photo evidence in %s mode", mode => {
    expect(run(mode).mode).toBe(mode);
    expect(focusNeedsAnswer(focus)).toBe(true);
    expect(focusNeedsAnswer({...focus,required_pending:0})).toBe(false);
  });
  it("keeps one identity and answer across its applicable zones", () => {
    expect(focus.checks).toHaveLength(1);
    expect(checksInZone(focus,"kitchen").map(focusKey)).toEqual(checksInZone(focus,"service").map(focusKey));
    expect(checksInZone(focus,"hall")).toEqual([]);
    expect(checksInZone({...focus,enabled:false},"kitchen")).toEqual([]);
  });
  it("requires an uploaded photo even when the condition is good", () => {
    const check=focus.checks[0];
    if (!check) throw new Error("missing test check");
    expect(focusCanSave(check,[])).toBe(false);
    expect(focusCanSave(check,[{id:"local",data:"blob:local"}])).toBe(false);
    expect(focusCanSave(check,[{id:"photo",ref:"owned.jpg",data:"/api/current/photo/owned.jpg"}])).toBe(true);
  });
  it("never treats informational photos as confirmation of scored requirements", () => {
    const saved={...focus,required_pending:0,checks:focus.checks.map(check=>({...check,status:"recorded",terminal:true}))};
    expect(checklistAnswer(run("true"),point,saved)).toBeNull();
  });
  it("uses the server answer for ordinary important violation checks", () => {
    const pending={...focus,checks:focus.checks.map(check=>({...check,kind:"violation" as const}))};
    const state={...run("true"),answers:{[point.id]:{type:"good" as const}}};
    expect(checklistAnswer(state,point,pending)).toBeNull();
    const saved={...pending,required_pending:0,checks:pending.checks.map(check=>({...check,status:"ok",terminal:true}))};
    expect(checklistAnswer(run("true"),point,saved)).toEqual({type:"good"});
  });
  it("does not allow finishing before the shared data loads", () => {
    expect(focusNeedsAnswer(null)).toBe(true);
    expect(focusNeedsAnswer({...focus,enabled:false})).toBe(false);
  });
  it("answers one-code shared violations across zones without a fictitious local record", () => {
    const issue={...focus,required_pending:0,checks:focus.checks.map(check=>({...check,kind:"violation" as const,status:"issue",terminal:true,finding_numbers:[42]}))};
    expect(checklistAnswer(run("true"),point,issue)).toEqual({type:"sharedIssue"});
    expect(checklistAnswer(run("true"),{...point,id:"OVEN__service",zone:"service"},issue)).toEqual({type:"sharedIssue"});
    const multi={...issue,checks:issue.checks.map(check=>({...check,item_codes:["OVEN","OTHER"]}))};
    expect(checklistAnswer(run("true"),point,multi)).toBeNull();
  });
});
