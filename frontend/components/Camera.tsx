"use client";
import { useEffect, useRef, useState, useCallback } from "react";
import { Camera as Lens, ImagePlus, SwitchCamera, X } from "lucide-react";

export function Camera({ onFile }: { onFile: (f: File) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const request = useRef(0);
  const [active, setActive] = useState(false),
    [waiting, setWaiting] = useState(false);
  const [front, setFront] = useState(false),
    [live, setLive] = useState(false);
  const [mobile, setMobile] = useState(false),
    [error, setError] = useState("");
  const stop = useCallback(() => {
    request.current++;
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    if (video.current) video.current.srcObject = null;
    setActive(false);
    setWaiting(false);
  }, []);
  useEffect(() => {
    setLive(!!navigator.mediaDevices?.getUserMedia && window.isSecureContext);
    setMobile(
      navigator.maxTouchPoints > 0 || matchMedia("(pointer:coarse)").matches,
    );
    const pause = () => {
      if (document.hidden) stop();
    };
    window.addEventListener("pagehide", stop);
    document.addEventListener("visibilitychange", pause);
    return () => {
      window.removeEventListener("pagehide", stop);
      document.removeEventListener("visibilitychange", pause);
      stop();
    };
  }, [stop]);
  async function start(selfie = false) {
    stop();
    setError("");
    setWaiting(true);
    const id = request.current;
    try {
      const media = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: selfie ? "user" : "environment" },
          width: { ideal: 2400 },
        },
        audio: false,
      });
      const v = video.current;
      if (id !== request.current || !v || document.hidden) {
        media.getTracks().forEach((t) => t.stop());
        return;
      }
      stream.current = media;
      const track = media.getVideoTracks()[0];
      track.onended = () => {
        if (id === request.current) {
          stop();
          setError("Kamera durdu. Tekrar açabilirsiniz.");
        }
      };
      v.srcObject = media;
      await v.play();
      if (id !== request.current) return;
      setFront(
        (track.getSettings().facingMode ??
          (selfie ? "user" : "environment")) === "user",
      );
      setActive(true);
      setWaiting(false);
    } catch (err) {
      if (id !== request.current) return;
      stop();
      setError(
        err instanceof DOMException && err.name === "NotAllowedError"
          ? "Kamera izni verilmedi. Tarayıcı izinlerini kontrol edin veya bir fotoğraf seçin."
          : "Kamera açılamadı. Kamerayı kullanan diğer uygulamaları kapatın veya bir fotoğraf seçin.",
      );
    }
  }
  function shoot() {
    const v = video.current;
    if (!v?.videoWidth || !v.videoHeight || waiting) return;
    const id = request.current;
    const c = document.createElement("canvas");
    const scale = Math.min(1, 3200 / Math.max(v.videoWidth, v.videoHeight));
    c.width = Math.round(scale * v.videoWidth);
    c.height = Math.round(scale * v.videoHeight);
    const ctx = c.getContext("2d");
    if (!ctx) {
      setError("Fotoğraf işlenemedi. Tekrar deneyin.");
      return;
    }
    ctx.drawImage(v, 0, 0, c.width, c.height);
    setWaiting(true);
    c.toBlob(
      (b) => {
        if (request.current !== id) return;
        setWaiting(false);
        if (!b) {
          setError("Fotoğraf işlenemedi. Tekrar deneyin.");
          return;
        }
        stop();
        onFile(new File([b], "Ders-fotografi.jpg", { type: "image/jpeg" }));
      },
      "image/jpeg",
      0.92,
    );
  }
  function picker(capture: boolean) {
    return (
      <label className={"button" + (capture && !live ? " primary" : "")}>
        {capture ? <Lens /> : <ImagePlus />}
        {capture ? "Telefon kamerası" : "Fotoğraf seç"}
        <input
          type="file"
          className="sr-only"
          accept="image/*"
          capture={capture ? "environment" : undefined}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) {
              stop();
              onFile(f);
            }
            e.target.value = "";
          }}
        />
      </label>
    );
  }
  return (
    <div className={"camera" + (active ? " streaming" : "")}>
      <video
        hidden={!active}
        ref={video}
        playsInline
        muted
        aria-label="Kamera önizlemesi"
        style={{ transform: front ? "scaleX(-1)" : undefined }}
      />
      {!active && (
        <>
          <Lens size={38} />
          <h2>Ders sayfasını çekin</h2>
          <p>Sayfayı kadraja sığdırın ve gölge düşmediğinden emin olun.</p>
        </>
      )}
      {error && <p role="alert">{error}</p>}
      <div className="flex flex-wrap justify-center gap-2">
        {(active || waiting) && (
          <button onClick={stop}>
            <X />
            Kapat
          </button>
        )}
        {active ? (
          <>
            <button
              disabled={waiting}
              aria-label="Kamerayı değiştir"
              title="Kamerayı değiştir"
              onClick={() => start(!front)}
            >
              <SwitchCamera />
            </button>
            <button className="primary" disabled={waiting} onClick={shoot}>
              <Lens />
              Fotoğraf çek
            </button>
          </>
        ) : (
          <>
            {live && (
              <button
                className="primary"
                disabled={waiting}
                onClick={() => start()}
              >
                <Lens />
                {waiting ? "İzin bekleniyor…" : "Kamerayı aç"}
              </button>
            )}
            {mobile && picker(true)}
            {picker(false)}
          </>
        )}
      </div>
      {!live && mobile && (
        <small>Çekimden sonra fotoğrafı onaylayıp buraya dönün.</small>
      )}
    </div>
  );
}
