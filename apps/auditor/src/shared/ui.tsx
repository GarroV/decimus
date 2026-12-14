// Тонкие обёртки над классами forma (`.btn`, `.note`, `.tag`, `.card`, `.input`).
// Стили не заводятся здесь: меняются они в копии дизайн-системы.
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Link, type LinkProps } from "react-router";

export const cx = (...parts: (string | false | null | undefined)[]): string =>
  parts.filter(Boolean).join(" ");

type Variant = "default" | "primary" | "ghost" | "danger";
const VARIANT: Record<Variant, string> = {
  default: "btn",
  primary: "btn btn--primary",
  ghost: "btn btn--ghost",
  danger: "btn btn--danger",
};

type ButtonStyle = { variant?: Variant; small?: boolean; wide?: boolean; className?: string };

// forma на узком экране растягивает любую .btn на всю ширину; без `wide` возвращаем авто-ширину.
const buttonClass = ({ variant = "default", small, wide, className }: ButtonStyle): string =>
  cx(VARIANT[variant], small ? "btn--sm" : "btn--tap", wide ? "w-full" : "w-auto", className);

export function Button({
  variant,
  small,
  wide,
  className,
  type = "button",
  ...rest
}: ButtonStyle & ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type={type} className={buttonClass({ variant, small, wide, className })} {...rest} />;
}

export function ButtonLink({
  variant,
  small,
  wide,
  className,
  ...rest
}: ButtonStyle & LinkProps) {
  return <Link className={buttonClass({ variant, small, wide, className })} {...rest} />;
}

export function ExternalButtonLink({
  variant,
  small,
  wide,
  className,
  ...rest
}: ButtonStyle & React.AnchorHTMLAttributes<HTMLAnchorElement>) {
  return <a className={buttonClass({ variant, small, wide, className })} {...rest} />;
}

type NoteTone = "info" | "warn" | "error" | "ok";
const NOTE_TONE: Record<NoteTone, string> = {
  info: "note note--info",
  warn: "note note--warn",
  error: "note note--error",
  ok: "note note--ok",
};

export function Note({
  tone = "info",
  children,
  role,
  className,
}: {
  tone?: NoteTone;
  children: ReactNode;
  role?: "alert" | "status";
  className?: string;
}) {
  return (
    <div className={cx(NOTE_TONE[tone], "text-meta", className)} role={role}>
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}

type TagTone = "accent" | "ok" | "warn" | "err" | "neutral";
export function Tag({ tone = "neutral", children }: { tone?: TagTone; children: ReactNode }) {
  return <span className={`tag tag--${tone} tag--micro`}>{children}</span>;
}

export function Card({
  children,
  className,
  ...rest
}: { children: ReactNode; className?: string } & React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cx("card", className)} {...rest}>
      {children}
    </div>
  );
}

export function Label({ htmlFor, children }: { htmlFor: string; children: ReactNode }) {
  return (
    <label className="field-label mt-s7" htmlFor={htmlFor}>
      {children}
    </label>
  );
}

export const H1 = ({ children }: { children: ReactNode }) => (
  <h1 className="text-display font-semibold text-ink">{children}</h1>
);
export const Sub = ({ children }: { children: ReactNode }) => (
  <p className="mt-s4 text-body text-ink-2">{children}</p>
);
