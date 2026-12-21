import type { ReactNode } from "react";

/** Экран приложения: прокручиваемое содержимое и нижняя панель действий. */
export function Screen({ children, footer, compact=false }: { children: ReactNode; footer?: ReactNode; compact?: boolean }) {
  return (
    <>
      <main className={"flex min-h-0 min-w-0 flex-1 flex-col overflow-auto [&>*]:shrink-0 " + (compact ? "gap-s4 p-s4 md:p-s6" : "gap-s5 p-s5 md:p-s7")}>{children}</main>
      {footer ? (
        <footer className="shrink-0 border-t border-line bg-surface px-s5 pb-[max(12px,env(safe-area-inset-bottom))] pt-s4">{footer}</footer>
      ) : null}
    </>
  );
}

export const FooterHint = ({ children }: { children: ReactNode }) => (
  <p className="mt-s3 text-center text-meta text-ink-3">{children}</p>
);
