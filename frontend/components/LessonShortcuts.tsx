import { useEffect, useState } from "react";
import { ArrowUpRight, BookMarked, RotateCw } from "lucide-react";
import { Orbit } from "./Orbit";
import { waterSource } from "../lib/materials";
import type { Screen } from "../hooks/useStudio";

type Option = { id: string; title: string; approvedAt?: number };

export function LessonShortcuts({
  busy,
  options,
  paused,
  reduced,
  visit,
  openLibrary,
}: {
  busy: boolean;
  options?: Option[];
  paused: boolean;
  reduced: boolean;
  visit: (screen: Screen, id: string | null) => void;
  openLibrary: () => void;
}) {
  const [choice, setChoice] = useState<string>();
  const [auto, setAuto] = useState(false);
  useEffect(() => {
    try {
      setAuto(localStorage.getItem("payda:teacher-auto") === "1");
    } catch {}
  }, []);
  const id =
    choice === "" || options?.some((m) => m.id === choice)
      ? choice
      : (options?.[0]?.id ?? "");
  const disabled = busy || !options;
  return (
    <>
      <nav aria-label="Ders araçları" className="studioTools" id="tools">
        <div className="studioTop">
          <h2>Ders araçları</h2>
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
                <BookMarked />
                {options
                  ? "Örnek · " + waterSource.title
                  : "Materyaller yükleniyor…"}
              </span>
            )}
          </div>
        </div>
        <Orbit
          label="Öğretmen araçları"
          paused={paused}
          reduced={reduced}
          autoplay={auto}
          controls={
            !reduced && (
              <button
                className="autoOrbit"
                aria-pressed={auto}
                disabled={paused}
                title={paused ? "Önce hareketi başlat" : "Otomatik dönüş"}
                onClick={() => {
                  setAuto(!auto);
                  try {
                    localStorage.setItem(
                      "payda:teacher-auto",
                      auto ? "0" : "1",
                    );
                  } catch {}
                }}
              >
                <RotateCw />
                Otomatik dönüş
                <i />
              </button>
            )
          }
        >
          {[
            {
              name: "Ders ayarları",
              art: "setup",
              desc: "Dersi planla",
              open: () => visit("ders-ayarlari", id || null),
            },
            {
              name: "Karşılaştırma",
              art: "compare",
              desc: "İçerikleri incele",
              open: () => visit("karsilastirma", id || null),
            },
            {
              name: "Mobil tahta",
              art: "chalk",
              desc: "Tahtada göster",
              open: () => visit("tahta", id || null),
            },
            {
              name: "Materyallerim",
              art: "folder",
              desc: "Kayıtlarını aç",
              open: openLibrary,
            },
          ].map(({ name, art, open, desc }) => (
            <button
              type="button"
              key={art}
              data-tool={art}
              aria-label={name}
              aria-description={desc}
              disabled={art === "folder" ? busy : disabled}
              onClick={open}
            >
              <span className="orbitArt" aria-hidden="true">
                <i />
                <i />
                <i />
                {art === "chalk" && (
                  <svg viewBox="0 0 84 44" className="chalkDrawing">
                    <path
                      d="M9 35H73L48 6V31H26L44 11M16 37Q20 43 30 40T48 40T68 39"
                      stroke="currentColor"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth="3"
                      pathLength="1"
                    />
                  </svg>
                )}
              </span>
              <span className="subjectName">{name}</span>
              <small className="toolDesc">{desc}</small>
              <span className="openCourse">
                <ArrowUpRight />
              </span>
            </button>
          ))}
        </Orbit>
      </nav>
    </>
  );
}
