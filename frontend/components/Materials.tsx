"use client";
import { useEffect, useState, useRef } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Clock3,
  FolderHeart,
  LibraryBig,
  NotebookPen,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { Mark, SampleArt } from "./Art";
import { LessonForm } from "./LessonForm";
import { Board } from "./Board";
import { library, type Studio } from "../hooks/useStudio";
import { Review } from "./Review";
import { lessonError } from "../lib/lesson";
import {
  createMaterial,
  listMaterials,
  writeMaterial,
  waterSource,
  type Material,
  type Action,
} from "../lib/materials";
import "../styles/materials.css";

const when = new Intl.DateTimeFormat("tr-TR", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});
const lower = (text: string) =>
  text.toLocaleLowerCase("tr-TR").replaceAll("ı", "i");

export function Materials({
  studio,
  navigate,
}: {
  studio: Studio;
  navigate: (next: Studio | null, push?: boolean, scroll?: boolean) => void;
}) {
  const current = studio.material;
  const setup = studio.screen === "ders-ayarlari";
  const onClose = () => navigate(null);
  const [list, setList] = useState<Material[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [remove, setRemove] = useState<Material | null>(null);
  const [query, setQuery] = useState(""),
    [status, setStatus] = useState("all");
  const [loading, setLoading] = useState(true);
  const refreshKey = useRef(0);
  async function refresh() {
    const k = ++refreshKey.current;
    try {
      const data = await listMaterials();
      if (refreshKey.current === k) {
        setList(data);
        setError("");
      }
    } catch {
      setError(
        "Materyaller açılamadı. Tarayıcı depolama izinlerini kontrol edin.",
      );
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    if (current) return;
    void refresh();
    const update = () => void refresh();
    window.addEventListener("focus", update);
    return () => window.removeEventListener("focus", update);
  }, [current]);
  function open(m: Material | null, settings = false) {
    if (!m) {
      setList([]);
      setLoading(true);
      setQuery("");
      setStatus("all");
    }
    navigate(
      m
        ? { screen: settings ? "ders-ayarlari" : "karsilastirma", material: m }
        : library,
    );
    setError("");
    setRemove(null);
  }
  async function save(m: Material, action: Action = "edit"): Promise<boolean> {
    if (busy) return false;
    setBusy(true);
    setError("");
    try {
      const next = await writeMaterial(m, action);
      if (action === "delete") {
        setList((prev) => prev.filter((x) => x.id !== m.id));
        setRemove(null);
      } else if (setup) open(next);
      else navigate({ screen: "karsilastirma", material: next }, false, false);
      return true;
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : "Kayıt başarısız. Tarayıcı depolamasını kontrol edin.",
      );
      window.scrollTo(0, 0);
      return false;
    } finally {
      setBusy(false);
    }
  }
  const shown = list.filter(
    (m) =>
      (status === "all" || (status === "approved") === !!m.approvedAt) &&
      lower(
        [
          m.title,
          m.lesson.subject,
          m.lesson.topic,
          m.lesson.grade_level + ". sınıf",
          m.lesson.learning_goal,
        ].join(" "),
      ).includes(lower(query.trim())),
  );
  if (studio.screen === "tahta") {
    const m = studio.material;
    if (m.approvedAt || (m.revision === 0 && m.origin === "example"))
      return (
        <main>
          <Board
            example={!m.revision}
            variant={m.content.variants[0]}
            wide={m.lesson.supports.wide_spacing}
            onClose={onClose}
          />
        </main>
      );
    return (
      <main className="shell materials">
        <button onClick={onClose}>
          <ArrowLeft />
          Kaynaklara dön
        </button>
        <section className="surface mlEmpty boardGate">
          <h1>Mobil tahta</h1>
          <h2>{m.title}</h2>
          <p>
            Bu materyal henüz taslak. Tahtada göstermek için karşılaştırma
            ekranında soruları kontrol edip öğretmen onayı verin.
          </p>
          <button className="primary" onClick={() => open(m)}>
            Karşılaştırmaya git <ArrowRight />
          </button>
          <button
            onClick={() =>
              navigate({
                screen: "tahta",
                material: createMaterial(waterSource),
              })
            }
          >
            Örnek tahtayı aç
          </button>
        </section>
      </main>
    );
  }
  return (
    <>
      <header>
        <div className="shell mlTop">
          <div className="identity">
            {current ? (
              <button
                className="brand homeBrand"
                disabled={busy}
                aria-label="Kaynaklara dön"
                title="Kaynaklara dön"
                onClick={onClose}
              >
                <ArrowLeft />
                <Mark />
                Payda
              </button>
            ) : (
              <span className="brand">
                <Mark />
                Payda
              </span>
            )}
            <span>Öğretmen alanı</span>
          </div>
          {!setup && (
            <button
              disabled={busy}
              onClick={current ? () => open(null) : onClose}
            >
              {current ? (
                <>
                  <LibraryBig />
                  Materyallerim
                </>
              ) : (
                <>
                  <ArrowLeft />
                  Kaynaklara dön
                </>
              )}
            </button>
          )}
        </div>
      </header>
      <main className="shell materials">
        {error && <p role="alert">{error}</p>}
        {!current ? (
          <>
            <div className="mlTitle">
              <div>
                <h1>Materyallerim</h1>
                <p>Bu tarayıcıda saklanan dersler ve etkinlikler.</p>
              </div>
              <button className="primary" onClick={onClose}>
                <Plus />
                Kaynaktan hazırla
              </button>
            </div>
            <div className="mlFilters">
              <label className="mlSearch">
                <Search />
                <input
                  type="search"
                  aria-label="Materyal ara"
                  placeholder="Başlık, ders, konu veya sınıf ara"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </label>
              <select
                aria-label="Onay durumu"
                value={status}
                onChange={(e) => setStatus(e.target.value)}
              >
                <option value="all">Tüm durumlar</option>
                <option value="draft">Taslak</option>
                <option value="approved">Onaylı</option>
              </select>
            </div>
            {loading ? (
              <p role="status">Materyaller yükleniyor…</p>
            ) : list.length === 0 ? (
              <section className="surface mlEmpty">
                <FolderHeart size={44} />
                <h2>İlk materyalinizi hazırlayın</h2>
                <p>
                  Metni çıkardıktan sonra “Materyal hazırla” ile ders
                  bilgilerini ekleyin. İsterseniz örnek etkinlik üzerinden
                  deneyin.
                </p>
                <button
                  className="sample"
                  onClick={() => open(createMaterial(waterSource), true)}
                >
                  <SampleArt />
                  <span>
                    <small>Örnek etkinlik</small>
                    <b>Suyun yolculuğu</b>
                  </span>
                  <ArrowRight />
                </button>
              </section>
            ) : !shown.length ? (
              <div className="surface mlEmpty">
                <h2>Sonuç bulunamadı</h2>
                <button
                  onClick={() => {
                    setQuery("");
                    setStatus("all");
                  }}
                >
                  Filtreleri temizle
                </button>
              </div>
            ) : (
              <div className="mlGrid">
                {shown.map((m) => (
                  <article className="surface mlCard" key={m.id}>
                    <div className="mlBar">
                      <span className={m.approvedAt ? "mlGood" : "mlDraft"}>
                        {m.approvedAt ? <CheckCircle2 /> : <Clock3 />}
                        {m.approvedAt ? "Onaylı" : "Taslak"}
                      </span>
                      <button
                        className="icon"
                        aria-label={m.title + " materyalini sil"}
                        onClick={() => setRemove(m)}
                      >
                        <Trash2 />
                      </button>
                    </div>
                    <h2>{m.title}</h2>
                    <p>
                      {m.lesson.subject} · {m.lesson.grade_level}. sınıf
                    </p>
                    <small>{m.lesson.topic || m.lesson.learning_goal}</small>
                    <div className="mlBar mlBottom">
                      <small>{when.format(m.updatedAt)}</small>
                      <button disabled={busy} onClick={() => open(m)}>
                        Aç
                        <ArrowRight />
                      </button>
                    </div>
                    {remove?.id === m.id && (
                      <div
                        className="mlConfirm"
                        role="group"
                        aria-label="Silme onayı"
                      >
                        <p>
                          Bu materyal kalıcı olarak silinsin mi? Kaynak taslağı
                          korunur.
                        </p>
                        <div className="mlTools">
                          <button
                            disabled={busy}
                            onClick={() => setRemove(null)}
                          >
                            Vazgeç
                          </button>
                          <button
                            disabled={busy}
                            onClick={() => void save(m, "delete")}
                          >
                            Sil
                          </button>
                        </div>
                      </div>
                    )}
                  </article>
                ))}
              </div>
            )}
          </>
        ) : setup ? (
          <Settings
            key={current.id}
            m={current}
            busy={busy}
            onCancel={() => (current.revision ? open(current) : onClose())}
            save={save}
          />
        ) : (
          <Review
            key={current.id}
            material={current}
            busy={busy}
            save={save}
            settings={() => open(current, true)}
          />
        )}
      </main>
    </>
  );
}

