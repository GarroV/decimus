import { z } from "zod";
import { useEffect, useState } from "react";
import type { PreparedContract } from "./offline";
import { routerBase } from "../shared/miniHost";

/** Detection never activates a waiting worker. The lifecycle pending guard owns approval. */
export function useShellUpdate(contract:PreparedContract|undefined) {
  const [waiting,setWaiting]=useState<{worker:ServiceWorker;shell:number;snapshot:number}|null>(null);
  useEffect(()=>{
    if(!("serviceWorker" in navigator))return;
    let live=true;let unregister=()=>{};
    void navigator.serviceWorker.getRegistration(routerBase+"/").then(registration=>{
      if(!registration||!live)return;
      const inspect=()=>{
        const worker=registration.waiting;if(!worker)return;
        const channel=new MessageChannel();
        const timeout=setTimeout(()=>{channel.port1.close();},1500);
        channel.port1.onmessage=event=>{
          clearTimeout(timeout);channel.port1.close();
          const parsed=z.object({type:z.literal("DECIMUS_SHELL_STATUS"),contract:z.object({shell:z.number().int(),snapshot:z.number().int()})}).safeParse(event.data as unknown);
          if(live&&parsed.success)setWaiting({worker,...parsed.data.contract});
        };
        worker.postMessage({type:"DECIMUS_SHELL_STATUS"},[channel.port2]);
      };
      const found=()=>{registration.installing?.addEventListener("statechange",inspect);};
      inspect();registration.addEventListener("updatefound",found);
      unregister=()=>{registration.removeEventListener("updatefound",found);};
    }).catch(()=>undefined);
    return ()=>{live=false;unregister();};
  },[]);
  if(!waiting||!contract)return undefined;
  return {contract:{...contract,shell:waiting.shell,snapshot:waiting.snapshot},apply:async()=>{
    await new Promise<void>((resolve,reject)=>{
      const timeout=setTimeout(()=>{waiting.worker.removeEventListener("statechange",changed);reject(new Error("shell-update"));},5000);
      function changed(){if(waiting?.worker.state==="activated"){clearTimeout(timeout);waiting.worker.removeEventListener("statechange",changed);resolve();}}
      waiting.worker.addEventListener("statechange",changed);
      waiting.worker.postMessage({type:"DECIMUS_SHELL_ACTIVATE",confirmed:true,contract:{shell:waiting.shell,snapshot:waiting.snapshot}});
    });
    location.reload();
  }};
}
