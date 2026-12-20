import { useEffect, useRef, useState } from "react";
import type { Material } from "../lib/materials";
import type { Generation } from "../lib/generation";
import { generateMaterial } from "../lib/queue";
import { isDesktopServer } from "../lib/session";

export function GenerationPanel({
  material,
  busy,
  apply,
}: {
  material: Material;
  busy: boolean;
  apply: (content: Generation, rev: number) => Promise<boolean>;
}) {
  const [confirmed, setConfirmed] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] =
    useState<Awaited<ReturnType<typeof generateMaterial>>>();
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  if (!isDesktopServer())
    return (
      <p>
        Üretim kuyruğunu öğretmen bilgisayarında açın. Telefon bağlantısında
        üretim kullanılamıyor.
      </p>
    );

  async function start() {
    if (active.current || !confirmed) return;
    setError("");
    const controller = new AbortController();
    active.current = controller;
    const timeout = setTimeout(
      () =>
        controller.abort(
          new DOMException("Üretim zaman aşımına uğradı.", "TimeoutError"),
        ),
      120000,
    );
    try {
      const data = await generateMaterial(
        material,
        controller.signal,
        setStatus,
      );
      controller.signal.throwIfAborted();
      setResult(data);
    } catch (e) {
      const reason =
        e instanceof Error ? e : new Error("Üretim tamamlanamadı.");
      setError(
        (reason.name === "AbortError"
          ? "Üretim iptal edildi."
          : reason instanceof TypeError
            ? "Yerel üretim servisine ulaşılamadı."
            : reason.message) + " Mevcut materyal korunuyor.",
      );
    } finally {
      clearTimeout(timeout);
      setStatus("");
      active.current = null;
    }
  }
  return (
    <fieldset disabled={busy}>
      {result ? (
        <>
          <h3>Revizyon {result.rev}</h3>
          {result.content.variants.map((v) => (
            <div key={v.id}>
              <strong>{v.label}</strong>
              <ol>
                {v.items.map((q) => (
                  <li key={q.id}>{q.prompt}</li>
                ))}
              </ol>
            </div>
          ))}
          {result.content.findings.map((f, i) => (
            <p key={i}>{f.message}</p>
          ))}
          <p>
            Uyguladığınızda mevcut sorular ve düzenlemeler değişir. Yeni taslak
            için tekrar öğretmen onayı gerekir.
          </p>
          <div className="mlFooter">
            <button
              className="primary"
              onClick={async () => {
                if (!(await apply(result.content, result.rev)))
                  setError(
                    "Revizyon kaydedilemedi. Güncel materyali kontrol edin.",
                  );
              }}
            >
              Materyale uygula
            </button>
          </div>
        </>
      ) : (
        <>
          <p>
            Kaynak metni ve ders ayarları yerel sunucuda yeni bir proje olarak
            saklanır. İçerik üretim ve denetim için Groq, Gemini ve etkinse OpenRouter’a gönderilir.
            Kişisel veri eklemeyin. Soruları kullanmadan önce inceleyin.
          </p>
          <label className="mlTick">
            <input
              type="checkbox"
              disabled={!!status}
              checked={confirmed}
              onChange={(e) => setConfirmed(e.target.checked)}
            />
            Kaynak metni kontrol ettim ve üretim için onaylıyorum.
          </label>
          {status && <p role="status">{status}</p>}
          <div className="mlFooter">
            {status ? (
              <button onClick={() => active.current?.abort()}>
                Üretimi iptal et
              </button>
            ) : (
              <button
                className="primary"
                disabled={!confirmed}
                onClick={() => void start()}
              >
                Üretimi başlat
              </button>
            )}
          </div>
        </>
      )}
      {error && <div role="alert">{error}</div>}
    </fieldset>
  );
}
