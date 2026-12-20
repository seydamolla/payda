"use client";

import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Camera,
  ChevronRight,
  CircleHelp,
  ClipboardList,
  FileUp,
  House,
  NotebookPen,
  Layers,
  Presentation,
  Search,
  UsersRound,
  X,
  ShieldCheck,
  GraduationCap,
} from "lucide-react";
import { Scenery, useMotion } from "./Scenery";
import { Orbit } from "./Orbit";
import { sessionHeaders } from "../lib/session";
import { Mark } from "./Art";
import "../styles/student.css";

type Topic = { topic: string; grades: number[]; goal: string };
type Course = { subject: string; topics: Topic[] };
const artwork = [
  "Matematik",
  "Türkçe",
  "Fen Bilimleri",
  "Sosyal Bilgiler",
  "İngilizce",
];
const resources = [
  {
    icon: FileUp,
    mode: "dosya",
    title: "Dosya yükle",
    hint: "PDF, görsel veya TXT",
  },
  {
    icon: Camera,
    mode: "kamera",
    title: "Fotoğraf çek",
    hint: "Kitap veya defter sayfası",
  },
  {
    icon: NotebookPen,
    mode: "metin",
    title: "Metin gir",
    hint: "Notlarını yaz veya yapıştır",
  },
];
function topicLink(subject: string, topic: string, grade: string) {
  return (
    "/atolye/?" +
    new URLSearchParams({
      mod: "konu",
      ders: subject,
      konu: topic,
      sinif: grade,
    })
  );
}
function norm(value: string) {
  return value
    .toLocaleLowerCase("tr")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replaceAll("ı", "i");
}
function isCatalog(data: unknown): data is Course[] {
  return (
    Array.isArray(data) &&
    data.length > 0 &&
    data.every(
      (c) =>
        typeof c?.subject === "string" &&
        Array.isArray(c.topics) &&
        c.topics.every(
          (t: Topic) =>
            typeof t?.topic === "string" &&
            Array.isArray(t.grades) &&
            t.grades.every(Number.isInteger),
        ),
    )
  );
}
export function StudentHome() {
  const motion = useMotion();
  const [courses, setCourses] = useState<Course[]>([]);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [panel, setPanel] = useState<"topics" | "help" | "tasks">("topics");
  const [subject, setSubject] = useState("");
  const [query, setQuery] = useState("");
  const [grade, setGrade] = useState("");
  const modal = useRef<HTMLDialogElement>(null);
  const [completed, setCompleted] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timer = setTimeout(() => controller.abort(), 8000);
    async function load() {
      try {
        const response = await fetch("/api/v1/learn/topics", {
          signal: controller.signal,
          headers: sessionHeaders(),
          redirect: "error",
          cache: "no-store",
          mode: "same-origin",
        });
        // Older paired listeners serve the workshop assets but lack the catalog API.
        const catalog =
          response.status === 404 && sessionHeaders()["X-Payda-Session"]
            ? await fetch("/atolye/topics.json", {
                signal: controller.signal,
                mode: "same-origin",
              })
            : response;
        if (!catalog.ok) throw Error();
        const data = await catalog.json();
        if (!isCatalog(data?.subjects)) throw Error();
        if (active) setCourses(data.subjects);
      } catch {
        if (active) setFailed(true);
      } finally {
        clearTimeout(timer);
      }
    }
    void load();
    return () => {
      active = false;
      controller.abort();
      clearTimeout(timer);
    };
  }, [attempt]);

  function show(target: typeof panel, selected = "") {
    setSubject(selected);
    setPanel(target);
    setQuery("");
    if (target === "tasks") {
      try {
        setCompleted(Boolean(sessionStorage.getItem("payda:completed")));
      } catch {
        setCompleted(false);
      }
    }
    modal.current?.showModal();
    modal.current?.scrollTo(0, 0);
    requestAnimationFrame(() => {
      modal.current?.querySelector(".catalog")?.scrollTo(0, 0);
      if (
        target === "topics" &&
        !selected &&
        window.matchMedia("(pointer:fine)").matches
      )
        modal.current?.querySelector("input")?.focus({ preventScroll: true });
    });
  }
  const matches = courses.flatMap((c) =>
    c.subject !== subject && subject
      ? []
      : c.topics
          .filter(
            (t) =>
              (!grade || t.grades.includes(Number(grade))) &&
              norm(c.subject + " " + t.topic).includes(norm(query.trim())),
          )
          .map((t) => ({ ...t, subject: c.subject })),
  );
  const loadNotice = failed ? (
    <div role="alert">
      Dersler yüklenemedi. Bağlantını kontrol et.
      <button
        onClick={() => {
          setFailed(false);
          setAttempt(attempt + 1);
        }}
      >
        Tekrar dene
      </button>
    </div>
  ) : !courses.length ? (
    <p role="status">Dersler yükleniyor…</p>
  ) : null;

  return (
    <div className="student" data-paused={motion.paused}>
      <header>
        <div className="campus topbar">
          <a href="/" className="brand" aria-label="Payda ana sayfa">
            <Mark />
            Payda
          </a>
          <nav aria-label="Ana menü">
            <a aria-current="page" href="/">
              <House />
              Ana sayfa
            </a>
            <button onClick={() => show("topics")}>
              <BookOpen />
              Dersler
            </button>
            <button onClick={() => show("tasks")}>
              <ClipboardList />
              Görevlerim
            </button>
          </nav>
          <div className="switcher">
            <button
              title="Yardım"
              aria-label="Yardım"
              onClick={() => show("help")}
            >
              <CircleHelp />
            </button>
            <a href="/?alan=ogretmen">
              <Presentation />
              Öğretmen alanı
              <ArrowUpRight />
            </a>
          </div>
        </div>
      </header>
      <main className="campus">
        <section className="welcome">
          <div className="salute">
            <h1>
              Bugün ne <em>çalışalım?</em>
            </h1>
            <p>Kendi hızında çalış ya da sınıf etkinliğine katıl.</p>
            <div className="starts">
              <a className="primary" href="/atolye/">
                Çalışma atölyesi
                <ArrowRight />
              </a>
              <a href="/atolye/?mod=katil">
                <UsersRound />
                Sınıfa katıl
              </a>
            </div>
          </div>
          <Scenery motion={motion} />
        </section>
        <section aria-labelledby="courses">
          <div className="lineTitle">
            <h2 id="courses">Dersler</h2>
            <button onClick={() => show("topics")}>
              <Search /> Konu ara
            </button>
          </div>
          {loadNotice || (
            <div className="courses">
              <Orbit
                label="Ders kartları"
                paused={motion.paused}
                reduced={motion.reduced}
              >
                {courses.map((c) => (
                  <button
                    key={c.subject}
                    onClick={() => show("topics", c.subject)}
                    data-art={artwork.indexOf(c.subject)}
                  >
                    <span className="subjectArt" aria-hidden="true" />
                    <span className="subjectName">{c.subject}</span>
                    <span className="topicCount">
                      <BookOpen />
                      {c.topics.length} konu
                    </span>
                    <span className="openCourse">
                      <ArrowUpRight />
                    </span>
                  </button>
                ))}
              </Orbit>
            </div>
          )}
        </section>
        <section aria-labelledby="resources">
          <div className="lineTitle">
            <h2 id="resources">Kendi kaynağınla çalış</h2>
          </div>
          <div className="resources">
            {resources.map(({ icon: Icon, title, hint, mode }) => (
              <a key={mode} href={"/atolye/?mod=" + mode}>
                <span>
                  <Icon />
                </span>
                <div>
                  <strong>{title}</strong>
                  <small>{hint}</small>
                </div>
                <ChevronRight />
              </a>
            ))}
          </div>
        </section>
      </main>
      <footer className="campus">
        <ShieldCheck />
        Yerel demo · Gerçek öğrenci bilgisi girme.
      </footer>
      <dialog
        ref={modal}
        aria-labelledby="panelTitle"
        onClick={(e) => {
          if (e.target === modal.current) modal.current.close();
        }}
      >
        <div className="panelBody" key={panel}>
          <div className="panelTop">
            <span aria-hidden="true" className="panelGlyph">
              {panel === "topics" ? (
                <Layers />
              ) : panel === "tasks" ? (
                <ClipboardList />
              ) : (
                <CircleHelp />
              )}
            </span>
            <h2 id="panelTitle">
              {panel === "help"
                ? "Payda nasıl kullanılır?"
                : panel === "tasks"
                  ? "Görevlerim"
                  : subject || "Konu seç"}
            </h2>
            <button
              className="icon"
              aria-label="Kapat"
              onClick={() => modal.current?.close()}
            >
              <X />
            </button>
          </div>
          {panel === "help" ? (
            <>
              <h3>
                <BookOpen />
                Bireysel çalışma
              </h3>
              <p>
                Dersini ve konunu seç. İstersen kendi notlarını da ekle. Yapay
                zekâ sana sorular hazırlasın. Yanıtından sonra ipuçlarını
                inceleyebilirsin.
              </p>
              <h3>
                <UsersRound />
                Sınıf etkinliği
              </h3>
              <p>
                “Sınıfa katıl” düğmesine basıp öğretmeninin verdiği 8 karakterli
                kodu gir. Sınıf çalışmasını bitirince bu sekmeden görevlerine
                ulaşabilirsin.
              </p>
              <h3>
                <Presentation />
                Öğretmen alanı
              </h3>
              <p>
                Kaynak ekleyin, etkinlik hazırlayın ve soruları kontrol edin.
                Sınıf kodunu paylaşın. Rapora dönebilmek için bu sekmeyi açık
                tutun.
              </p>
              <p>
                Yeni soru üretmek için bilgisayarda yerel bir yapay zekâ modeli
                çalışmalıdır. Lütfen kişisel bilgi kullanmayın.
              </p>
            </>
          ) : panel === "tasks" ? (
            <>
              <div className="taskPicture">
                <campus-picture scene="notebook" aria-hidden="true" />
              </div>
              <h3>
                <GraduationCap />
                {completed
                  ? "Son sınıf çalışman"
                  : "Henüz tamamlanmış bir sınıf çalışman yok."}
              </h3>
              <p>
                {completed
                  ? "Öğretmeninin son çalışmana eklediği görevleri kontrol edebilirsin."
                  : "Öğretmeninin verdiği kodla sınıfa katıl. Çalışmayı bitirdiğinde ek görevlerine bu sekmeden ulaşabilirsin."}
              </p>
              <a
                className="button primary"
                href={completed ? "/atolye/?mod=gorev" : "/atolye/?mod=katil"}
              >
                {completed ? "Görevleri kontrol et" : "Sınıfa katıl"}
                <ArrowRight />
              </a>
              <a className="button taskWorkshop" href="/atolye/">
                <BookOpen />
                Çalışma atölyesi
              </a>
            </>
          ) : (
            <>
              <div className="filters">
                <label>
                  <Search />
                  <input
                    type="search"
                    placeholder="Konu ara"
                    aria-label="Konu ara"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                  />
                </label>
                <select
                  aria-label="Ders"
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                >
                  <option value="">Tüm dersler</option>
                  {courses.map((c) => (
                    <option key={c.subject}>{c.subject}</option>
                  ))}
                </select>
                <select
                  aria-label="Sınıf"
                  value={grade}
                  onChange={(e) => setGrade(e.target.value)}
                >
                  <option value="">Tüm sınıflar</option>
                  {Array.from({ length: 12 }, (_, i) => (
                    <option key={i} value={i + 1}>
                      {i + 1}. sınıf
                    </option>
                  ))}
                </select>
              </div>
              {loadNotice || (
                <div
                  className="catalog"
                  key={subject + ":" + grade + ":" + query}
                >
                  {!matches.length && (
                    <p role="status">
                      Bu seçimle eşleşen konu yok. Başka bir konu ara veya kendi
                      konunu yaz.
                    </p>
                  )}
                  {matches.map((t) => (
                    <a
                      key={t.subject + t.topic}
                      href={topicLink(t.subject, t.topic, grade)}
                    >
                      <span
                        className="subjectArt"
                        aria-hidden="true"
                        data-art={artwork.indexOf(t.subject)}
                      />
                      <div>
                        <small>
                          {t.subject} · {t.grades.join(", ")}. sınıf
                        </small>
                        <strong>{t.topic}</strong>
                      </div>
                      <ChevronRight />
                    </a>
                  ))}
                </div>
              )}
              <a className="customTopic" href={topicLink(subject, "", grade)}>
                <NotebookPen />
                Kendi konunu yaz
                <ArrowRight />
              </a>
            </>
          )}
        </div>
      </dialog>
    </div>
  );
}
