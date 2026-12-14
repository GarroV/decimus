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
  notify: (message: string | null) => void;
};

const Context = createContext<Session | null>(null);

export function useSession(): Session {
  const value = use(Context);
  if (!value) throw new Error("useSession вне SessionProvider");
  return value;
}

/** Загружает каталог и серверную копию, затем поднимает контроллер проверки. */
export function SessionProvider({ method, children }: { method: Method; children: ReactNode }) {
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
    <Context value={{ ...snapshot, ...focus, method, index, ctrl, notice, notify }}>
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
