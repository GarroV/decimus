import { useI18n } from "../i18n";
import { useSession } from "../session/SessionProvider";

const Block = ({ children }: { children: React.ReactNode }) => (
  <div className="mt-s7 border-t border-line pt-s7">{children}</div>
);

/** Левая панель: что это за стенд и сколько в нём требований. */
export function InfoPanel() {
  const { t } = useI18n();
  const { index } = useSession();
  const { catalogue } = index;
  return (
    <aside className="hidden pt-s5 min-[741px]:block">
      <h2 className="text-title font-semibold">{catalogue.name}</h2>
      <p className="mt-s5 text-meta text-ink-2">{t("side.requirements", { n: catalogue.requirements })}</p>
      <Block>
        <h3 className="text-body font-semibold">{t("side.title")}</h3>
        <p className="mt-s4 text-meta text-ink-2">{t("side.modes")}</p>
      </Block>
      <Block>
        <p className="text-meta text-ink-2">{t("side.isolated")}</p>
      </Block>
    </aside>
  );
}

/** Правая панель: параметры расчёта, пришедшие из scoring.json методики (сервер их не дублирует). */
export function ScoringPanel() {
  const { t } = useI18n();
  const { method, index } = useSession();
  const { scoring } = index.catalogue;
  const weights = scoring.process_weights ?? {};
  return (
    <aside className="hidden pt-s5 min-[1151px]:block">
      <h2 className="text-title font-semibold">{t("score.panel")}</h2>
      <p className="mt-s5 text-meta text-ink-2">
        {t(method === "processes" ? "score.processesNote" : "score.currentNote")}
      </p>
      <Block>
        <p className="text-body">
          {t("score.penalties", { d1: scoring.penalty["D1"] ?? "—", d2: scoring.penalty["D2"] ?? "—" })}
        </p>
        <p className="mt-s4 text-meta text-ink-2">{t("score.repeat", { n: scoring.repeat_multiplier })}</p>
        {Object.entries(weights).map(([code, weight]) => (
          <p key={code} className="mt-s3 text-meta text-ink-2">
            {index.items.find((p) => p.process_code === code)?.process ?? code}: {weight}
          </p>
        ))}
      </Block>
      <Block>
        <h3 className="text-body font-semibold">{t("score.dataTitle")}</h3>
        <p className="mt-s4 text-meta text-ink-2">{t("score.dataNote")}</p>
      </Block>
    </aside>
  );
}
