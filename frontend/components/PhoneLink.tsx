import { useEffect, useRef, useState } from "react";
import { Smartphone, X, Unplug, QrCode } from "lucide-react";
import { isDesktopServer } from "../lib/session";

type LinkInfo = {
  image?: string;
  address?: string;
  expires?: number;
  tls?: boolean;
  study?: boolean;
  supports_study?: boolean;
};
export function PhoneLink() {
  const dialog = useRef<HTMLDialogElement>(null);
  const [local, setLocal] = useState(false);
  const [info, setInfo] = useState<LinkInfo>({});
  const [error, setError] = useState("");
  const [study, setStudy] = useState(false);
  const [pending, setPending] = useState(false);
  useEffect(() => setLocal(isDesktopServer()), []);
  useEffect(() => {
    if (!info.expires) return;
    const t = setTimeout(
      () => setInfo({ tls: info.tls, supports_study: info.supports_study }),
      Math.max(0, info.expires * 1000 - Date.now()),
    );
    return () => clearTimeout(t);
  }, [info]);
  async function control(action: "status" | "start" | "start-study" | "stop") {
    setPending(true);
    setError("");
    try {
      const res = await fetch("/api/phone/" + action, {
        method: "POST",
        headers: { "X-Payda-Control": "desktop" },
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(10000),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(
          res.status === 503
            ? data.detail
            : "PAYDA’yı bilgisayardan yeniden başlatın.",
        );
        return;
      }
      setInfo(data);
    } catch {
      setError(
        "Yerel servise ulaşılamadı. PAYDA’yı bilgisayardan yeniden başlatın.",
      );
    } finally {
      setPending(false);
    }
  }
  if (!local) return null;
  return (
    <>
      <button
        className="phoneLink"
        aria-label="Telefonda aç"
        onClick={() => {
          dialog.current?.showModal();
          void control("status");
        }}
      >
        <Smartphone />
        <span>{info.image ? "Telefon bağlantısı" : "Telefonda aç"}</span>
      </button>
      <dialog ref={dialog} aria-labelledby="phoneTitle">
        <div className="flex items-center justify-between">
          <h2 id="phoneTitle">Telefonda aç</h2>
          <button
            aria-label="Pencereyi kapat"
            className="icon"
            onClick={() => dialog.current?.close()}
          >
            <X />
          </button>
        </div>
        {info.image && info.expires ? (
          <>
            <p>
              Bilgisayarla aynı Wi-Fi ağına bağlanın. Android veya iPhone
              kameranızla kodu okutun ve bağlantıyı tarayıcıda açın.
            </p>
            <p>
              {info.study
                ? "Bireysel soru üretimi açık."
                : "Sınıfa katılım ve ders kataloğu açık."}{" "}
              Sınıf yönetimi bilgisayarda kalır.
            </p>
            <img
              alt="PAYDA telefon bağlantısı için QR kodu"
              src={"data:image/png;base64," + info.image}
            />
            <p>
              Bağlantı{" "}
              {new Date(info.expires * 1000).toLocaleTimeString("tr-TR", {
                hour: "2-digit",
                minute: "2-digit",
              })}{" "}
              saatinde kapanır. Kodu paylaşmayın.
            </p>
            <button
              className="primary"
              disabled={pending}
              onClick={() => control("stop")}
            >
              <Unplug />
              Bağlantıyı kapat
            </button>
          </>
        ) : (
          <>
            <p>
              Telefonunuz ve bilgisayarınız aynı özel Wi-Fi ağında olmalı. QR
              kodu oluşturduğunuzda PAYDA bu ağda 30 dakika erişime açılır.
            </p>
            <p>
              Taslaklar her cihazda ayrı kalır. Metni çıkarmak için belge
              bilgisayarınıza gönderilir.
            </p>
            {!info.tls && (
              <small>
                Bu bağlantı şifrelenmez. Yalnızca güvendiğiniz özel ağda,
                kişisel veri içermeyen deneme belgeleriyle kullanın.
              </small>
            )}
            {info.supports_study && (
              <label className="mlTick">
                <input
                  type="checkbox"
                  checked={study}
                  disabled={pending}
                  onChange={(e) => setStudy(e.target.checked)}
                />
                Bu kodla bağlananların bilgisayarda bireysel soru üretmesine
                izin ver
              </label>
            )}
            <button
              className="primary"
              disabled={pending || !!error}
              onClick={() =>
                control(study && info.supports_study ? "start-study" : "start")
              }
            >
              <QrCode />
              {pending ? "Kontrol ediliyor…" : "QR kodu oluştur"}
            </button>
          </>
        )}
        {error && <p role="alert">{error}</p>}
      </dialog>
    </>
  );
}

export function NetworkNotice() {
  const [remote, setRemote] = useState(false);
  useEffect(() => setRemote(!isDesktopServer() && !window.isSecureContext), []);
  return remote ? (
    <p className="offline">
      Şifresiz bağlantı. Yalnızca kişisel bilgi içermeyen örnekler kullanın.
    </p>
  ) : null;
}
