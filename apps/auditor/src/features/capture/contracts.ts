import { z } from "zod";

const nullableText = z.string().nullable();
export const captureCandidateSchema = z.object({
  code: z.string(), level: z.string(), zone: z.string().nullable(), wording: z.string(),
  confidence: z.number(), reading_c: z.number().nullable().default(null),
  frame_indices: z.array(z.number().int().nonnegative()).nullable().default(null),
  frame_refs: z.array(z.string()).default([]), flags: z.array(z.string()).default([]),
  resolution: z.object({ zone: nullableText, options: z.array(z.string()), source: z.string() }),
});
export type CaptureCandidate = z.infer<typeof captureCandidateSchema>;
export const suggestionSchema = z.object({
  via: z.string(), candidates: z.array(captureCandidateSchema),
  also_seen: z.array(captureCandidateSchema).default([]), question: nullableText.optional(),
  photos_omitted: z.number().int().nonnegative().default(0),
});
export type Suggestion = z.infer<typeof suggestionSchema>;
export const clarificationSchema = z.object({ question: z.string(), answer: z.string() });
export type Clarification = z.infer<typeof clarificationSchema>;
export type ClassInput = {
  run_id: string; checklist_version: string; code: string; zone: string;
  words: string; photos: string[]; clarifications: Clarification[];
  reading_c: number | null; reading_confirmed: boolean; reading_source?: "human" | "model";
  selection_revision: string;
};
export const classResultSchema = z.object({
  run_id: z.string(), checklist_version: z.string(), code: z.string(), zone: nullableText,
  photo_refs: z.array(z.string()), selection_revision: z.string(), facts_key: z.string().min(1),
  criteria_hash: z.string().min(1), clarification_hash: z.string().min(1),
  clarifications: z.array(clarificationSchema), status: z.enum(["ready", "needs_fact", "not_established"]),
  level: nullableText, provisional_level: nullableText, need_fact: nullableText, reason: z.string(),
  facts_from: z.object({ words: z.boolean(), confirmed_reading: z.boolean(), photos: z.number() }),
  measurement_context: z.unknown().optional(),
});
export type ClassResult = z.infer<typeof classResultSchema>;
export const canonicalRecordSchema = z.looseObject({
  revision:z.string().optional(),
  n: z.number(), code: z.string(), zone: z.string(), level: z.string(), text: z.string(),
  words: z.string(), repeat: z.boolean(), photos: z.array(z.looseObject({ ref: z.string() })),
});
export type CanonicalRecord=z.infer<typeof canonicalRecordSchema>;
export type ResolveFinding=Omit<AddFinding,"op"|"request_id"> & {
  op:"resolve";n:number;request_id:string;source_revision:string;confirmed:true;
  new_refs:string[];remove_photos:string[];
  resolution_context:{client_id:string;checklist_version:string;words:string};
};
export const currentPhotoSchema = z.object({ref:z.string(),source:z.string(),code:z.string(),zone:z.string(),text:z.string()});
export type CurrentPhoto = z.infer<typeof currentPhotoSchema>;
export const captureDataSchema = z.object({
  report_lang:z.string().optional(),
  revision:z.string().optional(),
  oversight:z.object({can_review:z.boolean(),can_admin:z.boolean()}).optional(),
  identity:z.object({actorId:z.string(),tenantId:z.string()}).optional(),
  offline_clients:z.array(z.looseObject({client_id:z.string(),cycle:z.number(),status:z.string(),run_id:z.string(),checklist_version:z.string()})).optional(),
  current_photos:z.array(currentPhotoSchema).default([]),
  model_service:z.object({available:z.boolean(),voice:z.boolean().default(true),photo:z.boolean().default(true),label:z.string().default(""),help:z.string().default("")}).optional(),
  state: z.literal("active"), key: z.string(), run_id: z.string(), checklist_version: z.string(),
  sealed: z.boolean(), zones: z.array(z.looseObject({
    code: z.string(), title: z.string(), recorded: z.array(canonicalRecordSchema),
    previous: z.array(z.looseObject({ code: z.string(), level: z.string(), text: z.string() })),
  })),
});
export type CaptureData = z.infer<typeof captureDataSchema>;
export type AddFinding = {
  request_id?:string; checklist_version?:string;
  op: "add"; run_id: string; code: string; zone: string; level: string; text: string;
  words: string; comment: string; repeat: boolean; photos: string[]; reading_c: number | null;
  class_context?: { run_id: string; checklist_version: string; code: string; zone: string;
    photo_refs: string[]; clarifications: Clarification[] };
  suggested?: {code: string; zone: string | null; level: string; confidence: number; via: string};
};
