import type { ReactNode } from "react";
import { RunHeader } from "./RunHeader";
import { NoticeBar } from "../session/SessionProvider";
import { useSession } from "../session/SessionProvider";

export function PhoneFrame({ children }: { children: ReactNode }) {
  const {preparation}=useSession();
  return <section className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden bg-surface" aria-label="DECIMUS">
    <RunHeader />{preparation?<div className="shrink-0 px-s4 py-s3">{preparation}</div>:null}<NoticeBar />{children}
  </section>;
}
