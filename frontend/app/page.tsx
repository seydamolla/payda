"use client";

import { useEffect, useState, useRef, type ReactNode } from "react";
import {
  FolderOpen,
  Camera as CameraIcon,
  Check,
  ChevronRight,
  CircleAlert,
  CloudOff,
  FileImage,
  FileText,
  FileUp,
  HardDrive,
  LoaderCircle,
  Plus,
  RefreshCw,
  ScanText,
  ShieldCheck,
  Trash2,
  Type,
  Upload,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { Mark, Scholar, FolderArt, SampleArt } from "../components/Art";
import { PhoneLink, NetworkNotice } from "../components/PhoneLink";
import { preparePhoto } from "../lib/photo";
import { ImageEditor } from "../components/ImageEditor";
import { Materials } from "../components/Materials";
import { PdfPreview } from "../components/PdfPreview";
import { LessonShortcuts } from "../components/LessonShortcuts";
import { useStudio, library } from "../hooks/useStudio";
import {
  createMaterial,
  uid,
  waterText as example,
  type Source,
} from "../lib/materials";
import { Result } from "../components/Result";
import { Camera } from "../components/Camera";
import { extract } from "../lib/api";
import { listDrafts, deleteDraft, getDraft } from "../lib/indexedDB";
import { useAutoSave } from "../lib/offlineManager";
import { useConnectivity } from "../hooks/useConnectivity";
import type { Draft } from "../lib/types";

type Tab = "file" | "camera" | "text";
const tabs: [Tab, string, ReactNode][] = [
  ["file", "Dosya yükle", <FileUp key="f" />],
  ["camera", "Kamera", <CameraIcon key="c" />],
  ["text", "Metin gir", <Type key="t" />],
];
const when = new Intl.DateTimeFormat("tr-TR", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});
const newDraft = (): Draft => ({
  id: uid(),
  source: "text",
  title: "",
  raw: "",
  pages: [],
  warnings: [],
  updatedAt: Date.now(),
});
const blank = { pages: [], warnings: [], method: undefined };
const labelOf = (d: Draft) =>
  d.title.trim() ||
  d.fileName ||
  d.raw.trim().split("\n")[0].slice(0, 60) ||
  "Adsız kaynak";

