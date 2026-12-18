import { nativeAction } from "../../shared/miniHost";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Button, Card, H1, Sub } from "../../shared/ui";
import { useNav } from "../../shared/useNav";
import { RecordCard } from "./RecordCard";

export function RecordsTab() {
  const { t } = useI18n();
  const { state, ctrl, notify, index } = useSession();
  const nav = useNav();
  const records = state.run?.records ?? [];
  return (
    <>
      <div>
        <H1>{t("records.title", { n: records.length })}</H1>
        <Sub>{t("records.sub")}</Sub>
      </div>
      {records.length ? (
        <Card>
          {records.map((r) => (
            <RecordCard key={r.id} record={r} />
          ))}
        </Card>
      ) : (
        <Card className="p-s8 text-center">
          <h3 className="text-lead font-semibold">{t("records.emptyTitle")}</h3>
          <p className="mt-s4 text-meta text-ink-2">{t("records.emptyText")}</p>
        </Card>
      )}
      {(state.run?.extras ?? []).map(record => <Card key={record.id} className="p-s4">
        <div className="flex justify-between gap-s4"><strong>{index.catalogue.measurements?.find(item => item.code === record.code)?.title || index.items.find(item => item.code === record.code)?.label || t("records.additional")}</strong><Button small onClick={() => { void ctrl.flush().then(() => nativeAction(`edit:${String(record.server_n)}`)).catch((error:unknown)=>{notify(error instanceof Error?error.message:t("error.generic"));}); }}>{t("records.edit")}</Button></div><p className="mt-s3">{record.text}</p>
      </Card>)}
      <Button
        wide
        data-testid="add-record"
        onClick={() => {
          nav.openEditor({});
        }}
      >
        {t("walk.add")}
      </Button>
    </>
  );
}
