import { useState } from "react";
import type { Source } from "../lib/materials";
import {
  NotebookPen,
  AlertTriangle,
  Copy,
  Check,
  Download,
  FileCheck2,
} from "lucide-react";
import type { Draft, WarningItem } from "../lib/types";

function highlighted(text: string, issues: WarningItem[]) {
  let i = 0;
  const parts: React.ReactNode[] = [];
  for (const w of issues) {
    parts.push(
      text.slice(i, w.start),
      <mark key={w.start} title={w.kind}>
        {text.slice(w.start, w.end)}
      </mark>,
    );
    i = w.end;
  }
  return [...parts, text.slice(i)];
}

export function Result({
  draft: d,
  onPrepare,
  hide,
  setHide,
}: {
  draft: Draft;
  hide: boolean;
  setHide: (value: boolean) => void;
  onPrepare: (source: Source) => void;
}) {
  const [status, setStatus] = useState("");
  const [manual, setManual] = useState(false);
  const names: Record<string, string> = {
    ocr: "Fotoğraftan okundu",
    pdf: "PDF metni",
    text: "Düz metin",
    mixed: "PDF ve OCR",
  };
  const masked = d.pages.map((page) => {
    let text = page.text;
    for (const w of d.warnings.filter((w) => w.page === page.number).reverse())
      text = text.slice(0, w.start) + "[gizlendi]" + text.slice(w.end);
    return text;
  });
  const content = d.pages.map((p, i) => ({
    ...p,
    text: hide ? masked[i] : p.text,
    paragraphs: hide ? masked[i].split("\n\n") : p.paragraphs,
  }));
  function download() {
    const href = URL.createObjectURL(
      new Blob(
        [
          JSON.stringify(
            { title: hide ? "Ders kaynağı" : d.title, pages: content },
            null,
            2,
          ),
        ],
        { type: "application/json" },
      ),
    );
    const a = document.createElement("a");
    a.href = href;
    a.download = "payda-kaynak.json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(href), 30000);
  }
  return (
    <section className="result" aria-labelledby="readTitle">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="readTitle">Çıkarılan metin</h2>
        <span className="hint">
          {names[d.method || ""] || "Kaynak"} / {d.pages.length} sayfa
        </span>
      </div>
      {d.warnings.length > 0 ? (
        <div className="notice" role="status">
          <strong>
            <AlertTriangle />
            {d.warnings.length} olası kişisel veri bulundu
          </strong>
          <p>
            {Array.from(new Set(d.warnings.map((w) => w.kind))).join(", ")}.
            İşaretlenen bölümleri kontrol edin. Başka kişisel bilgiler de
            olabilir.
          </p>
          <label>
            <input
              type="checkbox"
              checked={hide}
              onChange={(e) => {
                setHide(e.target.checked);
                setStatus("");
              }}
            />{" "}
            Önizleme ve dışa aktarımda gizle
          </label>
          {hide && (
            <p>
              İndirilen dosyanın başlığı da gizlenir. Orijinal taslak bu cihazda
              değişmeden kalır.
            </p>
          )}
        </div>
      ) : (
        <p className="hint">
          <FileCheck2 />
          Kişisel bilgi paylaşmadan önce metni gözden geçirin.
        </p>
      )}
      <div className="prepareRow">
        <button
          className="primary"
          onClick={() =>
            onPrepare({
              title: hide
                ? "Ders kaynağı"
                : d.title.trim() ||
                  content[0].text.split("\n")[0].slice(0, 90) ||
                  "Ders kaynağı",
              pages: content,
            })
          }
        >
          <NotebookPen />
          Materyal hazırla
        </button>
        <small>
          {hide
            ? "İşaretli bilgiler gizlenerek aktarılır."
            : "Ders, sınıf ve destekleri seçin."}
        </small>
      </div>
      {d.pages.map((p, i) => (
        <article className="page" key={p.number}>
          <strong>
            Sayfa {p.number} / {p.paragraphs.length} paragraf
          </strong>
          <p>
            {hide
              ? masked[i]
              : highlighted(
                  p.text,
                  d.warnings.filter((x) => x.page === p.number),
                )}
            {!p.text && "Bu sayfada metin bulunamadı."}
          </p>
        </article>
      ))}
      <div className="tools flex flex-wrap gap-2">
        <button
          onClick={async () => {
            try {
              setManual(false);
              await navigator.clipboard.writeText(
                content.map((p) => p.text).join("\n\n"),
              );
              setStatus("Kopyalandı");
            } catch {
              setManual(true);
              setStatus("Seçili metni kopyalamak için basılı tutun.");
            }
          }}
        >
          {status === "Kopyalandı" ? <Check /> : <Copy />}Metni kopyala
        </button>
        <button onClick={download}>
          <Download />
          JSON indir
        </button>
        <span role="status">{status}</span>
      </div>
      {manual && (
        <textarea
          className="sourceText"
          readOnly
          aria-label="Kopyalanacak metin"
          ref={(el) => {
            if (el) {
              el.focus();
              el.select();
            }
          }}
          value={content.map((p) => p.text).join("\n\n")}
        />
      )}
    </section>
  );
}
