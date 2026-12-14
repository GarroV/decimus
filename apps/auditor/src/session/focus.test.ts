import { describe, expect, it, vi } from "vitest";
import { persistFocus } from "./focus";
import { focusSchema } from "../domain/schemas";

const focus=focusSchema.parse({run_id:"run",revision:"technical-r2",enabled:true,required_pending:1,checks:[]});
describe("direct condition photo recording", () => {
  it("flushes ordinary work, saves only shared evidence, then adopts the new identity", async () => {
    const order:string[]=[];
    const api={focus:vi.fn(()=>{order.push("read");return Promise.resolve(focus);}),saveFocus:vi.fn(()=>{order.push("save");return Promise.resolve({...focus,revision:"technical-r3",required_pending:0});}),analyze:vi.fn()};
    const ctrl={flush:vi.fn(()=>{order.push("flush");return Promise.resolve();}),refreshOnFocus:vi.fn(()=>{order.push("refresh");return Promise.resolve();})};
    const answer={check_id:"oven",zone:"kitchen",status:"recorded" as const,photos:["owned.jpg"]};
    const saved=await persistFocus(api,ctrl,"current","ru","run",answer,"Changed");
    expect(order).toEqual(["flush","read","save","refresh"]);
    expect(api.saveFocus).toHaveBeenCalledWith("current","ru",{run_id:"run",revision:"technical-r2"},answer);
    expect(api.analyze).not.toHaveBeenCalled();
    expect(saved.required_pending).toBe(0);
  });
  it("never attaches photos to an inspection that changed", async()=>{
    const api={focus:vi.fn(()=>Promise.resolve(focus)),saveFocus:vi.fn(()=>Promise.resolve(focus))};
    const ctrl={flush:vi.fn(()=>Promise.resolve()),refreshOnFocus:vi.fn(()=>Promise.resolve())};
    await expect(persistFocus(api,ctrl,"current","en","different",{check_id:"oven",zone:"kitchen",status:"recorded",photos:["owned.jpg"]},"Changed")).rejects.toThrow("Changed");
    expect(api.saveFocus).not.toHaveBeenCalled();
  });
});
