// Контракты данных стенда. Форма черновика общая со старым интерфейсом
// (prototypes/auditor-stand/stand.js): оба читают и пишут один серверный черновик.
import { z } from "zod";

export const METHODS = ["current", "processes"] as const;
export const methodSchema = z.enum(METHODS);
export type Method = z.infer<typeof methodSchema>;

export const modeSchema = z.enum(["normal", "true"]);
export type Mode = z.infer<typeof modeSchema>;

export const photoSchema = z.looseObject({
  id: z.string(),
  ref: z.string().optional(),
  original: z.string().optional(),
  data: z.string(),
});
export type Photo = z.infer<typeof photoSchema>;

/** One server-side checkpoint, shared by every view and applicable zone. */
export const focusCheckSchema = z.looseObject({
  id: z.string(), zone: z.string(), title: z.string(), guidance: z.string().default(""),
  applicability: z.string().default(""), item_codes: z.array(z.string()), zones: z.array(z.string()),
  required: z.boolean(), requires_photo: z.boolean(), kind: z.enum(["info", "violation"]),
  status: z.string(), terminal: z.boolean(), photos: z.array(photoSchema).default([]),
  candidate_finding_numbers: z.array(z.number()).default([]), finding_numbers: z.array(z.number()).default([]),
  candidate_findings: z.array(z.object({n: z.number(), text: z.string()})).default([]),
});
export type FocusCheck = z.infer<typeof focusCheckSchema>;
export const focusSchema = z.looseObject({
  run_id: z.string(), revision: z.string(), enabled: z.boolean(),
  checks: z.array(focusCheckSchema), required_pending: z.number(),
});
export type Focus = z.infer<typeof focusSchema>;
export type FocusAnswer = {
  check_id: string; zone: string; status: "ok" | "recorded" | "issue" | "pending";
  photos: readonly string[]; finding_numbers?: readonly number[];
};

export const analysisSchema = z.looseObject({
  item: z.string(),
  zone: z.string(),
  level: z.string(),
  revision: z.number(),
  confirmed: z.boolean(),
  criteria_hash: z.string().optional(),
  repeat: z.boolean().optional(),
});
export type Analysis = z.infer<typeof analysisSchema>;

export const recordSchema = z.looseObject({
  id: z.string(),
  server_n: z.number().optional(),
  text: z.string(),
  zone: z.string(),
  context: z.string().default(""),
  revision: z.number(),
  photos: z.array(photoSchema),
  analysis: analysisSchema.nullish(),
});
export type ObservationRecord = z.infer<typeof recordSchema>;

export const answerSchema = z.union([
  z.looseObject({ type: z.literal("good") }),
  z.looseObject({ type: z.literal("issue"), recordId: z.string() }),
  z.looseObject({ type: z.literal("na"), reason: z.string().default("") }),
]);
export type Answer = z.infer<typeof answerSchema>;

export const editorDraftSchema = z.looseObject({
  id: z.string().nullable(),
  text: z.string(),
  zone: z.string(),
  context: z.string(),
  photos: z.array(photoSchema),
  revision: z.number(),
  analysis: analysisSchema.nullish(),
});
export type EditorDraft = z.infer<typeof editorDraftSchema>;

export const runSchema = z.looseObject({
  id: z.string(),
  mode: modeSchema,
  screen: z.enum(["walk", "review"]).default("walk"),
  tab: z.enum(["walk", "records", "important"]).default("walk"),
  zone: z.string().nullable().default(null),
  answers: z.record(z.string(), answerSchema).default({}),
  records: z.array(recordSchema).default([]),
  saved: z.boolean().default(false),
  meta: z.looseObject({
    unit: z.string(),
    date: z.string().default(""),
    auditor: z.string().default(""),
  }),
  information: z.record(z.string(), z.string()).optional(),
  visit_note_draft: z.string().optional(),
  visit_note_number: z.number().nullable().optional(),
  visit_note_expected: z.string().nullable().optional(),
  extras: z.array(z.object({id:z.string(),server_n:z.number(),code:z.string(),level:z.string(),zone:z.string(),text:z.string(),note_revision:z.string().optional(),photos:z.array(photoSchema)})).optional(),
});
export type Run = z.infer<typeof runSchema>;

