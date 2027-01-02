import { describe,expect,it } from "vitest";
import { compatiblePrepared,lifecycleDecision,pendingSummary,preparedAccess,type Prepared } from "./offline";
const identity={actorId:"synthetic-a",tenantId:"synthetic-space"};
const contract={shell:1,snapshot:1,catalogue:"edition-7",rules:"rules-7"};
const value={version:1,lifecycle:{identity,contract}} as Prepared;
describe("prepared lifecycle gates",()=>{
  it("requires known empty storage for clear and update",()=>{
    for(const action of ["clear","update"] as const){
      expect(lifecycleDecision(action,"unknown",true)).toBe("unknown");
      expect(lifecycleDecision(action,"pending",true)).toBe("pending");
      expect(lifecycleDecision(action,"empty")).toBe("ready");
    }
  });
  it("warns before preserving pending data on logout",()=>{
    expect(lifecycleDecision("logout","pending")).toBe("pending");
    expect(lifecycleDecision("logout","unknown")).toBe("unknown");
    expect(lifecycleDecision("logout","pending",true)).toBe("ready");
  });
  it("defaults unavailable and failing ports to unknown",async()=>{
    expect(await pendingSummary("r")).toBe("unknown");
    expect(await pendingSummary("r",()=>Promise.reject(new Error("quota")))).toBe("unknown");
  });
  it("denies another actor or tenant before exposing payload",()=>{
    expect(preparedAccess(value,{...identity,actorId:"b"},contract)).toBe("identity");
    expect(preparedAccess(value,{...identity,tenantId:"b"},contract)).toBe("identity");
    expect(preparedAccess(value,identity,contract)).toBe("ready");
  });
  it("keeps legacy readable but requires ownership verification for scoped entry",()=>{
    expect(preparedAccess({version:1} as Prepared,identity,contract)).toBe("legacy");
    expect(preparedAccess({...value,lifecycle:{identity,contract,locked:true}},identity,contract)).toBe("locked");
  });
  it("checks shell/schema/catalogue/rules independently",()=>{
    for(const key of ["shell","snapshot"] as const)expect(compatiblePrepared(contract,{...contract,[key]:2})).toBe(false);
    for(const key of ["catalogue","rules"] as const)expect(preparedAccess(value,identity,{...contract,[key]:"next"})).toBe("incompatible");
  });
});
