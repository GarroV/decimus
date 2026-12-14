import { setInformation } from "../../domain/run";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Card, Label } from "../../shared/ui";

/** Сведения и замеры: информационные записи не снижают баллы. */
export function Information() {
  const { t } = useI18n();
  const { state, index, ctrl } = useSession();
  const values = state.run?.information ?? {};
  return (
    <Card className="p-s7">
      <details>
        <summary className="cursor-pointer font-semibold">{t("walk.info")}</summary>
        <p className="mt-s4 text-meta text-ink-2">{t("walk.infoHint")}</p>
        {index.catalogue.information.map((field) => (
          <div key={field.code}>
            <Label htmlFor={`info-${field.code}`}>{field.title}</Label>
            <textarea
              id={`info-${field.code}`}
              className="textarea"
              value={values[field.code] ?? ""}
              onChange={(e) => {
                const value = e.target.value;
                ctrl.update((s) => setInformation(s, field.code, value));
              }}
            />
          </div>
        ))}
      </details>
    </Card>
  );
}
