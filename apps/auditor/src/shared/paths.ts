import type { Method } from "../domain/schemas";

export type WalkTab = "walk" | "records" | "important";

/** Адреса экранов (без базового `/app`, его добавляет роутер). */
export const paths = {
  start: (method: Method) => `/${method}`,
  walk: (method: Method, where: { zone?: string | null; tab?: WalkTab } = {}) => {
    if (where.zone) return `/${method}/walk/${encodeURIComponent(where.zone)}`;
    return where.tab && where.tab !== "walk" ? `/${method}/walk?tab=${where.tab}` : `/${method}/walk`;
  },
  review: (method: Method) => `/${method}/review`,
  report: (method: Method) => `/${method}/report`,
  capture: (method: Method, context?: string) => `/${method}/capture${context ? "?context=" + encodeURIComponent(context) : ""}`,
  edit: (method: Method) => `/${method}/edit`,
  photo: (method: Method, recordId: string, photoId: string) =>
    `/${method}/photo/${encodeURIComponent(recordId)}/${encodeURIComponent(photoId)}`,
};
