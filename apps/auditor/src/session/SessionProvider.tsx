import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  use,
  useCallback,
  useEffect,
  useMemo,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import { offlineId, prepared, restorePrepared, type Prepared } from "./offline";
import { activePreparedIdentity, preparedContract, preparedSession, rememberPreparedIdentity, forgetPreparedIdentity } from "./preparedHost";
import { useShellUpdate } from "./useShellUpdate";
import { PreparedLifecycle } from "./PreparedLifecycle";
import { miniActorId } from "../shared/miniHost";
import { captureApi } from "../features/capture/api";
import { captureStorage, hasUnsentCaptures, captureExclusive, capturePendingSummary } from "../features/capture/storage";
import { syncCaptures } from "../features/capture/sync";
import { useWalkCompletion } from "../features/completion/useWalkCompletion";
import { ensureWalkContext, synchronizeWalk } from "../features/completion/effects";
import type { CaptureData } from "../features/capture/contracts";
import { routerBase } from "../shared/miniHost";
import { scopedStorage, registerLegacyLeave, returnToMiniApp } from "../shared/miniHost";
import { standApi } from "../api/stand";
import { indexCatalogue, type CatalogueIndex } from "../domain/catalogue";
import type { Method } from "../domain/schemas";
import { useI18n } from "../i18n";
import { Button, Note } from "../shared/ui";
import { createController, type Controller, type Snapshot } from "./controller";
import { workingExit } from "./workingExit";
import { useFocus } from "./useFocus";

type Session = Snapshot & ReturnType<typeof useFocus> & {
  method: Method;
  index: CatalogueIndex;
  ctrl: Controller;
  notice: string | null;
  captureBlocked:boolean;
  completion:ReturnType<typeof useWalkCompletion>;
  preparedCapture:CaptureData|null;
  preparedControls:ReactNode;
  preparation:ReactNode;
  notify: (message: string | null) => void;
};

const Context = createContext<Session | null>(null);

export function useSession(): Session {
  const value = use(Context);
  if (!value) throw new Error("useSession вне SessionProvider");
  return value;
}

/** Загружает каталог и серверную копию, затем поднимает контроллер проверки. */
export function SessionProvider(props:{method:Method;children:ReactNode}) {
  const {t}=useI18n();const [locked,setLocked]=useState(false);
  const id=offlineId();
  if(locked)return <main className="p-s6"><Note>{t("preparedLifecycle.locked")}</Note><Button small onClick={()=>{setLocked(false);}}>{t("preparedLifecycle.verify")}</Button></main>;
  const logout=()=>{setLocked(true);};
  return id?<PreparedSession {...props} id={id} onLocalLogout={logout}/>:<OnlineSession {...props} onLocalLogout={logout}/>;
}
function PreparedSession({method,children,id,onLocalLogout}:{method:Method;children:ReactNode;id:string;onLocalLogout:()=>void}) {
  const {t}=useI18n();
  const [attempt,setAttempt]=useState(0);
  const identity=activePreparedIdentity();
  const query=useQuery({queryKey:["prepared",id,identity?.actorId,identity?.tenantId,attempt],queryFn:()=>preparedSession(id),networkMode:"always",staleTime:Infinity,gcTime:0});
  async function verify() {
    try {
      const current=await captureApi(method).data();if(!current.identity)throw new Error("identity");
      const restored=await restorePrepared(id,current.identity,preparedContract(current.checklist_version),current.run_id);
      if(!restored)throw new Error("identity");
      rememberPreparedIdentity(current.identity);setAttempt(value=>value+1);
    }catch {setAttempt(value=>value+1);}
  }
  if(!query.data)return <main className="p-s6"><p role="status">{t(query.isError?"preparedLifecycle.locked":"capture.loading")}</p>
    {query.isError?<Button small onClick={()=>{void verify();}}>{t("preparedLifecycle.verify")}</Button>:null}</main>;
  return <Loaded method={method} catalogue={query.data.catalogue} server={query.data.server} capture={query.data.capture} onLocalLogout={onLocalLogout}>{children}</Loaded>;
}
function OnlineSession({ method, children,onLocalLogout }: { method: Method; children: ReactNode;onLocalLogout:()=>void }) {
  const { t,lang } = useI18n();
  const [bootstrap]=useState(()=>crypto.randomUUID());
  const actor=miniActorId();
  const catalogue = useQuery({
    queryKey: ["catalogue", method, lang,actor,bootstrap],
    queryFn: () => standApi.catalogue(method, lang),
    staleTime: Infinity,
  });
  // gcTime 0: возвращение на экран всегда читает серверную копию заново
  const server = useQuery({
    queryKey: ["server-state", method,actor,bootstrap],
    queryFn: () => standApi.state(method),
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });

  if (catalogue.isError || server.isError) {
    const error = catalogue.error ?? server.error;
    return (
      <main className="mx-auto max-w-md p-s9">
        <h1 className="text-display font-semibold">{t("app.loadFailed")}</h1>
        <p className="mt-s5 text-body text-ink-2">{error?.message}</p>
        <Button
          className="mt-s7"
          onClick={() => {
            void catalogue.refetch();
            void server.refetch();
          }}
        >
          {t("app.retry")}
        </Button>
      </main>
    );
  }
  if (!catalogue.data || !server.data) {
    return (
      <p className="p-s9 text-body text-ink-2" role="status">
        {t("app.loading")}
      </p>
    );
  }
  return (
    <Loaded method={method} catalogue={catalogue.data} server={server.data} onLocalLogout={onLocalLogout}>
      {children}
    </Loaded>
  );
}

