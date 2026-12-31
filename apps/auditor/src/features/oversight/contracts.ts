import { z } from "zod";
export type Source = Readonly<{
  tenant: string; run_id: string; record_id: string; revision: string;
  checklist_version: string; identity: string;
}>;
export type Coverage = 'no_support' | 'partial' | 'pending' | 'checked' | 'unavailable';
export type DecisionStatus = 'pending' | 'accepted_pending' | 'rejected' | 'applied' | 'published';
export type Suggestion = Readonly<{ code: string; wording: string; cas: number; status: DecisionStatus }>;
export type Proposal = Readonly<{ id: string; candidate: string; code: string; cas: number; status: DecisionStatus }>;
export type Reading = Readonly<{
  source: Source; state: { coverage: Coverage; suggestions: readonly Suggestion[]; error: string | null };
  proposals: readonly Proposal[];
  ai_coverage?:{text:{checked:number;total:number};photo:string;audio:string};
}>;
export type Transport = (body: Readonly<Record<string, unknown>>, signal?: AbortSignal) => Promise<unknown>;
export type Copy = Readonly<{
  title: string; refresh: string; recover: string; accept: string; reject: string; apply: string;
  candidate: string; code: string; propose: string; error: string; stale: string;
  coverage: Readonly<Record<Coverage, string>>;
  status: Readonly<Record<DecisionStatus, string>>;
}>;

const status = z.enum(["pending", "accepted_pending", "rejected", "applied", "published"]);
const readingSchema = z.object({
  ai_coverage:z.object({text:z.object({checked:z.number().int(),total:z.number().int()}),photo:z.string(),audio:z.string()}).optional(),
  source: z.object({ tenant: z.string(), run_id: z.string(), record_id: z.string(), revision: z.string(), checklist_version: z.string(), identity: z.string() }),
  state: z.object({ coverage: z.enum(["no_support", "partial", "pending", "checked", "unavailable"]), error: z.string().nullable(),
    suggestions: z.array(z.object({ code: z.string(), wording: z.string(), cas: z.number().int(), status })) }),
  proposals: z.array(z.object({ id: z.string(), candidate: z.string(), code: z.string(), cas: z.number().int(), status })),
});
export function reading(raw: unknown): Reading { return readingSchema.parse(raw); }
