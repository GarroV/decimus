/** Only effects: current signed APIs, never legacy DOM or a second inspection store. */
import { z } from "zod";
import type { Method } from "../../domain/schemas";
import { inMiniApp, miniPrefix, requestHeaders, privateFile } from "../../shared/miniHost";
import { ApiError } from "../../api/stand";
import { captureDataSchema, classResultSchema, suggestionSchema, type AddFinding, type ClassInput, type ResolveFinding } from "./contracts";

export function captureApi(method: Method) {
  const base = inMiniApp ? miniPrefix.replace(/\/visual$/, "") : `/legacy/${method}/tg/walk`;
  async function send<T>(path: string, schema: z.ZodType<T>, body: unknown, signal?: AbortSignal): Promise<T> {
    const response = await fetch(base + path, {method:"POST", credentials:inMiniApp?"omit":"same-origin",
      headers:requestHeaders({"Content-Type":"application/json","X-Stand-Request":"1"}), body:JSON.stringify(body), signal:signal?AbortSignal.any([signal,AbortSignal.timeout(20000)]):AbortSignal.timeout(20000)});
    const raw:unknown = await response.json().catch(()=>null);
    if (!response.ok) {
      const failure=z.object({message:z.string().optional()}).safeParse(raw);
      throw new ApiError(failure.success?failure.data.message??"":"",response.status);
    }
    return schema.parse(raw);
  }
  return {
    async photo(ref:string,signal:AbortSignal) {
      return (await privateFile("/api/current/photo/"+encodeURIComponent(ref),signal)).blob();
    },
    oversight:(body:Readonly<Record<string,unknown>>,signal?:AbortSignal)=>send("/oversight",z.unknown(),body,signal),
    data: (signal?:AbortSignal)=>send("/data",captureDataSchema,{},signal),
    suggest: (runId:string,words:string,photos:string[],zone:string,signal:AbortSignal)=>
      send("/suggest",suggestionSchema,{run_id:runId,words,photos,zone_hint:zone},signal),
    level: (input:ClassInput,signal:AbortSignal)=>send("/level",classResultSchema,input,signal),
    add: (input:AddFinding)=>send("/finding",captureDataSchema,input),
    client:(body:Record<string,unknown>)=>send("/finding",captureDataSchema,body),
    finishReview:(runId:string)=>send("/app",z.object({run_id:z.string(),revision:z.string(),
      summary:z.looseObject({pct:z.number().nullable(),grade:z.string().nullable(),total:z.number()}),
      report_langs:z.array(z.object({code:z.string(),label:z.string()})),data:captureDataSchema}),{op:"finish_review",run_id:runId}),
    finishPrepare:(runId:string,reportLang:string)=>send("/app",z.looseObject({status:z.string()}),{op:"finish_prepare",run_id:runId,report_lang:reportLang}),
    finishSubmit:(runId:string,revision:string,reportLang:string,skip:boolean)=>send("/app",z.looseObject({status:z.string()}),
      {op:"finish_submit",run_id:runId,revision,report_lang:reportLang,skip_missing_info:skip,confirmed:true}),
    finishStatus:(runId:string)=>send("/app",z.looseObject({status:z.string()}),{op:"finish_status",run_id:runId}),
    resolve:(input:ResolveFinding)=>send("/finding",captureDataSchema,input),
    async upload(runId:string,blob:Blob,signal:AbortSignal):Promise<string> {
      const response=await fetch(base+"/photo",{method:"POST",body:blob,signal:AbortSignal.any([signal,AbortSignal.timeout(20000)]),
        credentials:inMiniApp?"omit":"same-origin",headers:requestHeaders({"Content-Type":"image/jpeg","X-Walk-Run-Id":runId})});
      const raw:unknown=await response.json().catch(()=>null);
      if(!response.ok)throw new ApiError(z.object({message:z.string()}).safeParse(raw).data?.message??"",response.status);
      return z.object({ref:z.string().min(1)}).parse(raw).ref;
    },
  };
}
export type CaptureApi = ReturnType<typeof captureApi>;
