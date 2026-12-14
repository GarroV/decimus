/** Effect adapter for the same-origin mini-app frame. Credentials stay on the product origin. */
const marker = "/tg/walk/visual";
const pathname = typeof window === "undefined" ? "" : window.location.pathname;
const at = pathname.indexOf(marker + "/app/");
export const miniPrefix = at < 0 ? "" : pathname.slice(0, at + marker.length);
export const inMiniApp = miniPrefix !== "";
export const routerBase = inMiniApp ? miniPrefix + "/app" : "/app";

type MiniParent = Window & {
  DecimusWalk?: {
    tg?: { initData?: string };
    app?: { returnFromPreview?: () => void };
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

export function returnToMiniApp(): void {
  (window.parent as MiniParent).DecimusWalk?.app?.returnFromPreview?.();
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