export const sessionStateSchema = z.looseObject({
  version: z.number().default(1),
  preferred: modeSchema.default("normal"),
  run: runSchema.nullable().default(null),
  draft: editorDraftSchema.nullable().default(null),
  _pending: z.boolean().optional(),
  _baseRevision: z.number().optional(),
  _baseDigest: z.string().optional(),
  _mutation: z.string().optional(),
});
export type SessionState = z.infer<typeof sessionStateSchema>;

export const catalogueSchema = z.object({
  points: z.array(
    z.object({
      id: z.string(),
      code: z.string(),
      label: z.string().optional(),
      zone: z.string(),
      title: z.string(),
      process: z.string(),
      process_code: z.string(),
      levels: z.array(z.string()),
      criteria: z.string(),
      criteria_hash: z.string(),
      guidance: z.string().default(""),
      required: z.boolean(),
    }),
  ),
  zones: z.record(z.string(), z.string()),
  zone_order: z.array(z.string()).optional(),
  measurements: z.array(z.object({code: z.string(), title: z.string()})).optional(),
  information: z.array(z.object({ code: z.string(), title: z.string() })),
  requirements: z.number(),
  rows: z.number(),
  scoring: z.looseObject({
    penalty: z.record(z.string(), z.number()),
    repeat_multiplier: z.number(),
    process_weights: z.record(z.string(), z.number()).optional(),
  }),
  method: methodSchema,
  name: z.string(),
});
export type Catalogue = z.infer<typeof catalogueSchema>;
export type Point = Catalogue["points"][number];

const scoreRowSchema = z.looseObject({
  name_ru: z.string().default(""),
  loss: z.number().default(0),
  scored: z.boolean().optional(),
});

export const scoreSchema = z.looseObject({
  pct: z.number().nullable(),
  grade: z.string().nullable(),
  breakdown_dimension: z.enum(["zone","process"]).optional(),
  grade_label_ru: z.string().optional(),
  zones: z.record(z.string(), scoreRowSchema).optional(),
  by_process: z.record(z.string(), scoreRowSchema).optional(),
});
export type Score = z.infer<typeof scoreSchema>;

export const historyEntrySchema = z.looseObject({
  method: methodSchema,
  unit: z.string(),
  run_id: z.string(),
  finished: z.boolean(),
});
export type HistoryEntry = z.infer<typeof historyEntrySchema>;

export const stateResponseSchema = z.looseObject({
  history: z.array(historyEntrySchema).default([]),
  run_id: z.string().optional(),
  revision: z.number().optional(),
  actual_digest: z.string().optional(),
  finished: z.boolean().optional(),
  legacy_changed: z.boolean().optional(),
  draft: sessionStateSchema.nullish(),
  score: scoreSchema.nullish(),
});

export const draftAckSchema = z.object({ revision: z.number(), digest: z.string() });

export const startResponseSchema = z.looseObject({
  run_id: z.string(),
  revision: z.number(),
  digest: z.string(),
  draft: sessionStateSchema,
});

export const scoreResponseSchema = z.object({
  score: scoreSchema,
  revision: z.number(),
  digest: z.string(),
  finished: z.boolean(),
});

export const photoUploadSchema = photoSchema;
export const errorBodySchema = z.looseObject({
  error: z.string().optional(),
  message: z.string().optional(),
});

export const reportLanguagesSchema = z.object({langs:z.array(z.object({code:z.string(),label:z.string()}))});

export const optionsSchema = z.looseObject({
  can_start: z.boolean().default(true),
  checklists: z.array(z.object({code:z.string(), name:z.string()})),
  kinds: z.array(z.object({code:z.string(), title:z.string()})),
  langs: z.array(z.object({code:z.string(), label:z.string()})),
  default_checklist: z.string().optional(),
  report_langs: z.array(z.object({code:z.string(),label:z.string()})).default([]),
  can_auto_accept: z.boolean().default(false),
  default_lang: z.string().optional(), auditor: z.string().default(""),
  units: z.array(z.string()).default([]),
});
export const zUnknownState = z.looseObject({state:z.unknown()});
