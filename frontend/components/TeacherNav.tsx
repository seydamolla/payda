import { useState, useEffect } from "react";
import {
  Home,
  BookOpen,
  Plus,
  FolderOpen,
  GraduationCap,
  ArrowLeftRight,
} from "lucide-react";
import { Mark } from "./Art";
import { PhoneLink } from "./PhoneLink";
import type { useConnectivity } from "../hooks/useConnectivity";
import type { Studio } from "../hooks/useStudio";

export type Destination = "home" | "tools" | "create" | "library";
export function TeacherNav({
  phone,
  net,
  studio,
  busy,
  go,
}: {
  phone: boolean;
  net: ReturnType<typeof useConnectivity>;
  studio: Studio | null;
  busy: boolean;
  go: (destination: Destination) => void;
}) {
  const [section, setSection] = useState<Destination>("home");
  useEffect(() => {
    if (studio) return;
    function update() {
      const passed = (id: string) =>
        (document.getElementById(id)?.getBoundingClientRect().top ?? Infinity) <
        innerHeight * 0.46;
      const bottom =
        window.scrollY + innerHeight >=
        document.documentElement.scrollHeight - 3;
      setSection(
        window.scrollY < 10
          ? "home"
          : bottom || passed("create")
            ? "create"
            : passed("tools")
              ? "tools"
              : "home",
      );
    }
    update();
    window.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    return () => {
      window.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, [studio]);
  const status =
    net.api === null
      ? "Kontrol ediliyor"
      : !net.api
        ? "Servis kapalı"
        : !net.internet
          ? "Yerel mod"
          : "Bağlı";
  const detail = [
    net.internet ? "Ağ bağlı" : "Ağ çevrimdışı",
    net.api ? "Yerel servis hazır" : status,
    net.ocr === false ? "Metin tanıma kapalı" : "",
  ]
    .filter(Boolean)
    .join(" · ");
  const active =
    studio?.screen === "materyallerim" ? "library" : studio ? "tools" : section;
  return (
    <>
      <header className="teacherBar">
        <div className="shell">
          <button
            className="brand"
            aria-label={
              studio ? "Kaynaklara dön" : "Payda öğretmen ana sayfası"
            }
            onClick={() => go("home")}
            disabled={busy}
          >
            <Mark />
            Payda <small>Öğretmen</small>
          </button>
          <nav className="teacherMenu" aria-label="Öğretmen menüsü">
            <button
              disabled={busy}
              aria-current={!studio ? "page" : undefined}
              onClick={() => go("home")}
            >
              Ana sayfa
            </button>
            <a href="/atolye/">Çalışma atölyesi</a>
            <button
              disabled={busy}
              aria-current={active === "library" ? "page" : undefined}
              onClick={() => go("library")}
            >
              Materyallerim
            </button>
          </nav>
          <div className="teacherAccount">
            <button
              onClick={net.refresh}
              className="connection"
              data-ready={Boolean(net.api && net.internet)}
              aria-label={detail + " · Yenile"}
              title={detail + " · Yenile"}
            >
              <i />
              <span>{status}</span>
            </button>
            {!phone && <PhoneLink />}
            <a
              className="button roleSwitch"
              href="/"
              aria-label="Öğrenci alanı"
              title="Öğrenci alanına geç"
            >
              <GraduationCap />
              <span>Öğrenci alanı</span>
              <ArrowLeftRight />
            </a>
          </div>
        </div>
      </header>
      <nav className="teacherDock" aria-label="Öğretmen kısayolları">
        {(
          [
            ["home", Home, "Ana sayfa"],
            ["tools", BookOpen, "Dersler"],
            ["create", Plus, "Oluştur"],
            ["library", FolderOpen, "Materyaller"],
          ] as const
        ).map(([id, Icon, title]) => (
          <button
            key={id}
            disabled={busy}
            aria-current={active === id ? "location" : undefined}
            data-dest={id}
            onClick={() => go(id)}
          >
            <Icon />
            {title}
          </button>
        ))}
      </nav>
    </>
  );
}
