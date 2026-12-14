import { useEffect, useState, type ImgHTMLAttributes } from "react";
import { inMiniApp, privateFile } from "./miniHost";

/** Protected photos use authenticated fetch rather than third-party cookies. */
export function SecureImage({ src, ...props }: ImgHTMLAttributes<HTMLImageElement>) {
  const protectedPhoto = inMiniApp && typeof src === "string" && src.startsWith("/api/");
  const [objectUrl, setObjectUrl] = useState<{ source: string; url: string }>();
  useEffect(() => {
    if (!protectedPhoto || !src) return;
    const controller = new AbortController();
    let local: string | undefined;
    void privateFile(src, controller.signal).then(r => r.blob()).then(blob => {
      if (controller.signal.aborted) return;
      local = URL.createObjectURL(blob);
      setObjectUrl({ source: src, url: local });
    }).catch(() => { /* The existing alt text remains available if a photo cannot load. */ });
    return () => { controller.abort(); if (local) URL.revokeObjectURL(local); };
  }, [protectedPhoto, src]);
  return <img {...props} src={protectedPhoto ? (objectUrl?.source === src ? objectUrl.url : undefined) : src} />;
}
