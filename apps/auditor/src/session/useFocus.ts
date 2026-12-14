import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import { standApi } from "../api/stand";
import type { FocusAnswer, Method } from "../domain/schemas";
import type { Controller, Snapshot } from "./controller";
import { persistFocus } from "./focus";
import { useI18n } from "../i18n";

export function useFocus(method: Method, lang: string, ctrl: Controller, snapshot: Snapshot) {
  const {t} = useI18n();
  const run = snapshot.state.run;
  const active = !!run && !run.saved && snapshot.hasServerRun;
  const [focusSaving, setSaving] = useState(false);
  const query = useQuery({
    queryKey: ["focus", method, run?.id, lang],
    queryFn: () => standApi.focus(method, lang), enabled: active,
    staleTime: 0, gcTime: 0,
  });
  const {refetch} = query;
  const records = run?.records;
  useEffect(() => {
    if (active && !snapshot.saving) void refetch();
  }, [active, records, snapshot.saving, refetch]);
  const refreshFocus = useCallback(async () => {
    const result = await refetch();
    if (result.error) throw result.error;
    return result.data ?? null;
  }, [refetch]);
  const saveFocus = useCallback(async (answer: FocusAnswer) => {
    if (!run) return;
    setSaving(true);
    try {
      await persistFocus(standApi, ctrl, method, lang, run.id, answer, t("focus.changed"));
      await refreshFocus();
    } catch (error) {
      await refreshFocus().catch(() => undefined);
      throw error;
    } finally { setSaving(false); }
  }, [ctrl, method, lang, run, refreshFocus, t]);
  return {
    focus: active ? query.data ?? null : null,
    focusLoading: active && query.isPending,
    focusError: active && query.isError ? query.error.message : null,
    focusSaving, refreshFocus, saveFocus,
  };
}
