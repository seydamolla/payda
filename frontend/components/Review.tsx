"use client";
import { useMemo, useState, useEffect, useRef, type ReactNode } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Download,
  FileInput,
  MonitorPlay,
  Pencil,
  Plus,
  Settings2,
  Trash2,
  X,
} from "lucide-react";
import {
  choiceError,
  generationRequest,
  parseGeneration,
  sourceBlocks,
  type Item,
  type Generation,
} from "../lib/generation";
import {
  checkApproval,
  approvalProblem,
  newItem,
  type Material,
} from "../lib/materials";
import type { Save } from "./Materials";
import type { Target } from "../lib/queue";
import { GenerationPanel } from "./GenerationPanel";
import { Board } from "./Board";

function Dialog({
  title,
  close,
  children,
  busy,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  busy: boolean;
}) {
  const node = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = node.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      className="mlDialog"
      ref={node}
      aria-labelledby="editHeading"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
    >
      <div className="mlBar">
        <h2 id="editHeading">{title}</h2>
        <button
          aria-label="Kapat"
          className="icon"
          disabled={busy}
          onClick={close}
        >
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}

function downloadRequest(m: Material) {
  const request = generationRequest(m.id, m.pages, m.lesson);
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(request, null, 2)], { type: "application/json" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = "payda-istek.json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

type Panel =
  "add" | "edit" | "intro" | "import" | "delete" | "approve" | "withdraw";
export function Review({
  material: m,
  settings,
  busy,
  save,
}: {
  material: Material;
  settings: () => void;
  busy: boolean;
  save: Save;
}) {
  const [variant, setVariant] = useState(0),
    [position, setPosition] = useState(0);
  const [panel, setPanel] = useState<Panel | null>(null);
  const [target, setTarget] = useState<Target>();
  const [generating, setGenerating] = useState(false);
  const [board, setBoard] = useState(false);
  const [boardError, setBoardError] = useState("");
  async function present() {
    if (!(await checkApproval(m).catch(() => false))) {
      setBoardError(
        "Bu sürümün onayı doğrulanamadı. Materyallerim bölümünden güncel kaydı açın.",
      );
      return;
    }
    setBoardError("");
    setBoard(true);
  }
  const [pending, setPending] = useState<Generation>();
  const [raw, setRaw] = useState("");
  const [reading, setReading] = useState(false);
  const [error, setError] = useState("");
  const [checked, setChecked] = useState(false);
  const [first, setFirst] = useState(false);
  const blocks = useMemo(() => sourceBlocks(m.id, m.pages), [m.pages, m.id]);
  const active = m.content.variants[variant] || m.content.variants[0];
  const view = (first ? m.original?.variants[variant] : undefined) ?? active;
  const question = view.items[position];
  const initial = m.original?.variants[variant]?.items.find(
    (q) => q.id === question?.id,
  );
  const refs = question?.source_refs ?? [];
  const referenced = new Set(
    refs.filter((r) => r.source_id === m.id).map((r) => r.block_id),
  );
  const linked = blocks.filter((b) => referenced.has(b.id));
  const focus = useRef<HTMLDivElement>(null);
  const source = useRef<HTMLDivElement>(null);
  const [item, setItem] = useState<Item>(() => newItem());
  const [intro, setIntro] = useState(""),
    [note, setNote] = useState("");
  const problem = approvalProblem(m);
  const findings = m.content.findings.filter((f) => f.status === "OPEN");
  const origin =
    m.origin === "example"
      ? "Hazır örnek · 2 sabit soruyla başlar"
      : m.origin === "manual"
        ? "Öğretmen içeriği"
        : m.origin === "queue"
          ? `Yerel AI · Revizyon ${m.serverRevision}`
          : "JSON dosyasından aktarıldı";
  useEffect(() => {
    const area = source.current;
    if (area) area.scrollTop = Math.max(0, (focus.current?.offsetTop ?? 0) - 8);
  }, [variant, position, first, m.revision]);
  function selectVariant(i: number) {
    setVariant(i);
    setPosition(0);
    setFirst(false);
  }
  function open(name: Panel) {
    setError("");
    setBoardError("");
    setChecked(false);
    setPending(undefined);
    setRaw("");
    setPanel(name);
    setIntro(active.intro);
    setNote(active.secondNote);
    setItem(name === "edit" ? question : newItem());
  }
  async function submit() {
    if (busy || reading) return;
    setError("");
    let next = m;
    let index = position;
    if (panel === "import") {
      if (!pending) return;
      next = {
        ...m,
        origin: "import",
        serverRevision: undefined,
        serverProjectId: undefined,
        content: pending,
        original: pending,
      };
      index = 0;
    } else if (panel !== "approve" && panel !== "withdraw") {
      const items = active.items.slice();
      if (panel === "add" || panel === "edit") {
        if (!item.prompt.trim()) return setError("Soru metni boş olamaz.");
        const issue = choiceError(item);
        if (issue) return setError(issue);
        if (panel === "add") {
          index = items.length;
          items.push(item);
        } else items[position] = item;
      }
      if (panel === "delete") {
        items.splice(position, 1);
        index = Math.max(0, Math.min(position, items.length - 1));
      }
      const replacement = { ...active, items, intro, secondNote: note };
      next = {
        ...m,
        content: {
          ...m.content,
          variants: m.content.variants.map((v) =>
            v.id === active.id ? replacement : v,
          ),
        },
      };
    }
    if (
      await save(
        next,
        panel === "approve" || panel === "withdraw" ? panel : "edit",
      )
    ) {
      if (panel === "import") setVariant(0);
      setPosition(index);
      setFirst(false);
      setPanel(null);
    } else
      setError("Kaydedilemedi. Pencereyi kapatıp kayıt durumunu kontrol edin.");
  }
  function inspect(value: string) {
    try {
      setPending(parseGeneration(value));
      setError("");
    } catch (e) {
      setPending(undefined);
      setError((e as Error).message);
    }
  }
  if (board && m.approvedAt)
    return (
      <Board
        variant={active}
        wide={m.lesson.supports.wide_spacing}
        onClose={() => setBoard(false)}
      />
    );
  const requiresCheck =
    panel === "approve" ||
    (panel === "import" &&
      m.content.variants.some(
        (v) => v.items.length || v.intro || v.secondNote,
      ));
  return (
    <>
      <div className="mlTitle">
        <div>
          <small className="reviewMode">
            {m.revision ? "Karşılaştırma" : "Karşılaştırma · Örnek ders"}
          </small>
          <h1>{m.title}</h1>
          <p>
            {m.lesson.subject} · {m.lesson.grade_level}. sınıf ·{" "}
            {m.lesson.estimated_minutes} dk · {m.lesson.question_count} soru
            hedefi
          </p>
        </div>
        <button disabled={busy} onClick={settings}>
          <Settings2 />
          Ders ayarları
        </button>
      </div>
      <div className="mlActions surface">
        <div>
          <strong>{m.lesson.learning_goal}</strong>
          <small>
            {m.approvedAt
              ? "Bu cihazda onaylandı · " +
                new Date(m.approvedAt).toLocaleString("tr-TR")
              : m.revision
                ? "Bu cihazda taslak olarak kayıtlı"
                : "Örnek ders henüz kaydedilmedi."}
          </small>
        </div>
        <div className="mlTools">
          <button
            className="primary"
            disabled={busy}
            onClick={() => {
              setTarget(undefined);
              setGenerating(true);
            }}
          >
            AI ile üret
          </button>
          <button
            title="Kaynak metni ve ders tercihlerini JSON olarak indir"
            onClick={() => downloadRequest(m)}
          >
            <Download />
            AI isteğini indir
          </button>
          <button onClick={() => open("import")}>
            <FileInput />
            AI çıktısı yükle
          </button>
        </div>
      </div>
      <div className="mlCompare">
        <section className="surface mlBox">
          <div className="mlBar">
            <h2>
              <BookOpen />
              Kaynak metin
            </h2>
            <small>{m.pages.length} sayfa</small>
          </div>
          <div className="mlBlocks" ref={source}>
            {blocks.map((b) => (
              <div
                key={b.id}
                ref={linked[0] === b ? focus : undefined}
                className={linked.includes(b) ? "mlMatch" : ""}
              >
                <small>
                  Sayfa {b.page_number} · Paragraf {b.id.split("-b")[1]}
                </small>
                <p dir="auto">{b.text}</p>
              </div>
            ))}
          </div>
        </section>
        <section className="surface mlBox">
          <div className="mlBar">
            <h2>{origin}</h2>
            {m.original && (
              <button
                className="quiet"
                aria-pressed={first}
                onClick={() => {
                  setPosition(0);
                  setFirst(!first);
                }}
              >
                {first ? "Düzenlenene dön" : "İlk çıktıyı gör"}
              </button>
            )}
          </div>
          {m.content.variants.length > 1 && (
            <div className="mlSwitch">
              {m.content.variants.map((v, i) => (
                <button
                  key={v.id}
                  aria-pressed={i === variant}
                  onClick={() => selectVariant(i)}
                >
                  {v.label}
                </button>
              ))}
            </div>
          )}
          {first && (
            <small>İlk çıktı salt okunur. Değişiklikleriniz korunur.</small>
          )}
          {(view.intro || view.secondNote) && (
            <p className="mlIntro" dir="auto">
              {[view.intro, view.secondNote].filter(Boolean).join("\n")}
            </p>
          )}
          {!first && (
            <button className="quiet" onClick={() => open("intro")}>
              <Pencil />
              Yönergeyi düzenle
            </button>
          )}
          {question ? (
            <div className="mlQuestion">
              <div className="mlBar">
                <strong>
                  Soru {position + 1} / {view.items.length}
                </strong>
                <div className="mlTools">
                  <button
                    className="icon"
                    aria-label="Önceki soru"
                    disabled={!position}
                    onClick={() => setPosition(position - 1)}
                  >
                    <ArrowLeft />
                  </button>
                  <button
                    className="icon"
                    aria-label="Sonraki soru"
                    disabled={position + 1 >= view.items.length}
                    onClick={() => setPosition(position + 1)}
                  >
                    <ArrowRight />
                  </button>
                </div>
              </div>
              <p dir="auto">{question.prompt}</p>
              {view.items.some(
                (other) =>
                  other.id !== question.id &&
                  other.prompt
                    .toLocaleLowerCase("tr")
                    .replace(/[\s\p{P}]/gu, "") ===
                    question.prompt
                      .toLocaleLowerCase("tr")
                      .replace(/[\s\p{P}]/gu, ""),
              ) && <p role="status">Bu sürümde aynı soru tekrarlanıyor.</p>}
              {findings
                .filter((f) => f.item_id === question.id)
                .map((f, i) => (
                  <p key={i} role="status">
                    {f.message}
                  </p>
                ))}
              {!first && initial && m.serverProjectId && (
                <button
                  disabled={busy}
                  onClick={() => {
                    setTarget({ kind: active.kind, id: question.id });
                    setGenerating(true);
                  }}
                >
                  Bu soruyu yeniden üret
                </button>
              )}
              {question.choices.map((c, i) => (
                <p dir="auto" className="mlChoice" key={i}>
                  {i + 1}. {c}
                </p>
              ))}
              {linked.length > 0 && (
                <small className="mlGood">
                  Kaynakta {linked.length} paragraf işaretlendi.
                </small>
              )}
              {refs.some(
                (r) =>
                  !linked.some(
                    (b) => r.source_id === b.source_id && r.block_id === b.id,
                  ),
              ) && (
                <p className="offline">
                  Bazı kaynak referansları eşleşmedi. Metni elle karşılaştırın.
                </p>
              )}
              {!refs.length && (
                <small>Bu soru için kaynak paragrafı belirtilmemiş.</small>
              )}
              {!!(
                question.hints.length ||
                question.step_guides.length ||
                question.glossary_terms.length
              ) && (
                <details>
                  <summary>Destekler</summary>
                  {[
                    ...question.hints,
                    ...question.step_guides,
                    ...question.glossary_terms.map(
                      (t) => t.term + " — " + t.definition,
                    ),
                  ].map((line, i) => (
                    <p key={i}>{line}</p>
                  ))}
                </details>
              )}
              {question.teacher_answer && (
                <details key={question.id + String(first)}>
                  <summary>Öğretmen yanıtı</summary>
                  <p dir="auto">{question.teacher_answer}</p>
                </details>
              )}
              {!first && initial && initial.prompt !== question.prompt && (
                <details>
                  <summary>İlk soru metni</summary>
                  <p>{initial.prompt}</p>
                </details>
              )}
            </div>
          ) : (
            <p className="mlIntro">
              Bu kaynak için henüz soru yok. Soruları kendiniz ekleyebilir,
              yerel AI ile üretebilir veya JSON dosyasından yükleyebilirsiniz.
            </p>
          )}
          {!first && (
            <div className="mlTools">
              {question && (
                <>
                  <button onClick={() => open("edit")}>
                    <Pencil />
                    Soruyu düzenle
                  </button>
                  <button
                    className="icon"
                    aria-label="Soruyu sil"
                    onClick={() => open("delete")}
                  >
                    <Trash2 />
                  </button>
                </>
              )}
              <button
                disabled={view.items.length >= 40}
                onClick={() => open("add")}
              >
                <Plus />
                Soru ekle
              </button>
            </div>
          )}
        </section>
      </div>
      {findings.length > 0 && (
        <div className="offline mlFindings">
          {findings.map((f, i) => (
            <p key={i}>
              {f.severity === "blocking"
                ? "Engel"
                : f.severity === "info"
                  ? "Bilgi"
                  : "Uyarı"}{" "}
              — {f.message}
            </p>
          ))}
        </div>
      )}
      <section className="mlActions surface">
        <div>
          <strong>Öğretmen onayı</strong>
          <small>
            {!m.revision
              ? "Onay vermek için önce örneği materyallerinize kaydedin."
              : m.approvedAt
                ? "Düzenleme yaparsanız yeniden onay gerekir."
                : problem ||
                  "Tüm sürümleri, kaynakları ve cevapları kontrol edin."}
          </small>
        </div>
        {!m.revision ? (
          <button
            className="primary"
            disabled={busy}
            onClick={() => void save(m)}
          >
            Örneği kaydet
          </button>
        ) : m.approvedAt ? (
          <div className="mlTools">
            <button onClick={() => open("withdraw")}>Onayı kaldır</button>
            <button
              className="primary"
              disabled={first}
              onClick={() => void present()}
            >
              <MonitorPlay />
              Tahta modu
            </button>
          </div>
        ) : (
          <button
            className="primary"
            disabled={!!problem || first}
            onClick={() => open("approve")}
          >
            <CheckCircle2 />
            Onayı incele
          </button>
        )}
      </section>
      {boardError && <p role="alert">{boardError}</p>}
      {generating && (
        <Dialog
          title="Yerel AI ile üret"
          busy={busy}
          close={() => setGenerating(false)}
        >
          <GenerationPanel
            material={m}
            busy={busy}
            target={target}
            apply={async ({ content, rev, projectId, original }) => {
              if (
                !(await save(
                  {
                    ...m,
                    origin: "queue",
                    serverRevision: rev,
                    serverProjectId: projectId,
                    content,
                    original,
                  },
                  "edit",
                ))
              )
                return false;
              if (!target) selectVariant(0);
              setGenerating(false);
              return true;
            }}
          />
        </Dialog>
      )}
      {panel && (
        <Dialog
          title={
            {
              edit: "Soruyu düzenle",
              add: "Soru ekle",
              intro: "Yönergeyi düzenle",
              delete: "Soruyu sil",
              import: "AI çıktısı yükle",
              approve: "Öğretmen onayı",
              withdraw: "Onayı kaldır",
            }[panel]
          }
          busy={busy || reading}
          close={() => setPanel(null)}
        >
          <fieldset disabled={busy || reading}>
            {panel === "import" && (
              <>
                <p>
                  PAYDA biçiminde bir JSON dosyası seçin veya çıktıyı
                  yapıştırın. Bu işlem model çalıştırmaz.
                </p>
                <input
                  type="file"
                  aria-label="AI çıktı dosyası"
                  accept=".json,application/json"
                  onChange={async (e) => {
                    const f = e.target.files?.[0];
                    e.target.value = "";
                    if (!f) return;
                    setChecked(false);
                    setPending(undefined);
                    setRaw("");
                    if (f.size > 2000000)
                      return setError("En fazla 2 MB boyutunda JSON seçin.");
                    setReading(true);
                    try {
                      inspect(await f.text());
                    } catch {
                      setError("Dosya okunamadı.");
                    } finally {
                      setReading(false);
                    }
                  }}
                />
                <label className="mlLabel">
                  JSON metni
                  <textarea
                    value={raw}
                    onChange={(e) => {
                      setRaw(e.target.value);
                      setPending(undefined);
                      setChecked(false);
                      setError("");
                    }}
                    rows={4}
                  />
                </label>
                <button disabled={!raw.trim()} onClick={() => inspect(raw)}>
                  JSON’u kontrol et
                </button>
                {pending && (
                  <p role="status">
                    {pending.variants
                      .map((v) => v.label + " · " + v.items.length + " soru")
                      .join(" / ")}
                  </p>
                )}
              </>
            )}
            {panel === "intro" && (
              <>
                <label className="mlLabel">
                  Etkinlik yönergesi
                  <textarea
                    rows={4}
                    maxLength={1200}
                    value={intro}
                    onChange={(e) => setIntro(e.target.value)}
                  />
                </label>
                <label className="mlLabel">
                  İkinci dil notu
                  <textarea
                    rows={2}
                    maxLength={800}
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                  />
                </label>
              </>
            )}
            {(panel === "edit" || panel === "add") && (
              <>
                <label className="mlLabel">
                  Soru metni
                  <textarea
                    rows={3}
                    maxLength={1500}
                    value={item.prompt}
                    onChange={(e) =>
                      setItem({ ...item, prompt: e.target.value })
                    }
                  />
                </label>
                {item.choices.map((c, i) => (
                  <div className="mlBar" key={i}>
                    <input
                      aria-label={"Seçenek " + (i + 1)}
                      maxLength={1500}
                      value={c}
                      onChange={(e) =>
                        setItem({
                          ...item,
                          choices: item.choices.map((x, k) =>
                            i === k ? e.target.value : x,
                          ),
                        })
                      }
                    />
                    <button
                      className="icon"
                      aria-label={"Seçenek sil " + (i + 1)}
                      onClick={() =>
                        setItem({
                          ...item,
                          choices: item.choices.filter((_, k) => i !== k),
                        })
                      }
                    >
                      <Trash2 />
                    </button>
                  </div>
                ))}
                <button
                  className="quiet"
                  disabled={item.choices.length >= 100}
                  onClick={() =>
                    setItem({ ...item, choices: [...item.choices, ""] })
                  }
                >
                  <Plus />
                  Seçenek ekle
                </button>
                <label className="mlLabel">
                  Öğretmen yanıtı
                  <textarea
                    rows={2}
                    maxLength={1200}
                    value={item.teacher_answer}
                    onChange={(e) =>
                      setItem({ ...item, teacher_answer: e.target.value })
                    }
                  />
                </label>
                <small>Bu alan tahtada gösterilmez.</small>
              </>
            )}
            {panel === "delete" && (
              <p>Bu soru ve öğretmen yanıtı düzenlenen sürümden silinsin mi?</p>
            )}
            {panel === "withdraw" && (
              <p>
                Materyal taslağa dönecek. Tekrar onaylanana kadar tahtada
                gösterilemez.
              </p>
            )}
            {panel === "approve" && (
              <>
                <p>
                  Onay yalnızca bu tarayıcıda geçerlidir. Tahtada sadece
                  yönergeler, sorular ve seçenekler gösterilir.
                </p>
                {m.content.variants.map((v) => (
                  <details key={v.id}>
                    <summary>
                      {v.label} · {v.items.length} soru
                    </summary>
                    <p>{v.intro}</p>
                    <p>{v.secondNote}</p>
                    {v.items.map((i, n) => (
                      <p key={i.id}>
                        {n + 1}. {i.prompt} {i.choices.join(" / ")}
                      </p>
                    ))}
                  </details>
                ))}
              </>
            )}
            {requiresCheck && (
              <label className="mlTick">
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={(e) => setChecked(e.target.checked)}
                />
                {panel === "approve"
                  ? "Tüm sürümleri kontrol ettim. Öğrenciye gösterilecek içerik uygun."
                  : "Yeni çıktı mevcut soruların ve düzenlemelerin yerini alacak. Onaylıyorum."}
              </label>
            )}
            {m.approvedAt && panel !== "withdraw" && (
              <p>Kaydettiğinizde mevcut onay kaldırılır.</p>
            )}
            {error && <div role="alert">{error}</div>}
            <div className="mlFooter">
              <button onClick={() => setPanel(null)}>Vazgeç</button>
              <button
                className="primary"
                disabled={
                  busy ||
                  (requiresCheck && !checked) ||
                  (panel === "import" && !pending)
                }
                onClick={() => void submit()}
              >
                {panel === "approve"
                  ? "Onayla"
                  : panel === "delete"
                    ? "Sil"
                    : panel === "import"
                      ? "İçe aktar"
                      : panel === "withdraw"
                        ? "Onayı kaldır"
                        : "Kaydet"}
              </button>
            </div>
          </fieldset>
        </Dialog>
      )}
    </>
  );
}
