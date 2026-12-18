import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { Point, ObservationRecord } from "../../domain/schemas";
import { ReviewBox } from "./ReviewBox";

const context = vi.hoisted(() => ({ session: {} }));
vi.mock("../../session/SessionProvider", () => ({ useSession: () => context.session }));
vi.mock("../../i18n", () => ({ useI18n: () => ({ t: (key: string) => key }) }));
const point = (zone: string, code: string): Point => ({id: `${code}__${zone}`, code, label: `Safety ${code.slice(-1)}`, zone,
  title: `Full requirement ${code}`, process: "Safety", process_code: "SAFE", levels: ["D1"], criteria: "Criterion", criteria_hash: "h", guidance: "", required: false});

describe("review requirement selection", () => {
  it("keeps the physical zone separate and lists only its requirements with human labels", () => {
    const points = [point("kitchen", "SAFE1"), point("kitchen", "SAFE2"), point("store", "SAFE3")];
    const record: ObservationRecord = {id: "record", text: "Observed issue", zone: "kitchen", context: "", photos: [], revision: 1,
      analysis: {item: "SAFE1__kitchen", zone: "kitchen", level: "D1", revision: 1, confirmed: true}};
    context.session = {method: "current", state: {run: {records: [record]}}, ctrl: {update: vi.fn()},
      index: {items: points, byId: new Map(points.map(p => [p.id, p])), zoneIds: ["kitchen", "store"], catalogue: {zones: {kitchen: "Kitchen", store: "Storage"}}}};
    const html = renderToStaticMarkup(createElement(ReviewBox, {record}));
    expect(html).toContain('id="review-zone-record"');
    const options = html.match(/<select[^>]*data-review="item"[\s\S]*?<\/select>/)?.[0];
    expect(options).toContain("Safety 1");
    expect(options).toContain('value="SAFE2__kitchen"');
    expect(options).not.toContain('value="SAFE3__store"');
    expect(html).toContain("Full requirement SAFE1");
    expect(html).toContain('data-review="confirm"');
  });
});
