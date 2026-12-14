import type { Focus, FocusAnswer, Method } from "../domain/schemas";
import type { Controller } from "./controller";

type FocusApi = {
  focus: (method: Method, lang: string) => Promise<Focus>;
  saveFocus: (method: Method, lang: string, identity: {run_id: string; revision: string}, answer: FocusAnswer) => Promise<Focus>;
};

/** Photo evidence is saved directly to the shared checkpoint, without classification. */
export async function persistFocus(api: FocusApi, ctrl: Pick<Controller, "flush" | "refreshOnFocus">, method: Method, lang: string, runId: string, answer: FocusAnswer, changedMessage: string): Promise<Focus> {
  await ctrl.flush();
  const latest = await api.focus(method, lang);
  if (latest.run_id !== runId) throw new Error(changedMessage);
  const saved = await api.saveFocus(method, lang, {run_id: latest.run_id, revision: latest.revision}, answer);
  await ctrl.refreshOnFocus();
  return saved;
}
