import { z } from "zod";
import { captureCandidateSchema, classResultSchema, clarificationSchema } from "./contracts";
const findingSchema=z.object({
  request_id:z.string().optional(),checklist_version:z.string().optional(),
  op:z.literal("add"),run_id:z.string(),code:z.string(),zone:z.string(),level:z.string(),text:z.string(),
  words:z.string(),comment:z.string(),repeat:z.boolean(),photos:z.array(z.string()),reading_c:z.number().nullable(),
  class_context:z.object({run_id:z.string(),checklist_version:z.string(),code:z.string(),zone:z.string(),photo_refs:z.array(z.string()),clarifications:z.array(clarificationSchema)}).optional(),
  suggested:z.object({code:z.string(),zone:z.string().nullable(),level:z.string(),confidence:z.number(),via:z.string()}).optional(),
});
export const captureDraftSchema=z.object({
  scope:z.object({actorId:z.string(),tenantId:z.string()}).optional(),
  clientId:z.string().default(()=>crypto.randomUUID()),
  runId:z.string(),edition:z.string(),words:z.string(),text:z.string(),pointId:z.string(),
  photos:z.array(z.object({id:z.string(),blob:z.instanceof(Blob),ref:z.string().nullable()})),
  selectedRefs:z.array(z.string()),assignmentConfirmed:z.boolean(),reading:z.string(),readingConfirmed:z.boolean(),
  readingSource:z.enum(["human","model"]),clarifications:z.array(clarificationSchema),repeat:z.boolean(),
  candidate:captureCandidateSchema.nullable(),via:z.string(),acceptedLevel:z.string().nullable(),
  classResult:classResultSchema.nullable(),savedNumbers:z.array(z.number()),uncertain:findingSchema.nullable(),
});
