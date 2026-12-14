import { SecureImage } from "../../shared/SecureImage";
import { Navigate, useParams } from "react-router";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Screen } from "../../shared/Screen";
import { paths } from "../../shared/paths";
import { Button } from "../../shared/ui";
import { useNav } from "../../shared/useNav";

/** Просмотр фотографии наблюдения (оригинал с сервера стенда). */
export function PhotoScreen() {
  const { t } = useI18n();
  const { method, state } = useSession();
  const nav = useNav();
  const { recordId, photoId } = useParams();
  const photo = state.run?.records.find((r) => r.id === recordId)?.photos.find((p) => p.id === photoId);
  if (!photo) return <Navigate to={paths.walk(method)} replace />;
  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col" role="dialog" aria-modal="true" aria-label={t("photo.title")}>
      <header className="flex h-[58px] shrink-0 items-center gap-s6 border-b border-line px-s7">
        <Button small variant="ghost" onClick={nav.back} data-testid="photo-back">
          {t("editor.back")}
        </Button>
        <h2 className="text-title font-semibold">{t("photo.title")}</h2>
      </header>
      <Screen>
        <SecureImage className="h-auto w-full rounded-block" src={photo.data} alt={t("photo.alt")} />
      </Screen>
    </section>
  );
}
