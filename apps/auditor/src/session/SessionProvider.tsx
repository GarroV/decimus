import { useQuery } from "@tanstack/react-query";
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
import { offlineId, prepared, type Prepared } from "./offline";
import { captureApi } from "../features/capture/api";
import { captureStorage, hasUnsentCaptures } from "../features/capture/storage";
import { syncCaptures } from "../features/capture/sync";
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
  const id=offlineId();
  return id?<PreparedSession {...props} id={id}/>:<OnlineSession {...props}/>;
}
function PreparedSession({method,children,id}:{method:Method;children:ReactNode;id:string}) {
  const {t}=useI18n();
  const query=useQuery({queryKey:["prepared",id],queryFn:()=>prepared(id),networkMode:"always",staleTime:Infinity});
  if(!query.data)return <p role="status">{t(query.isError||query.isSuccess?"capture.error.load":"capture.loading")}</p>;
  return <Loaded method={method} catalogue={query.data.catalogue} server={query.data.server}>{children}</Loaded>;
}
function OnlineSession({ method, children }: { method: Method; children: ReactNode }) {
  const { t,lang } = useI18n();
  const catalogue = useQuery({
    queryKey: ["catalogue", method, lang],
    queryFn: () => standApi.catalogue(method, lang),
    staleTime: Infinity,
  });
  // gcTime 0: возвращение на экран всегда читает серверную копию заново
  const server = useQuery({
    queryKey: ["server-state", method],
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
    <Loaded method={method} catalogue={catalogue.data} server={server.data}>
      {children}
    </Loaded>
  );
}

function Loaded({
  method,
  catalogue,
  server,
  children,
}: {
  method: Method;
  catalogue: Parameters<typeof indexCatalogue>[0];
  server: Awaited<ReturnType<typeof standApi.state>>;
  children: ReactNode;
}) {
  const { t, lang } = useI18n();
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
      try {abort.signal.throwIfAborted();await syncCaptures(store,captureApi(method),index.items,abort.signal);}
      catch { /* Pending evidence survives auth expiry and network loss. */ }
      finally {store.close();}
    }
    const sync=()=>{void foreground().catch(()=>undefined);};
    sync();window.addEventListener("online",sync);document.addEventListener("visibilitychange",sync);
    return ()=>{abort.abort();window.removeEventListener("online",sync);document.removeEventListener("visibilitychange",sync);};
  },[server.active,method,index]);
  async function prepare() {
    try {
      const capture=await captureApi(method).data();
      if(!server.active||capture.run_id!==server.active.runId||capture.sealed)throw new Error("changed");
      if(!("serviceWorker" in navigator))throw new Error("storage");
      const registration=await navigator.serviceWorker.register(routerBase+"/service-worker.js",{scope:routerBase+"/"});
      await navigator.serviceWorker.ready;
      if(!registration.active)throw new Error("storage");
      const id=crypto.randomUUID();
      const value:Prepared={version:1,catalogue,server:{...server,history:[]},capture,lang};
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

  return (
    <Context value={{ ...snapshot, ...focus, method, index, ctrl, notice, notify, captureBlocked }}>
      {children}
      {stateRunExists(snapshot)&&!offlineId()?<div className="mx-s8 my-s4 text-meta">
        {offlineUrl?<a href={offlineUrl}>{t("capture.prepared")}</a>:<Button small onClick={()=>{void prepare();}}>{t("capture.prepare")}</Button>}
      </div>:null}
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