function Loaded({
  method,
  catalogue,
  server,
  children,
  capture,
  onLocalLogout,
}: {
  method: Method;
  catalogue: Parameters<typeof indexCatalogue>[0];
  server: Awaited<ReturnType<typeof standApi.state>>;
  children: ReactNode;
  capture?:CaptureData;
  onLocalLogout:()=>void;
}) {
  const { t, lang } = useI18n();
  const queries=useQueryClient();
  const index = useMemo(() => indexCatalogue(catalogue), [catalogue]);
  const [ctrl] = useState(() =>
    createController({
      method,
      api: standApi,
      storage: scopedStorage(window.localStorage),
      boot: server,
      newId: () => crypto.randomUUID(),
    }),
  );
  const snapshot = useSyncExternalStore(ctrl.subscribe, ctrl.getSnapshot);
  const completion=useWalkCompletion(method,lang,snapshot.state.run?.id,index,ctrl);
  const focus = useFocus(method, lang, ctrl, snapshot);
  const [notice, setNotice] = useState<string | null>(null);
  const [offlineUrl,setOfflineUrl]=useState<string|null>(null);
  const [captureBlocked,setCaptureBlocked]=useState(true);
  const captureRunId=snapshot.state.run?.id;
  useEffect(()=>{
    let live=true;
    const refresh=()=>{void (async()=>{
      try {const blocked=captureRunId?await hasUnsentCaptures(captureRunId):false;
        if(live)setCaptureBlocked(blocked);
      }catch {if(live)setCaptureBlocked(true);}
    })();};
    refresh();window.addEventListener("decimus:capture-delivery",refresh);
    return ()=>{live=false;window.removeEventListener("decimus:capture-delivery",refresh);};
  },[captureRunId]);
  useEffect(()=>{
    const run=server.active;if(!run||run.finished)return;
    const runId=run.runId;
    const abort=new AbortController();
    async function foreground() {
      if(!navigator.onLine||document.visibilityState!=="visible"||abort.signal.aborted)return;
      const store=await captureStorage(runId);
      try {abort.signal.throwIfAborted();await syncCaptures(store,captureApi(method),index.items,abort.signal);
        const reconciled=await synchronizeWalk(store,captureApi(method),method,lang,index.items,abort.signal);
        if(reconciled?.phase==="ready")await ctrl.resolveConflict("server");}
      catch { /* Pending evidence survives auth expiry and network loss. */ }
      finally {store.close();}
    }
    const sync=()=>{void foreground().catch(()=>undefined);};
    sync();window.addEventListener("online",sync);document.addEventListener("visibilitychange",sync);
    return ()=>{abort.abort();window.removeEventListener("online",sync);document.removeEventListener("visibilitychange",sync);};
  },[server.active,method,index,lang,ctrl]);
  async function prepare() {
    try {
      const capture=await captureApi(method).data();
      if(!capture.identity)throw new Error("identity");
      rememberPreparedIdentity(capture.identity);
      if(!server.active||capture.run_id!==server.active.runId||capture.sealed)throw new Error("changed");
      if(!("serviceWorker" in navigator))throw new Error("storage");
      const registration=await navigator.serviceWorker.register(routerBase+"/service-worker.js",{scope:routerBase+"/"});
      await navigator.serviceWorker.ready;
      if(!registration.active)throw new Error("storage");
      const id=crypto.randomUUID();
      const store=await captureStorage(capture.run_id);
      try {await ensureWalkContext(store,captureApi(method),method,lang,capture);}finally{store.close();}
      const fresh=await standApi.state(method);
      const value:Prepared={version:1,catalogue,server:{...fresh,history:[]},capture,lang,
        lifecycle:{identity:capture.identity,contract:preparedContract(capture.checklist_version)}};
      await prepared(id,value);
      const url=new URL(routerBase+"/current/capture",location.origin);
      url.searchParams.set("offline",id);url.searchParams.set("lang",lang);
      setOfflineUrl(url.href);
    } catch {setNotice(t("capture.error.storage"));}
  }
  const notify = useCallback((message: string | null) => {
    setNotice(message);
  }, []);

  useEffect(() => {
    const exit = workingExit({
      flush: () => ctrl.flush(),
      leave: returnToMiniApp,
      onError: (error: unknown) => { notify(error instanceof Error ? error.message : t("error.generic")); },
    });
    return registerLegacyLeave(() => { void exit(); });
  }, [ctrl, notify, t]);

  useEffect(() => {
    const onFocus = () => {
      void ctrl.refreshOnFocus();
    };
    window.addEventListener("focus", onFocus);
    window.addEventListener("decimus:changed", onFocus);
    return () => {
      window.removeEventListener("focus", onFocus);
      window.removeEventListener("decimus:changed", onFocus);
      ctrl.dispose();
    };
  }, [ctrl]);

  const managedId=offlineId()??(offlineUrl?new URL(offlineUrl).searchParams.get("offline"):null);
  const scope=completion.context?.identity??capture?.identity;
  const contract=scope?preparedContract(completion.context?.edition??capture?.checklist_version??""):undefined;
  const update=useShellUpdate(contract);
  const controls=managedId&&scope&&snapshot.state.run?<PreparedLifecycle
    runId={snapshot.state.run.id} preparedId={managedId} identity={scope}
    contract={preparedContract(completion.context?.edition??capture?.checklist_version??"")}
    update={update} t={key=>t(key)} pending={run=>capturePendingSummary(run,scope)}
    exclusive={work=>captureExclusive(snapshot.state.run?.id??"",work)}
    onLogout={()=>{forgetPreparedIdentity();onLocalLogout();queries.clear();}}
    onChanged={action=>{if(action==="clear"){const url=new URL(location.href);url.searchParams.delete("offline");location.replace(url.href);}
      else void queries.invalidateQueries({queryKey:["prepared"]});}}
  />:null;
  const preparation=stateRunExists(snapshot)&&!offlineId()&&(!completion.context||completion.context.phase==="open")?
    (offlineUrl?<a className="text-meta" href={offlineUrl}>{t("capture.prepared")}</a>:
      <Button small onClick={()=>{void prepare();}}>{t("capture.prepare")}</Button>):null;
  return (
    <Context value={{ ...snapshot, ...focus, method, index, ctrl, notice, notify, captureBlocked, completion, preparedCapture:capture??null,preparedControls:controls,preparation }}>
      {children}
    </Context>
  );
}

/** Сообщение об отказе действия: не модальное, снимается кнопкой. */
export function NoticeBar() {
  const { notice, notify } = useSession();
  const { t } = useI18n();
  if (!notice) return null;
  return (
    <Note tone="error" role="alert" className="mx-s8 mt-s6">
      <p>{notice}</p>
      <Button
        small
        className="mt-s4"
        onClick={() => {
          notify(null);
        }}
      >
        {t("error.dismiss")}
      </Button>
    </Note>
  );
}

function stateRunExists(snapshot:Snapshot){return !!snapshot.state.run&&!snapshot.state.run.saved;}
