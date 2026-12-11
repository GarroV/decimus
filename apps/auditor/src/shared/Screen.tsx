import type { ReactNode } from "react";

/** Экран приложения: прокручиваемое содержимое и нижняя панель действий. */
export function Screen({ children, footer }: { children: ReactNode; footer?: ReactNode }) {
  return (
    <>
      <main className="flex min-h-0 min-w-0 flex-1 flex-col gap-s7 overflow-auto p-s8">{children}</main>
      {footer ? (
        <footer className="shrink-0 border-t border-line bg-surface px-s8 pb-s7 pt-s6">{footer}</footer>
      ) : null}
    </>
  );
}

export const FooterHint = ({ children }: { children: ReactNode }) => (
  <p className="mt-s4 text-center text-meta text-ink-3">{children}</p>
);
