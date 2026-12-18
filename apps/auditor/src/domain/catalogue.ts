import type { Catalogue, Point } from "./schemas";

export type CatalogueIndex = {
  readonly catalogue: Catalogue;
  /** Важные пункты — их показывает вкладка «Ключевые». */
  readonly important: readonly Point[];
  /** Все пункты: сначала важные, затем остальные (порядок прежнего интерфейса). */
  readonly items: readonly Point[];
  readonly byId: ReadonlyMap<string, Point>;
  readonly zoneIds: readonly string[];
};

export function indexCatalogue(catalogue: Catalogue): CatalogueIndex {
  const important = catalogue.points.filter((p) => p.required);
  const rest = catalogue.points.filter((p) => !p.required);
  const items = [...important, ...rest];
  return {
    catalogue,
    important,
    items,
    byId: new Map(items.map((p) => [p.id, p])),
    zoneIds: [...new Set([...(catalogue.zone_order ?? []), ...Object.keys(catalogue.zones)])].filter(id => id in catalogue.zones),
  };
}

export function pointsInZone(index: CatalogueIndex, zone: string): readonly Point[] {
  return index.items.filter((p) => p.zone === zone);
}

/** Поиск по названию, коду и процессу пункта; пустой запрос оставляет всё. */
export function matchesQuery(point: Point, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [point.code, point.title, point.process].some((v) => v.toLowerCase().includes(needle));
}
