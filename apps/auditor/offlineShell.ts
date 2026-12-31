/** Build-derived static-only shell. No API response or user data enters Cache API. */
import { createHash } from "node:crypto";
import type { Plugin } from "vite";
import { SHELL_PROTOCOL } from "./src/session/preparedContract";
export function offlineShell():Plugin {
  let base="/app/";
  return {name:"decimus-offline-shell",enforce:"post",configResolved(config){base=config.base;},
    generateBundle(_,bundle) {
      const files=Object.keys(bundle).filter(f=>!f.endsWith(".map"));
      const version=createHash("sha256").update(JSON.stringify(bundle)).digest("hex").slice(0,16);
      const paths=files.map(f=>base+f);
      this.emitFile({type:"asset",fileName:"service-worker.js",source:`
const CACHE=${JSON.stringify("decimus-shell-"+version)};
const PATHS=${JSON.stringify(paths)};
const CONTRACT=${JSON.stringify(SHELL_PROTOCOL)};
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE).then(async cache=>{
 for(const path of PATHS){
  const response=await fetch(new Request(path,{credentials:'omit',cache:'reload'}));
  if(!response.ok||response.redirected||/private|no-store/i.test(response.headers.get('cache-control')||'')||/json/i.test(response.headers.get('content-type')||''))throw new Error('shell-not-static');
  await cache.put(path,response);
 }
})));
// No skipWaiting: an installed update must not replace the active excursion shell.
self.addEventListener('message',event=>{
 if(event.data?.type==='DECIMUS_SHELL_STATUS')event.ports[0]?.postMessage({type:'DECIMUS_SHELL_STATUS',assets:CACHE,contract:CONTRACT});
});
self.addEventListener('fetch',event=>{
 const url=new URL(event.request.url);
 if(event.request.method!=='GET'||url.origin!==self.location.origin)return;
 if(event.request.mode==='navigate'&&url.pathname.startsWith(${JSON.stringify(base)})){
  event.respondWith(caches.open(CACHE).then(cache=>cache.match(${JSON.stringify(base+"index.html")})));return;
 }
 if(PATHS.includes(url.pathname))event.respondWith(caches.open(CACHE).then(async cache=>(await cache.match(url.pathname))||fetch(event.request)));
});
`});
    }};
}
