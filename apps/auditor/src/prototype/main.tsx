/** Three throwaway layouts of the same walk, selected by ?variant=A|B|C.
 * Design question: zone checklist + one capture flow, without a second domain.
 * Isolated entry: no product API, model, storage, score or report submission.
 */
import { createRoot } from "react-dom/client";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { LANGS, detectLang } from "../i18n";
import { dictionaries, en, type Key } from "./texts";
import mark from "../../../../src/web/static/icon-32.png";
import "../styles.css";
import "./prototype.css";
type Variant = "A" | "B" | "C";
type Tab = "walk" | "entries" | "result";
type Kind = "violation" | "condition" | "measurement" | "note";
type Point = {
    id: string;
    zone: string;
    title: Key;
    photo?: boolean;
};
type Entry = {
    id: number;
    point: string;
    text: string;
    photo: string;
    kind: Kind;
    repeat?: boolean;
};
type OldStatus = {
    status: "unverified" | "needsEvidence" | "fixed" | "present";
    intent?: "fixed" | "present";
    photo?: string;
};
type Capture = {
    kind: Kind;
    context: string;
    zone: string;
    text: string;
    photo: string;
    proposed: boolean;
    selected: string;
    proof?: {
        id: string;
        intent: "fixed" | "present";
    };
};
function fixture<T>(value: T | null | undefined): T {
    if (value === null || value === undefined)
        throw new Error("Missing prototype fixture");
    return value;
}
const variants: Variant[] = ["A", "B", "C"];
const variantNames: Record<Variant, Key> = { A: "a", B: "b", C: "c" };
const zones: {
    id: string;
    name: Key;
}[] = [{ id: "kitchen", name: "kitchen" }, { id: "dining", name: "dining" }, { id: "storage", name: "storage" }];
const points: Point[] = [
    { id: "k1", zone: "kitchen", title: "surfaces" }, { id: "k2", zone: "kitchen", title: "labels" }, { id: "k3", zone: "kitchen", title: "equipment", photo: true },
    { id: "d1", zone: "dining", title: "tables" }, { id: "d2", zone: "dining", title: "floor" }, { id: "d3", zone: "dining", title: "exit", photo: true },
    { id: "s1", zone: "storage", title: "fridge", photo: true }, { id: "s2", zone: "storage", title: "goods" }, { id: "s3", zone: "storage", title: "light" },
];
const oldIssues: {
    id: string;
    point: string;
    title: Key;
}[] = [{ id: "old-1", point: "k3", title: "demoOldOne" }, { id: "old-2", point: "d3", title: "demoOldTwo" }];
const initialOld: Record<string, OldStatus> = Object.fromEntries(oldIssues.map(item => [item.id, { status: "unverified" }]));
const examplePhoto = "data:image/svg+xml," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="640" height="400" viewBox="0 0 640 400"><rect width="640" height="400" fill="#e5ebf0"/><path d="M0 90h640M0 180h640M120 0v180M260 0v180M400 0v180M540 0v180" stroke="#c5cfd7" stroke-width="3"/><path d="m25 230 500-40 90 130H10z" fill="#a8b7c3"/><path d="m25 230 500-40-30 28-450 40z" fill="#eaf0f5"/><rect x="70" y="270" width="18" height="130" fill="#778b9b"/><rect x="510" y="300" width="18" height="100" fill="#778b9b"/><ellipse cx="290" cy="257" rx="75" ry="21" fill="#bdab80" opacity=".7"/><circle cx="440" cy="224" r="25" fill="#f7fafc"/><path d="M470 207v-40q0-30-28-30" fill="none" stroke="#7890a2" stroke-width="12" stroke-linecap="round"/></svg>');
const emptyCapture = (zone: string, context = "", kind: Kind = "violation"): Capture => ({ zone, context, kind, text: "", photo: "", proposed: false, selected: context || points.find(p => p.zone === zone)?.id || "k1" });
const getPoint = (id: string) => points.find(p => p.id === id) ?? fixture(points[0]);
const variantFromUrl = (): Variant => variants.find(v => v === new URLSearchParams(location.search).get("variant")) ?? "A";
function Prototype() {
    const [lang, setLang] = useState(() => detectLang(location.search, null, navigator.language));
    const [variant, setVariant] = useState<Variant>(variantFromUrl);
    const [tab, setTab] = useState<Tab>("walk");
    const [zone, setZone] = useState("kitchen");
    const [routeOpen, setRouteOpen] = useState(false);
    const [active, setActive] = useState("k1");
    const [expanded, setExpanded] = useState<string | null>(null);
    const [answers, setAnswers] = useState<Record<string, "good" | "issue">>({});
    const [entries, setEntries] = useState<Entry[]>([]);
    const [photos, setPhotos] = useState<Record<string, string>>({});
    const [old, setOld] = useState<Record<string, OldStatus>>(initialOld);
    const [oldOpen, setOldOpen] = useState(false);
    const [captureOpen, setCaptureOpen] = useState(false);
    const [capture, setCapture] = useState<Capture>(() => emptyCapture("kitchen"));
    const [toast, setToast] = useState("");
    const dialog = useRef<HTMLDialogElement>(null);
    const sequence = useRef(1);
    const t = (key: Key, params: Record<string, string | number> = {}) => ((dictionaries[lang] ?? en)[key]).replace(/\{(\w+)\}/g, (whole, name: string) => String(params[name] ?? whole));
    const number = new Intl.NumberFormat(lang);
    const fmt = (n: number) => number.format(n);
    const localPoints = points.filter(p => p.zone === zone);
    const required = points.filter(p => p.photo);
    const pendingOld = oldIssues.filter(i => !["fixed", "present"].includes(old[i.id]?.status ?? "unverified")).length;
    const done = Object.keys(answers).length;
    const isFocused = variant === "C";
    const show = captureOpen || oldOpen;
    useEffect(() => { document.documentElement.lang = lang; }, [lang]);
    useEffect(() => {
        const current = dialog.current;
        if (show && current && !current.open)
            current.showModal();
        if (!show && current?.open)
            current.close();
    }, [show]);
    useEffect(() => {
        if (!toast)
            return;
        const timer = window.setTimeout(() => { setToast(""); }, 4500);
        return () => { window.clearTimeout(timer); };
    }, [toast]);
    useEffect(() => {
        const handler = () => { setVariant(variantFromUrl()); };
        window.addEventListener("popstate", handler);
        return () => { window.removeEventListener("popstate", handler); };
    }, []);
    const changeVariant = (next: Variant) => {
        setVariant(next);
        setRouteOpen(false);
        const url = new URL(location.href);
        url.searchParams.set("variant", next);
        history.replaceState(null, "", url);
    };
    useEffect(() => {
        const key = (event: KeyboardEvent) => {
            if ((event.target as HTMLElement).closest("input,textarea,select,[contenteditable]") || show)
                return;
            if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
                event.preventDefault();
                const step = event.key === "ArrowRight" ? 1 : -1;
                const next = fixture(variants[(variants.indexOf(variant) + step + variants.length) % variants.length]);
                setVariant(next);
                setRouteOpen(false);
                const url = new URL(location.href);
                url.searchParams.set("variant", next);
                history.replaceState(null, "", url);
            }
        };
        window.addEventListener("keydown", key);
        return () => { window.removeEventListener("keydown", key); };
    }, [variant, show]);
    const button = (label: ReactNode, action: () => void, primary = false, extra = "") => <button type="button" className={`btn ${primary ? "btn--primary" : ""} proto-button ${extra}`} onClick={action}>{label}</button>;
    const selectZone = (next: string) => { setZone(next); setActive(fixture(points.find(p => p.zone === next)).id); setExpanded(null); setRouteOpen(true); };
    const openCapture = (context = "", kind: Kind = "violation", proof?: Capture["proof"]) => {
        setCapture({ ...emptyCapture(context ? getPoint(context).zone : zone, context, kind), photo: kind === "condition" && context ? photos[context] ?? "" : "", proof });
        setCaptureOpen(true);
        setOldOpen(false);
    };
    const patchCapture = (change: Partial<Capture>) => { setCapture(c => ({ ...c, ...change, proposed: change.proposed ?? false })); };
    const markGood = (id: string) => { if (answers[id] !== "issue")
        setAnswers(a => ({ ...a, [id]: "good" })); };
    const addEntry = (point: string, text: string, photo: string, kind: Kind, repeat = false) => {
        setEntries(e => [...e, { id: sequence.current++, point, text, photo, kind, repeat }]);
        if (kind === "violation")
            setAnswers(a => ({ ...a, [point]: "issue" }));
    };
    const applyProof = (id: string, intent: "fixed" | "present", photo: string) => {
        const item = fixture(oldIssues.find(i => i.id === id));
        setOld(o => ({ ...o, [id]: { status: intent, photo } }));
        if (intent === "present" && !entries.some(e => e.point === item.point && e.repeat))
            addEntry(item.point, t(item.title), photo, "violation", true);
        setToast(t(intent === "fixed" ? "fixedProof" : "repeatProof"));
    };
    const acceptPhoto = (url: string) => {
        setCapture(c => ({ ...c, photo: url, proposed: false }));
        if (capture.kind === "condition") {
            const point = capture.context || required.find(p => p.zone === capture.zone)?.id || fixture(required[0]).id;
            setPhotos(p => ({ ...p, [point]: url }));
            setToast(t("savedPhoto"));
            if (capture.proof)
                applyProof(capture.proof.id, capture.proof.intent, url);
        }
    };
    const upload = (file?: File) => { if (file)
        acceptPhoto(URL.createObjectURL(file)); };
    const changeKind = (kind: Kind) => {
        patchCapture({kind});
        if (kind === "condition" && capture.photo) {
            const point = capture.context || required.find(p => p.zone === capture.zone)?.id || "k3";
            setPhotos(p => ({...p, [point]: capture.photo}));
            setToast(t("savedPhoto"));
        }
    };
    const propose = () => {
        if (!capture.photo) {
            setToast(t("noPhoto"));
            return;
        }
        setCapture(c => ({ ...c, proposed: true }));
    };
    const commitCapture = () => {
        addEntry(capture.selected, capture.text || t(capture.kind === "measurement" ? "readingText" : "sampleText"), capture.photo, capture.kind);
        setToast(t(capture.kind === "note" ? "savedNote" : capture.kind === "measurement" ? "savedReading" : "saved"));
        setCaptureOpen(false);
    };
    const photoBlock = (p: Point) => <div className="proto-photo-line">
    <span><strong>{t("requiredPhoto")}</strong><small>{t(photos[p.id] ? "attached" : "photoRequiredHint")}</small></span>
    {button(t(photos[p.id] ? "photoReview" : "photoAction"), () => { openCapture(p.id, "condition"); })}
  </div>;
    const pointStatus = (p: Point) => t(answers[p.id] === "good" ? "checked" : answers[p.id] === "issue" ? "hasIssue" : "unchecked");
    const pointActions = (p: Point) => <div className="proto-point-detail">
    <p>{t("criterionText")}</p>
    {p.photo ? photoBlock(p) : null}
    <div className="proto-row">{button(t("good"), () => { markGood(p.id); }, false, answers[p.id] === "good" ? "proto-positive" : "")}{button(t("add"), () => { openCapture(p.id); })}</div>
  </div>;
    const pointList = <div className="proto-point-list">{localPoints.map(p => <article key={p.id} className="proto-point">
    <button className="proto-point-head" aria-expanded={expanded === p.id} onClick={() => { setExpanded(expanded === p.id ? null : p.id); }}>
      <span className={`proto-status ${answers[p.id] ?? ""}`} aria-hidden="true">{answers[p.id] === "good" ? "✓" : answers[p.id] === "issue" ? "!" : ""}</span>
      <span><strong>{t(p.title)}</strong><small>{pointStatus(p)}{p.photo ? ` · ${t(photos[p.id] ? "attached" : "requiredPhoto")}` : ""}</small></span><span aria-hidden="true">{expanded === p.id ? "−" : "+"}</span>
    </button>{expanded === p.id ? pointActions(p) : null}
  </article>)}</div>;
    const zoneSelect = <label className="proto-zone-select"><span>{t("zone")}</span><select className="input" value={zone} onChange={e => { selectZone(e.target.value); }}>{zones.map(z => <option key={z.id} value={z.id}>{t(z.name)}</option>)}</select></label>;
    const oldBanner = <button className="proto-old-banner" onClick={() => { setOldOpen(true); }}><span className="proto-old-icon" aria-hidden="true">↺</span><span><strong>{t("previous")}</strong><small>{t("previousCount", { n: fmt(pendingOld) })}</small></span><span aria-hidden="true">›</span></button>;
    const listView = <><div className="proto-heading"><h1>{t("title")}</h1><p>{t("progress", { done: fmt(done), total: fmt(points.length) })}</p></div>{zoneSelect}{oldBanner}<p className="proto-helper">{t("answerHelp")}</p>{pointList}</>;
    const routeView = <><div className="proto-heading"><h1>{t(routeOpen ? fixture(zones.find(z => z.id === zone)).name : "route")}</h1><p>{t(routeOpen ? "answerHelp" : "routeHelp")}</p></div>{routeOpen ? <>{button(`‹ ${t("allZones")}`, () => { setRouteOpen(false); })}{oldBanner}{pointList}</> : <>{oldBanner}<div className="proto-route">{zones.map((z, n) => {
                const list = points.filter(p => p.zone === z.id);
                const filled = list.filter(p => answers[p.id]).length;
                return <button className="proto-route-stop" key={z.id} onClick={() => { selectZone(z.id); }}><span className="proto-route-number">{fmt(n + 1)}</span><span><strong>{t(z.name)}</strong><small>{t("progress", { done: fmt(filled), total: fmt(list.length) })}</small><progress max={list.length} value={filled}/></span><span>›</span></button>;
            })}</div></>}</>;
    const current = getPoint(active);
    const position = localPoints.findIndex(p => p.id === current.id);
    const focusView = <>{zoneSelect}{oldBanner}<div className="proto-focus"><p>{t("progress", { done: fmt(done), total: fmt(points.length) })}</p><h1>{t(current.title)}</h1><span className="tag">{pointStatus(current)}</span>{pointActions(current)}<div className="proto-row proto-focus-nav">{button("‹", () => { setActive(fixture(localPoints[(position - 1 + localPoints.length) % localPoints.length]).id); }, false, "proto-arrow")}{button(t("nextItem"), () => { setActive(fixture(localPoints[(position + 1) % localPoints.length]).id); })}</div></div>{button(t("list"), () => { changeVariant("A"); })}</>;
    const entriesView = <><div className="proto-heading"><h1>{t("entries")}</h1><p>{t("entryCount", { n: fmt(entries.length) })}</p></div>{entries.length ? entries.map(e => <article className="proto-entry" key={e.id}>{e.photo ? <img src={e.photo} alt={t("photos")}/> : null}<div><span className="proto-kind">{t(e.kind)}</span><h2>{e.kind === "violation" ? t(getPoint(e.point).title) : t(e.kind)}</h2><p>{e.text}</p><small>{t("confirmed")}{e.repeat ? ` · ${t("repeat")}` : ""}</small></div></article>) : <div className="proto-empty"><h2>{t("entriesEmpty")}</h2><p>{t("entriesHelp")}</p>{button(`+ ${t("add")}`, () => { openCapture(); }, true)}</div>}{required.filter(p => photos[p.id]).map(p => <div className="proto-saved-photo" key={p.id}><img src={photos[p.id]} alt={t("photos")}/><span>{t(p.title)}<small>{t("attached")}</small></span></div>)}</>;
    const resultView = <><div className="proto-heading"><h1>{t("resultTitle")}</h1><p>{t("resultHelp")}</p></div><dl className="proto-result">{([
            ["resultGood", `${fmt(done)} / ${fmt(points.length)}`], ["resultIssues", fmt(entries.filter(e => e.kind === "violation").length)], ["resultPhotos", `${fmt(Object.keys(photos).length)} / ${fmt(required.length)}`], ["resultPrevious", fmt(pendingOld)],
        ] as [
            Key,
            string
        ][]).map(([key, val]) => <div key={key}><dt>{t(key)}</dt><dd>{val}</dd></div>)}</dl>{pendingOld > 0 || done < points.length || Object.keys(photos).length < required.length ? <div className="proto-warning"><p>{t("unresolved")}</p>{button(t("previous"), () => { setOldOpen(true); })}</div> : null}{button(t("mockFinish"), () => { setToast(t("mockFinished")); }, true)}</>;
    return <div className="proto-workbench">
    <section className="proto-app" aria-label={t("prototype")}>
      <div className="proto-strip">{t("prototype")}</div>
      <header className="proto-header"><div><img src={mark} width="28" height="28" alt=""/><strong>{t("brand")}</strong></div><label><span className="sr-only">{t("language")}</span><select value={lang} onChange={e => { setLang(e.target.value); const url = new URL(location.href); url.searchParams.set("lang", e.target.value); history.replaceState(null, "", url); }}>{LANGS.map(code => <option value={code} key={code}>{code.toUpperCase()}</option>)}</select></label></header>
      <div className="proto-unit"><strong>{t("unit")}</strong><span>{new Intl.DateTimeFormat(lang, { day: "numeric", month: "long" }).format(new Date(2026, 11, 18))}</span></div>
      <main className="proto-content" key={`${variant}-${zone}-${tab}`}>{tab === "entries" ? entriesView : tab === "result" ? resultView : variant === "A" ? listView : variant === "B" ? routeView : focusView}</main>
      <div className="proto-add-dock"><button type="button" className="proto-add" aria-label={t("add")} onClick={() => { openCapture(isFocused && tab === "walk" ? active : ""); }}><span aria-hidden="true">+</span><strong>{t("addShort")}</strong></button></div>
      <nav className="proto-tabs" aria-label={t("checklist")}>{(["walk", "entries", "result"] as Tab[]).map((item, n) => <button key={item} className={tab === item ? "is-active" : ""} aria-current={tab === item ? "page" : undefined} onClick={() => { setTab(item); }}><span aria-hidden="true">{["☷", "▤", "✓"][n]}</span>{t(item === "walk" ? "checklist" : item)}{item === "entries" && entries.length ? <b>{fmt(entries.length)}</b> : null}</button>)}</nav>
      {toast ? <div className="proto-toast" role="status">{toast}</div> : null}
    </section>
    <aside className="proto-review"><p className="proto-review-label">{t("demoOnly")}</p><h2>{t("reviewTitle")}</h2><p className="proto-question">{t("question")}</p><p>{t("variantsHelp")}</p><p>{t("scenario")}</p><div className="proto-review-note"><strong>{t(variantNames[variant])}</strong><p>{t(variant === "A" ? "recommended" : variant === "B" ? "routeHelp" : "answerHelp")}</p></div><p>{t("proposalExplanation")}</p><p className="proto-helper">{t("boundary")}</p><details className="proto-state"><summary>{t("rawState")}</summary><pre>{JSON.stringify({ variant, tab, zone, answers, entries: entries.map(e => ({ ...e, photo: Boolean(e.photo) })), conditionPhotos: Object.keys(photos), previous: Object.fromEntries(Object.entries(old).map(([id, value]) => [id, { ...value, photo: Boolean(value.photo) }])) }, null, 2)}</pre></details><p>{t("counts", { records: fmt(entries.length), photos: fmt(Object.keys(photos).length) })}</p>{button(t("reset"), () => { setAnswers({}); setEntries([]); setPhotos({}); setOld(initialOld); setTab("walk"); setExpanded(null); })}</aside>
    <div className="proto-switcher" aria-label={t("variant")}>{button("←", () => { changeVariant(fixture(variants[(variants.indexOf(variant) + 2) % variants.length])); })}<span aria-live="polite">{t(variantNames[variant])}</span>{button("→", () => { changeVariant(fixture(variants[(variants.indexOf(variant) + 1) % variants.length])); })}</div>
    <dialog ref={dialog} className="proto-dialog" onCancel={() => { setCaptureOpen(false); setOldOpen(false); }}>
      <header><h2>{t(captureOpen ? "composer" : "previous")}</h2>{button(t("close"), () => { setCaptureOpen(false); setOldOpen(false); })}</header>
      {captureOpen ? <><div className="proto-dialog-body">
        <label className="proto-field"><span>{t("kind")}</span><select className="input" value={capture.kind} disabled={!!capture.proof} onChange={e => { changeKind(e.target.value as Kind); }}>{(["violation", "condition", "measurement", "note"] as Kind[]).map(kind => <option key={kind} value={kind}>{t(kind)}</option>)}</select></label>
        {capture.context ? <p className="proto-context">{t("context", { point: t(getPoint(capture.context).title) })}</p> : null}
        <label className="proto-field"><span>{t("zone")}</span><select className="input" value={capture.zone} disabled={!!capture.proof} onChange={e => { const next = e.target.value; patchCapture({ zone: next, context: "", selected: fixture(points.find(p => p.zone === next)).id }); }}>{zones.map(z => <option key={z.id} value={z.id}>{t(z.name)}</option>)}</select></label>
        <p className="proto-helper">{t("softContext")}</p>
        <div className="proto-upload"><strong>{t("photos")}</strong>{capture.photo ? <div className="proto-thumb"><img src={capture.photo} alt={t("photos")}/>{capture.kind !== "condition" ? button(t("removePhoto"), () => { patchCapture({ photo: "" }); }) : <span className="proto-saved">✓ {t("attached")}</span>}</div> : null}<div className="proto-row"><label className="btn proto-button">{t("camera")}<input className="sr-only" type="file" accept="image/*" capture="environment" onChange={e => { upload(e.target.files?.[0]); }}/></label><label className="btn proto-button">{t("gallery")}<input className="sr-only" type="file" accept="image/*" onChange={e => { upload(e.target.files?.[0]); }}/></label></div>{button(t("example"), () => { acceptPhoto(examplePhoto); })}</div>
        {capture.kind === "condition" ? <div className="proto-photo-notice"><strong>{t(capture.photo ? "attached" : "requiredPhoto")}</strong><p>{t(capture.photo ? "photoSavedHint" : "photoHint")}</p>{capture.photo ? button(t("optionalAnalysis"), () => { setCapture(c => ({ ...c, kind: "violation", proposed: true })); }) : null}</div> : <><label className="proto-field"><span>{t("description")}</span><textarea className="textarea" placeholder={t("placeholder")} value={capture.text} onChange={e => { patchCapture({ text: e.target.value }); }}/></label>{button(t("voiceDemo"), () => { patchCapture({ text: t("sampleText") }); })}<p className="proto-helper">{t("voiceHint")}</p></>}
        {capture.kind === "violation" ? <><p className="proto-helper">{t("noPick")}</p>{capture.proposed ? <section className="proto-proposal"><strong>{t("proposed")}</strong><h3>{t(getPoint(capture.selected).title)}</h3><p>{t("classLabel")}: {t("severity")} · {t(fixture(zones.find(z => z.id === getPoint(capture.selected).zone)).name)}</p><p className="proto-helper">{t("noAuto")}</p><details><summary>{t("adjust")}</summary><label className="proto-field"><span>{t("manualItem")}</span><select className="input" value={capture.selected} onChange={e => { setCapture(c => ({ ...c, selected: e.target.value })); }}>{points.map(p => <option key={p.id} value={p.id}>{t(p.title)}</option>)}</select></label></details></section> : <p className="proto-helper">{t("proposeHint")}</p>}</> : null}
      </div><footer>{capture.kind === "condition" ? button(t("photoClose"), () => { setCaptureOpen(false); }, true) : capture.kind === "violation" ? <button className="btn btn--primary proto-button" disabled={!capture.photo} onClick={capture.proposed ? commitCapture : propose}>{t(capture.proposed ? "confirm" : "find")}</button> : <button className="btn btn--primary proto-button" disabled={capture.kind === "note" ? !capture.text.trim() : !capture.photo} onClick={commitCapture}>{t(capture.kind === "note" ? "saveNote" : "saveReading")}</button>}</footer></> : <div className="proto-dialog-body"><p>{t("previousHelp")}</p><p className="proto-policy">{t("proposalPolicy")}</p>{oldIssues.map(item => {
                const value = fixture(old[item.id]);
                const evidence = photos[item.point] || entries.find(e => e.point === item.point)?.photo;
                return <article className="proto-old-card" key={item.id}><small>{t("oldDate")}</small><h3>{t(item.title)}</h3><p className="proto-helper">{t(value.status === "fixed" ? "fixedProof" : value.status === "present" ? "repeatProof" : value.status === "needsEvidence" ? "needsProof" : "notChecked")}</p>
          <div className="proto-row">{button(t("fixed"), () => { setOld(o => ({ ...o, [item.id]: { status: "needsEvidence", intent: "fixed" } })); })}{button(t("remains"), () => { setOld(o => ({ ...o, [item.id]: { status: "needsEvidence", intent: "present" } })); })}{button(t("notChecked"), () => { setOld(o => ({ ...o, [item.id]: { status: "unverified" } })); })}</div>
          {value.status === "needsEvidence" ? <div className="proto-proof"><strong>{t("proof")}</strong><p>{t("proofHint")}</p><p>{t(evidence ? "existingEvidence" : "noEvidence")}</p>{evidence ? button(t("useToday"), () => { applyProof(item.id, fixture(value.intent), evidence); }, true) : null}{button(t("attachProof"), () => { openCapture(item.point, "condition", { id: item.id, intent: fixture(value.intent) }); })}{button(t("later"), () => { setOldOpen(false); })}</div> : null}
          {value.photo ? <img className="proto-evidence" src={value.photo} alt={t("proof")}/> : null}
        </article>;
            })}<p className="proto-helper">{t("oldSummary")}</p></div>}
    </dialog>
  </div>;
}
createRoot(fixture(document.getElementById("root"))).render(<Prototype />);
