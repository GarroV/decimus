import type { Answer, Focus, FocusCheck, Photo, Point, Run } from "./schemas";

export const focusKey = (check: Pick<FocusCheck, "id" | "zone">): string => `${check.id}:${check.zone}`;

/** A multi-zone checkpoint remains one task with one shared answer. */
export function checksInZone(focus: Focus | null, zone: string): readonly FocusCheck[] {
  if (!focus?.enabled) return [];
  return focus.checks.filter(check => check.zones.includes(zone));
}

export const focusNeedsAnswer = (focus: Focus | null): boolean =>
  focus === null || (focus.enabled && focus.required_pending > 0);

export const focusPhotoRefs = (photos: readonly Photo[]): string[] =>
  photos.flatMap(photo => photo.ref ? [photo.ref] : []);

export const focusCanSave = (check: FocusCheck, photos: readonly Photo[]): boolean =>
  !(check.kind === "info" || check.requires_photo) || focusPhotoRefs(photos).length > 0;

export const violationChecksForPoint = (focus: Focus | null | undefined, point: Point): readonly FocusCheck[] =>
  focus?.enabled ? focus.checks.filter(check => check.kind === "violation" && check.item_codes.length === 1 && check.item_codes.includes(point.code) && check.zones.includes(point.zone)) : [];

/** Informational evidence cannot answer a scored checklist question. */
export function checklistAnswer(run: Run, point: Point, focus?: Focus | null): Answer | {type: "sharedIssue"} | null {
  const checks = violationChecksForPoint(focus, point);
  if (!checks.length) return run.answers[point.id] ?? null;
  if (checks.some(check => !check.terminal)) return null;
  if (checks.every(check => check.status === "ok")) return {type: "good"};
  if (checks.some(check => check.status === "issue" && check.finding_numbers.length > 0)) return {type: "sharedIssue"};
  return null;
}
