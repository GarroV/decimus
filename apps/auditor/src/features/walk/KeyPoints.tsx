import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Button, Card, H1, Sub } from "../../shared/ui";
import { useNav } from "../../shared/useNav";
import { PointRow } from "./PointRow";

/** Ключевые пункты: в чек-листе — строки с ответами, в свободном режиме — памятка. */
export function KeyPoints() {
  const { t } = useI18n();
  const { state, index } = useSession();
  const nav = useNav();
  const isTrue = state.run?.mode === "true";
  return (
    <>
      <div>
        <H1>{t(isTrue ? "key.titleTrue" : "key.titleNormal")}</H1>
        <Sub>{t(isTrue ? "key.subTrue" : "key.subNormal")}</Sub>
      </div>
      <Card>
        {index.important.length === 0 ? (
          <p className="p-s7 text-ink-2">{t("key.empty")}</p>
        ) : isTrue ? (
          index.important.map((p) => <PointRow key={p.id} point={p} />)
        ) : (
          index.important.map((p) => (
            <article key={p.id} className="border-b border-line p-s7 last:border-b-0">
              <h3 className="text-body font-medium">{p.title}</h3>
              <p className="mt-s3 text-meta text-ink-2">
                {p.code} · {p.process}
              </p>
              <Button
                small
                className="mt-s5"
                onClick={() => {
                  nav.openEditor({ context: p.id });
                }}
              >
                {t("key.addRecord")}
              </Button>
            </article>
          ))
        )}
      </Card>
    </>
  );
}
