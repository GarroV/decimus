import { describe,expect,it,vi } from "vitest";
import { runInNewContext } from "node:vm";
import { offlineShell } from "../../offlineShell";

function worker() {
  let source="";
  const plugin=offlineShell();
  const generate=plugin.generateBundle as (this:unknown,...args:unknown[])=>void;
  generate.call({emitFile:(file:{source:string})=>{source=file.source;}},{},{"index.html":{},"assets/a.js":{}});
  const listeners:Record<string,(event:never)=>void>={};
  const put=vi.fn(),match=vi.fn(),skipWaiting=vi.fn(()=>Promise.resolve());
  const fetch=vi.fn(()=>Promise.resolve(new Response("static",{headers:{"content-type":"text/html"}})));
  runInNewContext(source,{Request:class {url:string;credentials:string;constructor(url:string,options:{credentials:string}){
    this.url=url;this.credentials=options.credentials;}},URL,fetch,
    caches:{open:()=>Promise.resolve({put,match})},self:{skipWaiting,location:{origin:"https://fixture.invalid"},
      addEventListener:(type:string,fn:(event:never)=>void)=>{listeners[type]=fn;}}});
  return {source,put,fetch,skipWaiting,send:(type:string,event:unknown)=>{listeners[type]?.(event as never);}};
}
describe("prepared static shell",()=>{
  it("precaches without credentials and never handles private API",async()=>{
    const w=worker();let installation:Promise<void>|undefined;
    w.send("install",{waitUntil:(p:Promise<void>)=>{installation=p;}});await installation;
    expect(w.fetch.mock.calls).toHaveLength(2);
    expect((w.fetch.mock.calls as unknown as [[{credentials:string}]])[0][0].credentials).toBe("omit");
    const respondWith=vi.fn();
    for(const path of ["/api/private","/tg/walk/state","/private/photo"])
      w.send("fetch",{request:{method:"GET",url:"https://fixture.invalid"+path,mode:"cors"},respondWith});
    expect(respondWith).not.toHaveBeenCalled();
    expect(w.skipWaiting).not.toHaveBeenCalled();
    expect(w.source).not.toContain("clients.claim(");
  });
  it("requires an explicit compatible activation from an app client",()=>{
    const w=worker();const waitUntil=vi.fn();
    const message={type:"DECIMUS_SHELL_ACTIVATE",confirmed:true,contract:{shell:1,snapshot:1}};
    w.send("message",{data:message,source:{url:"https://other.invalid/app/"},waitUntil});
    w.send("message",{data:{...message,confirmed:false},source:{url:"https://fixture.invalid/app/"},waitUntil});
    w.send("message",{data:{...message,contract:{shell:2,snapshot:1}},source:{url:"https://fixture.invalid/app/"},waitUntil});
    expect(w.skipWaiting).not.toHaveBeenCalled();
    w.send("message",{data:message,source:{url:"https://fixture.invalid/app/current/capture"},waitUntil});
    expect(w.skipWaiting).toHaveBeenCalledOnce();expect(waitUntil).toHaveBeenCalledOnce();
  });
  it("rejects private static responses and reports assets separately from contract",async()=>{
    const w=worker();w.fetch.mockImplementation(()=>Promise.resolve(new Response("private",{headers:{"cache-control":"private"}})));
    let installation:Promise<void>|undefined;
    w.send("install",{waitUntil:(p:Promise<void>)=>{installation=p;}});
    await expect(installation).rejects.toThrow("shell-not-static");
    expect(w.put).not.toHaveBeenCalled();
    const postMessage=vi.fn();w.send("message",{data:{type:"DECIMUS_SHELL_STATUS"},ports:[{postMessage}]});
    const status=postMessage.mock.calls[0]?.[0] as {assets:string;contract:{shell:number;snapshot:number}};
    expect(status.assets).toMatch(/^decimus-shell-/);
    expect(status.contract).toEqual({shell:1,snapshot:1});
  });
});
