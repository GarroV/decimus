import { useState } from "react";
import { useNavigate } from "react-router";
import type { Mode } from "../../domain/schemas";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { today } from "../../shared/dates";
import { Screen } from "../../shared/Screen";
import { Button, H1, Label, Sub } from "../../shared/ui";
import { HistoryList } from "../history/HistoryList";
import { ModeCard } from "./ModeCard";

export function StartScreen() {
  const { t } = useI18n();
  const { method, index, state, busy, ctrl, notify } = useSession();
  const navigate = useNavigate();
  const [unit, setUnit] = useState(() => t("start.unitDefault"));
  const [date, setDate] = useState(today);
  const [auditor, setAuditor] = useState(() => t("start.auditorDefault"));
  const mode = state.preferred;
  const zones = index.zoneIds.length;

  const choose = (next: Mode) => {
    ctrl.update((s) => ({ ...s, preferred: next }));
  };

  const begin = async () => {
    try {
      await ctrl.start({ unit: unit.trim() || t("start.unitDefault"), date, auditor, mode });
      void navigate("walk");
    } catch (error) {
      notify(error instanceof Error ? error.message : t("error.generic"));
    }
  };

  return (
    <Screen
      footer={
        <Button
          variant="primary"
          wide
          disabled={busy}
          onClick={() => {
            void begin();
          }}
          data-testid="start"
        >
          {t(busy ? "start.beginning" : "start.begin")}
        </Button>
      }
    >
      <div>
        <H1>{t("start.title")}</H1>
        <Sub>{t("start.sub", { requirements: index.catalogue.requirements, zones, name: index.catalogue.name })}</Sub>
      </div>
      <div>
        <Label htmlFor="stand-unit">{t("start.unit")}</Label>
        <input
          id="stand-unit"
          className="input"
          type="text"
          value={unit}
          maxLength={150}
          onChange={(e) => {
            setUnit(e.target.value);
          }}
        />
        <div className="grid grid-cols-2 gap-s5">
          <div>
            <Label htmlFor="stand-date">{t("start.date")}</Label>
            <input
              id="stand-date"
              className="input"
              type="date"
              value={date}
              onChange={(e) => {
                setDate(e.target.value);
              }}
            />
          </div>
          <div>
            <Label htmlFor="stand-auditor">{t("start.auditor")}</Label>
            <input
              id="stand-auditor"
              className="input"
              type="text"
              value={auditor}
              onChange={(e) => {
                setAuditor(e.target.value);
              }}
            />
          </div>
        </div>
      </div>
      {(["normal", "true"] as const).map((m) => (
        <ModeCard key={m} mode={m} selected={mode === m} onSelect={choose} />
      ))}
      <p className="text-meta text-ink-3">
        {t(method === "processes" ? "start.processesNote" : "start.currentNote")}
      </p>
      <HistoryList />
    </Screen>
  );
}
