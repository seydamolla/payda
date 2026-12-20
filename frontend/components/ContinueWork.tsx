import { useEffect, useState } from "react";
import {
  Settings2,
  Star,
  ArrowRight,
  BookOpen,
  History,
  NotebookPen,
} from "lucide-react";
import type { Screen } from "../hooks/useStudio";
import { listMaterials, type Material } from "../lib/materials";
import { SampleArt } from "./Art";

// Keep preferences separate from revisioned, teacher-approved lesson content.
const lastKey = "payda:last-settings";
const favoriteKey = (id: string) => "payda:favorite:" + id;
export function forgetMaterial(id: string) {
  try {
    localStorage.removeItem(favoriteKey(id));
    if (localStorage.getItem(lastKey) === id) localStorage.removeItem(lastKey);
  } catch {}
}
export function rememberSettings(id: string) {
  try {
    localStorage.setItem(lastKey, id);
  } catch {}
}
export function StarButton({
  item,
  onChange,
}: {
  item: Material;
  onChange?: () => void;
}) {
  const key = favoriteKey(item.id);
  const [on, setOn] = useState(() => {
    try {
      return !!localStorage.getItem(key);
    } catch {
      return false;
    }
  });
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    function sync(e: StorageEvent) {
      if (e.key === key) setOn(!!e.newValue);
    }
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, [key]);
  const title = on ? "Favorilerden çıkar" : "Favorilere ekle";
  return (
    <>
      <button
        className="icon starLesson"
        title={title}
        aria-pressed={on}
        aria-label={title + " · " + item.title}
        onClick={() => {
          try {
            if (on) localStorage.removeItem(key);
            else localStorage.setItem(key, "1");
            setOn(!on);
            setFailed(false);
            onChange?.();
          } catch {
            setFailed(true);
          }
        }}
      >
        <Star />
      </button>
      {failed && <small role="alert">Favori kaydedilemedi.</small>}
    </>
  );
}
export function useTeacherLibrary(home: boolean) {
  const [items, setItems] = useState<Material[]>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!home) return;
    let request = 0;
    function refresh() {
      const key = ++request;
      listMaterials()
        .then((list) => {
          if (key === request) {
            setItems(list);
            setFailed(false);
          }
        })
        .catch(() => {
          if (key === request) {
            setItems([]);
            setFailed(true);
          }
        });
    }
    refresh();
    window.addEventListener("focus", refresh);
    return () => {
      ++request;
      window.removeEventListener("focus", refresh);
      setItems(undefined);
    };
  }, [home]);
  return { items, failed };
}
export function ContinueWork({
  items,
  phone,
  busy,
  visit,
  hasDrafts,
  failed,
}: {
  items?: Material[];
  phone: boolean;
  busy: boolean;
  visit: (screen: Screen, id: string | null) => void;
  hasDrafts: boolean;
  failed: boolean;
}) {
  const [view, setView] = useState("recent");
  const [, refresh] = useState(0);
  const redraw = () => refresh((v) => v + 1);
  useEffect(() => {
    window.addEventListener("storage", redraw);
    return () => window.removeEventListener("storage", redraw);
  }, []);
  let last: Material | undefined,
    pending = false;
  let favorites: Material[] = [];
  try {
    const id = localStorage.getItem(lastKey);
    last = items?.find((m) => m.id === id);
    favorites =
      items?.filter((m) => localStorage.getItem(favoriteKey(m.id))) ?? [];
  } catch {}
  try {
    const input = JSON.parse(
      sessionStorage.getItem("payda:teacher-generation") || "null",
    )?.input;
    pending = !phone && !!(input?.topic || input?.source);
  } catch {}
  const list =
    view === "favorites"
      ? favorites
      : view === "unfinished"
        ? items?.filter((m) => !m.approvedAt)
        : items?.slice(0, 3);
  return (
    <section className="continueWork">
      <h2>
        <History />
        Kaldığın yerden devam et
      </h2>
      {pending && (
        <a className="resumeActivity" href="/atolye/?mod=ogretmen">
          <NotebookPen />
          Yarım kalan etkinliğe dön
          <ArrowRight />
        </a>
      )}
      {failed ? (
        <p role="alert">
          Materyaller okunamadı. Tarayıcı depolama iznini kontrol edin.
        </p>
      ) : !items ? (
        <p>Materyaller yükleniyor…</p>
      ) : items.length ? (
        <>
          <div
            className="workFilter"
            role="group"
            aria-label="Materyalleri filtrele"
          >
            {Object.entries({
              recent: "Son kullanılanlar",
              unfinished: "Taslaklar",
              favorites: "Favoriler",
            }).map(([key, text]) => (
              <button
                key={key}
                aria-pressed={view === key}
                onClick={() => setView(key)}
              >
                {text}
              </button>
            ))}
          </div>
          {list?.length ? (
            list.map((m) => (
              <div className="workRow" key={m.id}>
                <button
                  className="draft"
                  disabled={busy}
                  onClick={() => visit("karsilastirma", m.id)}
                >
                  <BookOpen />
                  <span>
                    <b>{m.title}</b>
                    <small>
                      {m.lesson.subject} · {m.lesson.grade_level}. sınıf ·{" "}
                      {m.approvedAt ? "Onaylı" : "Taslak"}
                    </small>
                  </span>
                </button>
                <button
                  className="icon"
                  disabled={busy}
                  onClick={() => visit("ders-ayarlari", m.id)}
                  aria-label={"Ders ayarlarını düzenle · " + m.title}
                >
                  <Settings2 />
                </button>
                <StarButton item={m} onChange={redraw} />
              </div>
            ))
          ) : (
            <p>
              {view === "favorites"
                ? "Bir materyali yıldızla işaretlediğinde burada görünür."
                : "Yarım kalan materyal yok."}
            </p>
          )}
          {last && (
            <button
              className="lastSettings"
              disabled={busy}
              onClick={() => visit("ders-ayarlari", last.id)}
            >
              <Settings2 />
              <span>Son ders ayarları · {last.title}</span>
              <ArrowRight />
            </button>
          )}
        </>
      ) : !hasDrafts && !pending ? (
        <button
          className="sample"
          disabled={busy}
          onClick={() => visit("ders-ayarlari", null)}
        >
          <SampleArt />
          <span>
            <small>Örnek etkinliği incele</small>
            <b>Suyun yolculuğu</b>
          </span>
          <ArrowRight />
        </button>
      ) : null}
    </section>
  );
}
