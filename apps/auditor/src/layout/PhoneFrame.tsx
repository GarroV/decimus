import type { ReactNode } from "react";
import { RunHeader } from "./RunHeader";
import { NoticeBar } from "../session/SessionProvider";

export function PhoneFrame({ children }: { children: ReactNode }) {
  return <section className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden bg-surface" aria-label="DECIMUS">
    <RunHeader /><NoticeBar />{children}
  </section>;
}
