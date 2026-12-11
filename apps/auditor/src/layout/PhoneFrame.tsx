import type { ReactNode } from "react";
import { LegacyBanner } from "./LegacyBanner";
import { RunHeader } from "./RunHeader";
import { NoticeBar } from "../session/SessionProvider";

/** Рамка приложения: на телефоне занимает экран, на десктопе — телефонный размер прежнего стенда. */
export function PhoneFrame({ children }: { children: ReactNode }) {
  return (
    <section
      className="phone-frame relative flex flex-col overflow-hidden bg-surface min-[741px]:rounded-screen min-[741px]:border min-[741px]:border-line-control min-[741px]:shadow-card"
      aria-label="DECIMUS"
    >
      <LegacyBanner />
      <RunHeader />
      <NoticeBar />
      {children}
    </section>
  );
}
