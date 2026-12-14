import { afterEach, expect, it, vi } from "vitest";
import { standApi } from "./stand";

afterEach(()=>{vi.unstubAllGlobals();});
it("uses the direct shared checkpoint endpoint for condition photos",async()=>{
  const payload={run_id:"run",revision:"technical-r2",enabled:true,required_pending:0,checks:[]};
  const fetch=vi.fn().mockResolvedValue(new Response(JSON.stringify(payload),{status:200}));
  vi.stubGlobal("fetch",fetch);
  await standApi.saveFocus("current","ru",{run_id:"run",revision:"technical-r1"},{check_id:"oven",zone:"kitchen",status:"recorded",photos:["owned.jpg"]});
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(fetch).toHaveBeenCalledWith("/api/current/focus?lang=ru",expect.objectContaining({method:"POST",body:JSON.stringify({run_id:"run",revision:"technical-r1",check_id:"oven",zone:"kitchen",status:"recorded",photos:["owned.jpg"]})}));
});