export default function Home() {
  const { studio, navigate, visit, loading: opening, message } = useStudio();
  const [maskedDraft, setMaskedDraft] = useState<string>();
  const [tab, setTab] = useState<Tab>("file"),
    [draft, setDraft] = useState<Draft | null>(null);
  const [entries, setEntries] = useState<Draft[]>([]),
    [loading, setLoading] = useState(true);
  const [error, setError] = useState(""),
    [storeError, setStoreError] = useState(false);
  const [busy, setBusy] = useState(false),
    [drag, setDrag] = useState(false);
  const [showAll, setShowAll] = useState(false),
    [confirm, setConfirm] = useState("");
  const [saved, setSaved] = useState(false);
  const { state, flush } = useAutoSave(draft);
  const net = useConnectivity();
  const controller = useRef<AbortController | null>(null);
  const input = useRef<HTMLInputElement>(null),
    result = useRef<HTMLDivElement>(null);
  const refreshId = useRef(0);
  async function refreshList() {
    const n = ++refreshId.current;
    try {
      const all = await listDrafts();
      if (n === refreshId.current) {
        setEntries(all);
        setStoreError(false);
      }
    } catch {
      setStoreError(true);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    void refreshList();
    if (
      process.env.NODE_ENV === "production" &&
      window.isSecureContext &&
      "serviceWorker" in navigator
    )
      navigator.serviceWorker.register("/sw.js").catch(() => {
        setError(
          "Çevrimdışı açılış hazırlanamadı. Sekmeyi kapatmadan çalışabilirsiniz.",
        );
      });
    const focus = () => void refreshList();
    window.addEventListener("focus", focus);
    return () => window.removeEventListener("focus", focus);
  }, []);
  useEffect(() => {
    if (state === "saved") {
      const t = setTimeout(() => void refreshList(), 320);
      return () => clearTimeout(t);
    }
  }, [state, draft]);
  function patch(values: Partial<Draft>) {
    setDraft((prev) => ({
      ...(prev || newDraft()),
      ...(values.demoSelected ? blank : {}),
      ...values,
      demoSelected: values.raw === undefined ? prev?.demoSelected : values.demoSelected === true,
      updatedAt: Math.max(Date.now(), (prev?.updatedAt || 0) + 1),
    }));
    setSaved(false);
    setError("");
  }
  async function persist() {
    try {
      await flush();
      return true;
    } catch {
      setError(
        "Cihazda yer açın veya kaynağı kopyalayın. Taslak kaydedilemedi.",
      );
      return false;
    }
  }
  async function reset(next: Tab = "file") {
    if (busy || !(await persist())) return;
    setTab(next);
    setDraft(null);
    setError("");
    setSaved(false);
    setConfirm("");
    await refreshList();
  }
  async function load(d: Draft) {
    if (busy || !(await persist())) return;
    try {
      const current = await getDraft(d.id);
      if (!current) throw new Error();
      setDraft(current);
      setTab(current.file ? "file" : "text");
      setError("");
      setConfirm("");
      setSaved(false);
      window.scrollTo({ top: 0, behavior: "instant" });
    } catch {
      setError("Bu taslak açılamadı. Listeyi yenileyin.");
    }
  }
  async function remove(id: string) {
    try {
      if (id === draft?.id) {
        await flush().catch(() => {});
        setDraft(null);
        setTab("file");
        setSaved(false);
      }
      await deleteDraft(id);
      setConfirm("");
      await refreshList();
    } catch {
      setError("Taslak silinemedi. Tekrar deneyin.");
    }
  }
  async function choose(file: File, camera = false) {
    if (busy) return;
    const ext = file.name.toLowerCase().split(".").pop() || "";
    if (!file.size) return setError("Bu dosya boş. Başka bir dosya seçin.");
    if (file.size > 10485760 && !camera)
      return setError("Dosya 10 MB sınırını aşıyor.");
    if (
      !camera &&
      !["png", "jpg", "jpeg", "webp", "heic", "heif", "pdf", "txt"].includes(
        ext,
      )
    )
      return setError("PDF, JPG, PNG, WebP veya TXT seçin.");
    const source = camera
      ? "image"
      : ext === "pdf"
        ? "pdf"
        : ext === "txt"
          ? "text"
          : "image";
    setBusy(true);
    setError("");
    try {
      if (source === "image") {
        file = await preparePhoto(file, camera);
      }
      if (!(await persist())) return;
      setDraft({
        ...newDraft(),
        fileName: file.name,
        file,
        source,
        title: file.name.replace(/\.[^.]+$/, "").slice(0, 100),
      });
      setSaved(false);
      setTab("file");
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : "Görsel açılamadı. JPG veya PNG seçin.",
      );
    } finally {
      setBusy(false);
    }
  }
  async function processDraft() {
    if (!draft || busy) return;
    const c = new AbortController();
    controller.current = c;
    const timer = setTimeout(() => c.abort("timeout"), 125000);
    setBusy(true);
    setError("");
    try {
      const data = await extract(draft, c.signal);
      if (!c.signal.aborted) {
        patch(data);
        requestAnimationFrame(() =>
          result.current?.scrollIntoView({ block: "start" }),
        );
      }
    } catch (ex) {
      setError(
        c.signal.aborted
          ? c.signal.reason === "timeout"
            ? "İşlem uzadı. Daha az sayfayla deneyin."
            : "İşlem durduruldu."
          : (ex as Error).message,
      );
      net.refresh();
    } finally {
      clearTimeout(timer);
      setBusy(false);
      controller.current = null;
    }
  }
  function openStudio(source: Source) {
    if (!busy)
      navigate(
        { screen: "ders-ayarlari", material: createMaterial(source, draft?.demoSelected) },
        true,
      );
  }
  if (studio) return <Materials studio={studio} navigate={navigate} />;
  const selected = draft?.file;
  const ok = !!(selected || draft?.raw.trim());
  return (
    <>
      <header>
        <div className="shell flex flex-wrap items-center justify-between gap-3">
          <div className="identity">
            <span className="brand">
              <Mark />
              Payda
            </span>
            <span>Öğretmen alanı</span>
          </div>
          <div className="headerTools">
            <button
              className="network"
              onClick={net.refresh}
              title="Ağ, yerel API ve OCR durumunu yenile"
            >
              <span>
                {net.internet ? <Wifi /> : <WifiOff />}{" "}
                {net.internet === null
                  ? "Ağ aranıyor"
                  : net.internet
                    ? "Ağ bağlı"
                    : "Çevrimdışı"}
              </span>
              <span className={net.api ? "healthy" : ""}>
                <HardDrive />{" "}
                {net.api === null
                  ? "Kontrol ediliyor"
                  : net.api
                    ? "Yerel servis hazır"
                    : "Servis kapalı"}
              </span>
              <RefreshCw />
            </button>
            <PhoneLink />
          </div>
        </div>
      </header>
      <main className="shell">
        <div className="heading flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1>Ders kaynakları</h1>
            <p>Dosya yükleyin, fotoğraf çekin veya ders metninizi yazın.</p>
          </div>
          {draft && (
            <button disabled={busy} onClick={() => reset()}>
              <Plus />
              Yeni kaynak
            </button>
          )}
        </div>
        <a className="workshopLink" href="/atolye/">Öğrenme atölyesi <ChevronRight /></a>
        <LessonShortcuts
          busy={busy || opening}
          visit={visit}
          openLibrary={() => navigate(library, true)}
        />
        {message && <p role="alert">{message}</p>}
        <NetworkNotice />
        <div className="workspace">
          <div className="editor">
            <section className="surface">
              <div className="tabs" role="group" aria-label="Kaynak türü">
                {tabs.map(([id, label, icon]) => (
                  <button
                    key={id}
                    aria-pressed={tab === id}
                    disabled={busy}
                    onClick={() => {
                      if (tab !== id) void reset(id);
                    }}
                  >
                    {icon}
                    {label}
                  </button>
                ))}
              </div>
              <div className="entry">
                <input
                  type="file"
                  aria-label="Kaynak dosyası"
                  ref={input}
                  hidden
                  accept=".pdf,.jpg,.jpeg,.png,.webp,.heic,.heif,.txt,application/pdf,text/plain,image/*"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) void choose(f);
                    e.target.value = "";
                  }}
                />
                {draft && (
                  <label className="titleInput">
                    Kaynak adı
                    <input
                      placeholder="Ör. Su döngüsü"
                      maxLength={100}
                      disabled={busy}
                      value={draft.title}
                      onChange={(e) => patch({ title: e.target.value })}
                    />
                  </label>
                )}
                {tab === "file" && !selected && (
                  <div
                    className={"drop" + (drag ? " drag" : "")}
                    onDragOver={(e) => {
                      e.preventDefault();
                      setDrag(true);
                    }}
                    onDragLeave={() => setDrag(false)}
                    onDrop={(e) => {
                      e.preventDefault();
                      setDrag(false);
                      if (e.dataTransfer.files.length !== 1)
                        return setError("Her seferinde bir dosya seçin.");
                      void choose(e.dataTransfer.files[0]);
                    }}
                  >
                    <Scholar />
                    <h2>
                      <span className="desktopCopy">
                        Dosyanızı buraya bırakın
                      </span>
                      <span className="mobileCopy">Ders kaynağı ekleyin</span>
                    </h2>
                    <p>PDF, JPG, PNG, WebP veya TXT</p>
                    <button
                      className="primary"
                      disabled={busy}
                      onClick={() => input.current?.click()}
                    >
                      <Upload />
                      Dosya seç
                    </button>
                    <small>
                      En fazla 10 MB <span aria-hidden="true">·</span> 5 sayfa
                    </small>
                  </div>
                )}
                {tab === "file" && selected && draft && (
                  <>
                    <div className="selected">
                      <FileText />
                      <span>{draft.fileName}</span>
                      <small>
                        {selected.size < 1024
                          ? selected.size + " B"
                          : selected.size < 1048576
                            ? Math.ceil(selected.size / 1024) + " KB"
                            : (selected.size / 1048576).toLocaleString(
                                "tr-TR",
                                { maximumFractionDigits: 2 },
                              ) + " MB"}
                      </small>
                      <button
                        className="icon"
                        disabled={busy}
                        aria-label="Başka dosya seç"
                        title="Başka dosya seç"
                        onClick={() => input.current?.click()}
                      >
                        <RefreshCw />
                      </button>
                    </div>
                    {draft.source === "pdf" && (
                      <PdfPreview key={draft.id} file={selected} />
                    )}
                    {draft.source === "image" && (
                      <ImageEditor
                        file={selected}
                        disabled={busy}
                        onDone={(file) =>
                          patch({ ...blank, file, fileName: "duzenlenmis.jpg" })
                        }
                      />
                    )}
                  </>
                )}
                {tab === "camera" && (
                  <Camera onFile={(f) => void choose(f, true)} />
                )}
                {tab === "text" && (
                  <>
                    <textarea
                      className="sourceText"
                      placeholder="Ders metnini buraya yapıştırın veya yazın…"
                      aria-label="Ders metni"
                      maxLength={500000}
                      disabled={busy}
                      value={draft?.raw || ""}
                      onChange={(e) => patch({ ...blank, raw: e.target.value })}
                    />
                    <div className="flex items-center justify-between gap-3">
                      <small>{Array.from(draft?.raw ?? "").length} karakter</small>
                      {!draft?.raw && (
                        <button
                          className="quiet"
                          onClick={() =>
                            patch({ title: "Suyun yolculuğu", raw: example, demoSelected: true })
                          }
                        >
                          Örnek metni kullan
                        </button>
                      )}
                    </div>
                  </>
                )}
                {error && (
                  <div role="alert">
                    <CircleAlert />
                    {error}
                  </div>
                )}
                {state === "error" && (
                  <div role="alert">
                    Taslak kaydedilemedi.
                    <button onClick={() => persist()}>Yeniden dene</button>
                  </div>
                )}
                {net.api === false && (
                  <p className="offline">
                    <CloudOff />
                    Bilgisayarda servisi başlatın. Telefonda QR kodunu tekrar
                    okutun. Taslaklar cihazda kalır.
                  </p>
                )}
                {net.ocr === false && (
                  <p className="offline">
                    Türkçe OCR kapalı. Fotoğraf ve taranmış PDF için Tesseract
                    kurulumu gerekli.
                  </p>
                )}
                {draft && (
                  <div className="actions flex flex-wrap items-center justify-between gap-3">
                    <button
                      className="quiet"
                      disabled={busy}
                      onClick={async () => {
                        if (await persist()) {
                          setSaved(true);
                          await refreshList();
                        }
                      }}
                    >
                      {state === "saved" ? <Check /> : <HardDrive />}
                      {state === "error"
                        ? "Tekrar kaydet"
                        : state === "saving"
                          ? "Kaydediliyor…"
                          : saved
                            ? "Kaydedildi"
                            : "Taslak kaydedildi"}
                    </button>
                    {busy && controller.current ? (
                      <button onClick={() => controller.current?.abort()}>
                        <X />
                        Durdur
                      </button>
                    ) : null}
                    <button
                      className="primary"
                      disabled={busy || !ok || net.api === false}
                      onClick={processDraft}
                    >
                      {busy ? (
                        <LoaderCircle className="rotate" />
                      ) : (
                        <ScanText />
                      )}
                      {busy ? "Okunuyor…" : "Metni çıkar"}
                    </button>
                  </div>
                )}
              </div>
            </section>
            <div ref={result} style={{ scrollMarginTop: 16 }}>
              {draft && draft.pages.length > 0 && (
                <Result
                  key={draft.id}
                  draft={draft}
                  onPrepare={openStudio}
                  hide={maskedDraft === draft.id}
                  setHide={(value) =>
                    setMaskedDraft(value ? draft.id : undefined)
                  }
                />
              )}
            </div>
            <div className="privacy">
              <ShieldCheck />
              <p>
                Taslaklarınız bu tarayıcıda otomatik saklanır. Metin çıkarma
                bağlı bilgisayarda yapılır.
              </p>
            </div>
          </div>
          <aside>
            <section className="shelf">
              <p>Web taslakları bu tarayıcıda saklanır. Mobil uygulamadaki projeler ayrı tutulur.</p>
              <div className="listHead">
                <h2>
                  <FolderOpen />
                  Taslaklarım
                </h2>
                <button
                  className="icon"
                  aria-label="Taslakları yenile"
                  title="Taslakları yenile"
                  onClick={refreshList}
                >
                  <RefreshCw />
                </button>
              </div>
              {loading ? (
                <p className="muted">Taslaklar yükleniyor…</p>
              ) : storeError ? (
                <div role="alert">
                  Tarayıcı depolaması kullanılamıyor. Site izinlerini kontrol
                  edin.
                </div>
              ) : entries.length === 0 ? (
                <div className="empty">
                  <FolderArt />
                  <h3>Henüz taslak yok</h3>
                  <p>Eklediğiniz kaynaklar burada görünür.</p>
                </div>
              ) : (
                <ul>
                  {entries.slice(0, showAll ? undefined : 5).map((d) => (
                    <li
                      key={d.id}
                      className={d.id === draft?.id ? "current" : ""}
                    >
                      <button
                        className="draft"
                        onClick={() => load(d)}
                        disabled={busy}
                      >
                        {d.source === "image" ? <FileImage /> : <FileText />}
                        <span>
                          <b>{labelOf(d)}</b>
                          <small>
                            {when.format(d.updatedAt)} /{" "}
                            {d.pages.length
                              ? d.pages.length + " sayfa"
                              : "Taslak"}
                          </small>
                        </span>
                      </button>
                      <button
                        className="icon"
                        aria-label={labelOf(d) + " taslağını sil"}
                        disabled={busy}
                        onClick={() => setConfirm(d.id)}
                      >
                        <Trash2 />
                      </button>
                      {confirm === d.id && (
                        <div className="confirm">
                          <p>Bu taslak cihazdan silinsin mi?</p>
                          <button onClick={() => setConfirm("")}>Vazgeç</button>
                          <button disabled={busy} onClick={() => remove(d.id)}>
                            Sil
                          </button>
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              )}
              {entries.length > 5 && (
                <button className="quiet" onClick={() => setShowAll(!showAll)}>
                  {showAll ? "Daha az göster" : "Tümünü göster"}
                </button>
              )}
            </section>
            {!draft && (
              <button
                className="sample"
                onClick={() => {
                  setTab("text");
                  patch({ title: "Suyun yolculuğu", raw: example, demoSelected: true });
                }}
              >
                <SampleArt />
                <span>
                  <small>Örnek metinle dene</small>
                  <b>Suyun yolculuğu</b>
                </span>
                <ChevronRight />
              </button>
            )}
          </aside>
        </div>
      </main>
    </>
  );
}
