import { SecureImage } from "../../shared/SecureImage";
import type { ReactNode } from "react";
import { deleteRecord as deleteRecordFrom, hasValidAnalysis } from "../../domain/run";
import type { ObservationRecord } from "../../domain/schemas";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { useNav } from "../../shared/useNav";
import { Button, Tag } from "../../shared/ui";

/** Карточка наблюдения: зона, статус вычитки, текст, фото, действия. `review` — блок вычитки. */
export function RecordCard({ record, review }: { record: ObservationRecord; review?: ReactNode }) {
  const { t } = useI18n();
  const { index, ctrl } = useSession();
  const nav = useNav();
  const analysis = hasValidAnalysis(record) ? record.analysis : null;
  const zoneId = analysis?.zone ?? record.zone;
  const point = analysis ? index.byId.get(analysis.item) : undefined;

  const remove = () => {
    if (!window.confirm(t("record.deleteConfirm"))) return;
    ctrl.update((s) => deleteRecordFrom(s, record.id));
  };

  return (
    <article className="border-b border-line p-s7 last:border-b-0" data-record={record.id}>
      <div className="flex items-center justify-between gap-s5">
        <Tag>{index.catalogue.zones[zoneId] ?? t("record.noZone")}</Tag>
        <Tag tone={analysis?.confirmed ? "ok" : "accent"}>
          {analysis?.confirmed ? t("record.confirmed") : analysis ? t("record.check") : t("record.saved")}
        </Tag>
      </div>
      {point ? <p className="mt-s3 text-meta text-ink-2">{point.label || point.process} · {analysis?.level}</p> : null}
      <p className="my-s5 whitespace-pre-wrap text-body" data-testid="record-text">
        {record.text}
      </p>
      <div className="flex flex-wrap gap-s4">
        {record.photos.map((photo) => (
          <button
            key={photo.id}
            type="button"
            aria-label={t("record.openPhoto")}
            data-testid="record-photo"
            onClick={() => {
              nav.openPhoto(record.id, photo.id);
            }}
          >
            <SecureImage
              className="h-[58px] w-[63px] rounded-control object-cover"
              src={photo.data}
              alt={t("record.photoAlt")}
            />
          </button>
        ))}
      </div>
      {review}
      <div className="mt-s4 flex flex-wrap gap-s3">
        <Button
          small
          variant="ghost"
          data-testid="record-edit"
          onClick={() => {
            nav.openEditor({ recordId: record.id });
          }}
        >
          {t("record.edit")}
        </Button>
        <Button small variant="danger" data-testid="record-delete" onClick={remove}>
          {t("record.delete")}
        </Button>
      </div>
    </article>
  );
}
