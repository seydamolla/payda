import { useEffect, useRef, useState } from "react";
import {
  createMaterial,
  getMaterial,
  waterSource,
  type Material,
} from "../lib/materials";

export type Screen = "ders-ayarlari" | "karsilastirma" | "tahta";
export type Studio =
  | { screen: "materyallerim"; material: null }
  | { screen: Screen; material: Material };
export const library = { screen: "materyallerim", material: null } as const;

function address(entry: Studio | null) {
  const url = new URL(location.href);
  url.searchParams.delete("ekran");
  url.searchParams.delete("materyal");
  // The extracted source is still an unsaved, possibly masked draft.
  // Never serialize it into the address or browser history.
  if (
    entry &&
    (!entry.material ||
      entry.material.revision ||
      entry.material.origin === "example")
  ) {
    url.searchParams.set("ekran", entry.screen);
    if (entry.material?.revision)
      url.searchParams.set("materyal", entry.material.id);
  }
  return url;
}

export function useStudio() {
  const [studio, setStudio] = useState<Studio | null>(null);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const request = useRef(0);

  function navigate(next: Studio | null, push = false, scroll = true) {
    ++request.current;
    const url = address(next);
    if (push) history.pushState(null, "", url);
    else if (url.href !== location.href) history.replaceState(null, "", url);
    setMessage("");
    setLoading(false);
    setStudio(next);
    if (scroll) window.scrollTo(0, 0);
  }

  async function visit(screen: Screen, id: string | null, push = true) {
    const key = ++request.current;
    setLoading(true);
    try {
      // Always read the latest saved revision, including its teacher approval.
      const material =
        id === null ? createMaterial(waterSource) : await getMaterial(id);
      if (key !== request.current) return;
      if (!material) throw new Error();
      navigate({ screen, material }, push);
    } catch {
      if (key !== request.current) return;
      navigate(null);
      setMessage(
        "Bu materyal bu tarayıcıda açılamadı. Materyallerim’den kayıt seçin veya örnek dersi deneyin.",
      );
    }
  }

  useEffect(() => {
    function restore() {
      const query = new URLSearchParams(location.search);
      const screen = query.get("ekran");
      if (
        screen === "ders-ayarlari" ||
        screen === "karsilastirma" ||
        screen === "tahta"
      )
        void visit(screen, query.get("materyal"), false);
      else navigate(screen === "materyallerim" ? library : null, false, false);
    }
    restore();
    window.addEventListener("popstate", restore);
    return () => {
      ++request.current;
      window.removeEventListener("popstate", restore);
    };
  }, []);
  return { studio, navigate, visit, loading, message };
}
