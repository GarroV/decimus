import { describe,expect,it,vi } from "vitest";
import { runInNewContext } from "node:vm";
import { offlineShell } from "../../offlineShell";

function worker() {
  let source="";
  const plugin=offlineShell();
  const generate=plugin.generateBundle as (this:unknown,...args:unknown[])=>void;
  generate.call({emitFile:(file:{source:string})=>{source=file.source;}},{},{"index.html":{},"assets/a.js":{}});
  const listeners:Record<string,(event:never)=>void>={};
  const put=vi.fn(),match=vi.fn();
  const fetch=vi.fn(()=>Promise.resolve(new Response("static",{headers:{"content-type":"text/html"}})));
  runInNewContext(source,{Request:class {url:string;credentials:string;constructor(url:string,options:{credentials:string}){
    this.url=url;this.credentials=options.credentials;}},URL,fetch,
    caches:{open:()=>Promise.resolve({put,match})},self:{location:{origin:"https://fixture.invalid"},
      addEventListener:(type:string,fn:(event:never)=>void)=>{listeners[type]=fn;}}});
  return {source,put,fetch,send:(type:string,event:unknown)=>{listeners[type]?.(event as never);}};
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
    expect(w.source).not.toContain("self.skipWaiting(");
    expect(w.source).not.toContain("clients.claim(");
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
