import { useEffect, useRef, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { number, type Variant } from "./data";

export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  const paths: Record<string, ReactNode> = {
    grid: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1" />
        <rect x="14" y="3" width="7" height="7" rx="1" />
        <rect x="3" y="14" width="7" height="7" rx="1" />
        <rect x="14" y="14" width="7" height="7" rx="1" />
      </>
    ),
    chart: (
      <>
        <path d="M4 3v17h17" />
        <path d="m7 14 4-5 4 3 5-7" />
      </>
    ),
    search: (
      <>
        <circle cx="10" cy="10" r="6" />
        <path d="m15 15 5 5" />
      </>
    ),
    clock: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v5l3 2" />
      </>
    ),
    chevron: <path d="m9 5 7 7-7 7" />,
    down: <path d="m6 9 6 6 6-6" />,
    close: <path d="m6 6 12 12M18 6 6 18" />,
    filter: (
      <>
        <path d="M3 6h18M6 12h12M10 18h4" />
      </>
    ),
    book: (
      <>
        <path d="M3 4h7l2 2 2-2h7v16h-7l-2 1-2-1H3zM12 6v15" />
      </>
    ),
    pin: (
      <>
        <path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z" />
        <circle cx="12" cy="10" r="2" />
      </>
    ),
    home: (
      <>
        <path d="m3 10 9-7 9 7M5 9v12h14V9M10 21v-7h4v7" />
      </>
    ),
    info: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 11v6M12 7h.01" />
      </>
    ),
    arrow: <path d="M4 12h16m-6-6 6 6-6 6" />,
    download: (
      <>
        <path d="M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4" />
      </>
    ),
    check: <path d="m4 12 5 5L20 6" />,
  };
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name] ?? paths.grid}
    </svg>
  );
}
export function Delta({
  value,
  reverse = false,
}: {
  value: number | null;
  reverse?: boolean;
}) {
  if (value === null) return <span className="muted">—</span>;
  return (
    <span
      className={
        "delta " +
        (value === 0
          ? "muted"
          : value > 0 !== reverse
            ? "positive"
            : "negative")
      }
    >
      {value > 0 ? "+" : ""}
      {number(value)}
      <span className="sr-only"> пункта</span>
    </span>
  );
}
export function Score({ value }: { value: number | null }) {
  return <span className="score">{number(value)}</span>;
}
export function Panel({
  title,
  aside,
  children,
  className = "",
}: {
  title: string;
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={"panel " + className}>
      <header className="panel-head">
        <h2>{title}</h2>
        {aside}
      </header>
      {children}
    </section>
  );
}
export function Empty({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <Icon name="book" size={24} />
      <h3>{title}</h3>
      <div>{children}</div>
    </div>
  );
}
export function Sparkline({
  values,
  large = false,
  label = "Динамика",
  color = "var(--accent)",
}: {
  values: readonly number[];
  large?: boolean;
  label?: string;
  color?: string;
}) {
  // Visual geometry only. Values are fixture snapshots, never a new rating calculation.
  const width = large ? 700 : 100,
    height = large ? 120 : 30;
  const points = values
    .map(
      (v, i) =>
        `${8 + (i * (width - 16)) / (values.length - 1)},${height - 8 - (v / 100) * (height - 16)}`,
    )
    .join(" ");
  return (
    <svg
      className={large ? "trend" : "sparkline"}
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={`${label}: ${values.map((v) => number(v)).join(", ")}. Шкала от 0 до 100`}
    >
      {large &&
        [0, 50, 100].map((v) => (
          <g key={v}>
            <line
              x1="8"
              x2={width - 8}
              y1={height - 8 - (v / 100) * (height - 16)}
              y2={height - 8 - (v / 100) * (height - 16)}
              stroke="var(--line)"
            />
            <text
              x="10"
              y={Math.max(10, height - 12 - (v / 100) * (height - 16))}
              fill="var(--ink-2)"
              fontSize="9"
            >
              {v}
            </text>
          </g>
        ))}
      <polyline
        points={points}
        fill="none"
        stroke={color}
        strokeWidth={large ? 2.5 : 1.8}
        strokeLinejoin="round"
      />
      {values.map((v, i) => (
        <circle
          key={i}
          cx={8 + (i * (width - 16)) / (values.length - 1)}
          cy={height - 8 - (v / 100) * (height - 16)}
          r={large ? 3 : 1.8}
          fill={color}
        />
      ))}
    </svg>
  );
}
export function Modal({
  title,
  open,
  onClose,
  children,
  wide = false,
}: {
  title: string;
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (open && !d?.open) d?.showModal();
    else if (!open && d?.open) d.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      className={"sheet " + (wide ? "sheet-wide" : "")}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
      aria-label={title}
    >
      <div className="sheet-head">
        <h2>{title}</h2>
        <button
          className="icon-button"
          autoFocus
          onClick={onClose}
          aria-label="Закрыть подробности"
        >
          <Icon name="close" />
        </button>
      </div>
      <div className="sheet-body">{children}</div>
    </dialog>
  );
}
export const variantNames: Record<Variant, string> = {
  A: "Обзор → разбор",
  B: "Рабочая таблица",
  C: "Кабинет страны",
};
export function PrototypeSwitcher({ variant }: { variant: Variant }) {
  const [params, setParams] = useSearchParams();
  function cycle(direction: number) {
    const keys: Variant[] = ["A", "B", "C"];
    const next = keys[(keys.indexOf(variant) + direction + 3) % 3];
    setParams(
      (p) => {
        const n = new URLSearchParams(p);
        n.set("variant", next);
        return n;
      },
      { replace: true },
    );
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      const target = e.target as HTMLElement;
      if (
        target.closest(
          "input,textarea,select,button,dialog,[contenteditable]",
        ) ||
        e.altKey ||
        e.ctrlKey ||
        e.metaKey
      )
        return;
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        e.preventDefault();
        cycle(e.key === "ArrowLeft" ? -1 : 1);
      }
    }
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [params.toString(), variant]);
  // This component exists only in the isolated artifact; no production route imports it.
  return (
    <aside className="prototype-switcher" aria-label="Варианты макета">
      <button aria-label="Предыдущий вариант" onClick={() => cycle(-1)}>
        ‹
      </button>
      <div>
        <small>Вариант {variant} из трёх</small>
        <strong>{variantNames[variant]}</strong>
      </div>
      <button aria-label="Следующий вариант" onClick={() => cycle(1)}>
        ›
      </button>
    </aside>
  );
}
