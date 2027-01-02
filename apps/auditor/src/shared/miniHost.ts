/** Effect adapter for the same-origin mini-app frame. Credentials stay on the product origin. */
const marker = "/tg/walk/visual";
const pathname = typeof window === "undefined" ? "" : window.location.pathname;
const at = pathname.indexOf(marker + "/app/");
export const miniPrefix = at < 0 ? "" : pathname.slice(0, at + marker.length);
export const inMiniApp = miniPrefix !== "";
export const routerBase = inMiniApp ? miniPrefix + "/app" : "/app";
export function miniActorId():string|null {
  const actor=(window.parent as MiniParent).DecimusWalk?.state?.data?.app?.me;
  return actor===undefined?null:String(actor);
}

type MiniParent = Window & {
  DecimusWalk?: {
    tg?: { initData?: string };
    app?: { returnFromPreview?: () => void | Promise<void>; openNative?: (action: string) => Promise<void>; setUiLanguage?: (code: string) => Promise<void>; leaveWorking?: (() => void) | null };
    state?: { data?: { lang?: string; technical?: { enabled?: boolean }; app?: { me?: number } } };
  };
};

export function requestPath(path: string): string {
  if (!inMiniApp) return path;
  const url = new URL(path, window.location.origin);
  return url.pathname.startsWith("/api/") ? miniPrefix + url.pathname + url.search : path;
}

export function requestHeaders(initial?: HeadersInit): Headers {
  const headers = new Headers(initial);
  if (inMiniApp) {
    const parent = window.parent as MiniParent;
    headers.set("X-Telegram-Init-Data", parent.DecimusWalk?.tg?.initData ?? "");
  }
  return headers;
}

export async function returnToMiniApp(): Promise<void> {
  window.dispatchEvent(new Event("decimus:native"));
  await (window.parent as MiniParent).DecimusWalk?.app?.returnFromPreview?.();
}

export async function privateFile(url: string, signal?: AbortSignal): Promise<Response> {
  const response = await fetch(requestPath(url), {
    headers: requestHeaders(), credentials: inMiniApp ? "omit" : "same-origin",
    ...(signal ? { signal } : {}),
  });
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    const message = body && typeof body === "object" && "message" in body ? String(body.message) : response.statusText;
    throw new Error(message);
  }
  return response;
}

export async function nativeAction(action: string): Promise<void> {
  window.dispatchEvent(new Event("decimus:native"));
  await (window.parent as MiniParent).DecimusWalk?.app?.openNative?.(action);
}

export function technicalChecksAvailable(): boolean {
  return inMiniApp && (window.parent as MiniParent).DecimusWalk?.state?.data?.technical?.enabled === true;
}

export function scopedStorage(storage: Storage): Storage {
  if (!inMiniApp) return storage;
  const actor = (window.parent as MiniParent).DecimusWalk?.state?.data?.app?.me;
  const prefix = `decimus-live-${String(actor)}:`;
  return {
    length: storage.length, key: i => storage.key(i), clear: () => undefined,
    getItem: key => storage.getItem(prefix + key),
    setItem: (key, value) => { storage.setItem(prefix + key, value); },
    removeItem: key => { storage.removeItem(prefix + key); },
  };
}

export async function saveWorkingLanguage(code: string): Promise<void> {
  await (window.parent as MiniParent).DecimusWalk?.app?.setUiLanguage?.(code);
}

export function registerLegacyLeave(callback: () => void): () => void {
  const app=(window.parent as MiniParent).DecimusWalk?.app;
  if (!app) return () => undefined;
  app.leaveWorking=callback;
  return () => { if(app.leaveWorking === callback) app.leaveWorking=null; };
}

export function parentLocale(): string | undefined {
  return inMiniApp ? (window.parent as MiniParent).DecimusWalk?.state?.data?.lang : undefined;
}
