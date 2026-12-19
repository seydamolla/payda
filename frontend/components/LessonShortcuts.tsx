import { useEffect, useState } from "react";
import { Columns2, LibraryBig, MonitorPlay, Settings2 } from "lucide-react";
import { listMaterials, waterSource } from "../lib/materials";
import type { Screen } from "../hooks/useStudio";

type Option = { id: string; title: string; approvedAt?: number };

export function LessonShortcuts({
  busy,
  visit,
  openLibrary,
}: {
  busy: boolean;
  visit: (screen: Screen, id: string | null) => void;
  openLibrary: () => void;
}) {
  const [options, setOptions] = useState<Option[]>();
  const [choice, setChoice] = useState<string>();
  const [error, setError] = useState(false);
  useEffect(() => {
    let active = true;
    listMaterials()
      .then((list) => {
        if (active)
          setOptions(
            list.map(({ id, title, approvedAt }) => ({
              id,
              title,
              approvedAt,
            })),
          );
      })
      .catch(() => {
        if (active) {
          setOptions([]);
          setError(true);
        }
      });
    return () => {
      active = false;
    };
  }, []);
  const id = choice ?? options?.[0]?.id ?? "";
  const disabled = busy || !options;
  return (
    <>
      <nav aria-label="Ders araçları" className="lessonShortcuts">
        <div className="lessonChoice">
          {options?.length ? (
            <select
              aria-label="Materyal seç"
              value={id}
              onChange={(e) => setChoice(e.target.value)}
              disabled={disabled}
            >
              {options.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.approvedAt ? "Onaylı" : "Taslak"} · {m.title}
                </option>
              ))}
              <option value="">Örnek · {waterSource.title}</option>
            </select>
          ) : (
            <span>
              {options
                ? "Örnek · " + waterSource.title
                : "Materyaller yükleniyor…"}
            </span>
          )}
        </div>
        <button
          disabled={disabled}
          onClick={() => visit("ders-ayarlari", id || null)}
        >
          <Settings2 />
          Ders ayarları
        </button>
        <button
          disabled={disabled}
          onClick={() => visit("karsilastirma", id || null)}
        >
          <Columns2 />
          Karşılaştırma
        </button>
        <button disabled={disabled} onClick={() => visit("tahta", id || null)}>
          <MonitorPlay />
          Mobil tahta
        </button>
        <button className="libraryLink" disabled={busy} onClick={openLibrary}>
          <LibraryBig />
          Materyallerim
        </button>
      </nav>
      {error && (
        <p role="alert">
          Kayıtlı dersler okunamadı. Örnek dersle devam edebilirsiniz.
        </p>
      )}
    </>
  );
}