export type Save = (m: Material, action?: Action) => Promise<boolean>;
function Settings({
  m,
  busy,
  onCancel,
  save,
}: {
  m: Material;
  busy: boolean;
  onCancel: () => void;
  save: Save;
}) {
  const [title, setTitle] = useState(m.title),
    [lesson, setLesson] = useState(m.lesson);
  const [submitted, setSubmitted] = useState(false);
  const warning = !title.trim() ? "Materyal adını girin." : lessonError(lesson);
  return (
    <>
      <div className="mlTitle">
        <div>
          <h1>
            {m.revision || m.origin === "example"
              ? "Ders ayarları"
              : "Materyal hazırla"}
          </h1>
          <p>
            Öğrencileriniz için etkinliğin hedefini ve destekleri belirleyin.
          </p>
        </div>
        <button disabled={busy} onClick={onCancel}>
          <X />
          Vazgeç
        </button>
      </div>
      <div className="mlSetup">
        <form
          className="surface mlBox"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            setSubmitted(true);
            if (!warning) void save({ ...m, title: title.trim(), lesson });
          }}
        >
          <fieldset disabled={busy}>
            <label className="mlLabel">
              Materyal adı
              <input
                required
                value={title}
                maxLength={120}
                onChange={(e) => setTitle(e.target.value)}
              />
            </label>
            <LessonForm value={lesson} onChange={setLesson} />
          </fieldset>
          {m.approvedAt && (
            <p className="offline">
              Yeni ayarları kaydettiğinizde öğretmen onayı kalkar.
            </p>
          )}
          {submitted && warning && <div role="alert">{warning}</div>}
          <div className="mlFooter">
            <button disabled={busy} className="primary">
              {m.revision ? "Ayarları kaydet" : "Kaydet ve karşılaştır"}
              <ArrowRight />
            </button>
          </div>
        </form>
        <aside className="mlSide">
          <section className="surface mlBox">
            <h2>
              <BookOpen />
              Kaynak metin
            </h2>
            <small>
              {m.pages.length} sayfa ·{" "}
              {m.pages.reduce((a, p) => a + p.paragraphs.length, 0)} paragraf
            </small>
            <div className="mlExcerpt">
              {m.pages.map((p) => (
                <p key={p.number}>{p.text}</p>
              ))}
            </div>
          </section>
          <p className="mlTip">
            <NotebookPen />
            Materyal, kaynak taslağından ayrı saklanır. Sonraki adımda soruları
            yazabilir, yerel AI ile üretebilir veya JSON dosyasından
            yükleyebilirsiniz.
          </p>
        </aside>
      </div>
    </>
  );
}
