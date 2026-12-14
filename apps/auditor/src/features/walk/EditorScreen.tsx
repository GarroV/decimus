import { SecureImage } from "../../shared/SecureImage";
import { useEffect, useState } from "react";
import { Navigate } from "react-router";
import {
  MAX_PHOTOS,
  closeEditor,
  dropEditorPhoto,
  patchEditor,
  saveEditor,
  setEditorContext,
  setEditorZone,
  type EditorError,
} from "../../domain/run";
import { useI18n, type Key } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Screen, FooterHint } from "../../shared/Screen";
import { paths } from "../../shared/paths";
import { Button, Label, Note } from "../../shared/ui";
import { useNav } from "../../shared/useNav";

const ERROR_KEY: Record<EditorError, Key> = {
  describe: "editor.errDescribe",
  photo: "editor.errPhoto",
  pickItem: "editor.errPickItem",
};

/** Карточка замечания: описание, фото, зона и пункт. Черновик карточки хранится в состоянии и переживает обновление. */
export function EditorScreen() {
  const { t } = useI18n();
  const { method, state, index, busy, ctrl } = useSession();
  const nav = useNav();
  const [error, setError] = useState<string | null>(null);
  const draft = state.draft;
  const run = state.run;

  const cancel = () => {
    const current = ctrl.getSnapshot().state.draft;
    if (current && (current.text.trim() || current.photos.length) && !window.confirm(t("editor.cancelConfirm"))) {
      return;
    }
    ctrl.update(closeEditor);
    nav.back();
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        cancel();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
    };
  });

  if (!draft || !run) return <Navigate to={paths.walk(method)} replace />;

  const save = () => {
    if (busy) return;
    const result = saveEditor(ctrl.getSnapshot().state, crypto.randomUUID());
    if (!result.ok) {
      setError(t(ERROR_KEY[result.error]));
      return;
    }
    ctrl.update(() => result.value);
    nav.back();
  };

  const addFiles = (files: FileList | null) => {
    const list = Array.from(files ?? []);
    if (!list.length) return;
    setError(null);
    void ctrl.uploadPhotos(list).then((failure) => {
      if (failure === null) return;
      if (failure === "limit") setError(t("editor.errLimit"));
      else if (failure === "size") setError(t("editor.errSize"));
      else setError(failure.message || t("editor.errUpload"));
    });
  };

  const isTrue = run.mode === "true";
  const title = draft.id ? t("editor.edit") : t("editor.new");

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col" role="dialog" aria-modal="true" aria-label={title}>
      <header className="flex h-[58px] shrink-0 items-center gap-s6 border-b border-line px-s7">
        <Button small variant="ghost" onClick={cancel} data-testid="editor-back">
          {t("editor.back")}
        </Button>
        <h2 className="text-title font-semibold">{title}</h2>
      </header>
      <Screen
        footer={
          <>
            <Button variant="primary" wide disabled={busy} onClick={save} data-testid="save-record">
              {t("editor.save")}
            </Button>
            <FooterHint>{t("editor.saveHint")}</FooterHint>
          </>
        }
      >
        {error ? (
          <Note tone="error" role="alert">
            {error}
          </Note>
        ) : null}
        <Note>{t("editor.note")}</Note>
        <div>
          <span className="field-label">{t("editor.photos", { n: draft.photos.length, max: MAX_PHOTOS })}</span>
          <label
            htmlFor="photos-input"
            className="block cursor-pointer rounded-block border border-dashed border-accent-line bg-accent-soft p-s8 text-center text-body font-medium text-accent"
          >
            {t("editor.addPhotos")}
            <small className="mt-s3 block text-micro font-normal">{t("editor.addPhotosHint")}</small>
          </label>
          <input
            id="photos-input"
            className="sr-only"
            type="file"
            accept="image/*"
            multiple
            onChange={(e) => {
              addFiles(e.target.files);
              e.target.value = "";
            }}
          />
          <div className="my-s6 flex flex-wrap gap-s5" data-testid="editor-photos">
            {draft.photos.map((photo) => (
              <span key={photo.id} className="relative inline-block">
                <SecureImage
                  className="block h-[76px] w-[83px] rounded-control border border-line object-cover"
                  src={photo.data}
                  alt={t("editor.photoAlt")}
                />
                <button
                  type="button"
                  aria-label={t("editor.removePhoto")}
                  className="absolute -right-s3 -top-s3 size-[23px] rounded-full border border-line bg-surface text-lead"
                  onClick={() => {
                    ctrl.update((s) => dropEditorPhoto(s, photo.id));
                  }}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        </div>
        <div>
          <Label htmlFor="fact">{t("editor.fact")}</Label>
          <textarea
            id="fact"
            className="textarea"
            maxLength={1500}
            placeholder={t("editor.factPlaceholder")}
            value={draft.text}
            onChange={(e) => {
              const text = e.target.value;
              ctrl.update((s) => patchEditor(s, { text }));
            }}
          />
          <p className="mt-s4 text-meta text-ink-3">{t("editor.manualOnly")}</p>
        </div>
        <div>
          <Label htmlFor="zone">{t("editor.zone")}</Label>
          <select
            id="zone"
            className="input"
            value={draft.zone}
            onChange={(e) => {
              const zone = e.target.value;
              ctrl.update((s) => setEditorZone(s, index, zone));
            }}
          >
            {Object.entries(index.catalogue.zones).map(([id, name]) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
          <Label htmlFor="context">{t(isTrue ? "editor.contextTrue" : "editor.contextNormal")}</Label>
          <select
            id="context"
            className="input"
            value={draft.context}
            onChange={(e) => {
              const context = e.target.value;
              ctrl.update((s) => setEditorContext(s, index, context));
            }}
          >
            {isTrue ? null : <option value="">{t("editor.contextNone")}</option>}
            {index.items.map((p) => (
              <option key={p.id} value={p.id}>
                {p.code} · {p.title} · {index.catalogue.zones[p.zone] ?? p.zone}
              </option>
            ))}
          </select>
          <p className="mt-s4 text-meta text-ink-3">{t("editor.afterReview")}</p>
        </div>
      </Screen>
    </section>
  );
}
