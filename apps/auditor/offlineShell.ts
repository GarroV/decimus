/** Build-derived static-only shell. No API response or user data enters Cache API. */
import { createHash } from "node:crypto";
import type { Plugin } from "vite";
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
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE).then(cache=>cache.addAll(PATHS))));
// No skipWaiting: an installed update must not replace the active excursion shell.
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
