"use client";
import { useEffect, useRef, useState } from "react";
import { Camera as Lens, ImagePlus, VideoOff } from "lucide-react";

export function Camera({ onFile }: { onFile: (f: File) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const [active, setActive] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState("");
  function stop() {
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    setActive(false);
  }
  useEffect(
    () => () => {
      stream.current?.getTracks().forEach((t) => t.stop());
    },
    [],
  );
  async function start() {
    setError("");
    setWaiting(true);
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new Error();
      const media = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" }, width: { ideal: 2400 } },
        audio: false,
      });
      if (!video.current) {
        media.getTracks().forEach((t) => t.stop());
        return;
      }
      stream.current = media;
      video.current.srcObject = media;
      await video.current.play();
      setActive(true);
    } catch {
      stop();
      setError(
        "Kamera açılamadı. Kamera iznini kontrol edin veya cihazınızdan bir fotoğraf seçin.",
      );
    } finally {
      setWaiting(false);
    }
  }
  function shoot() {
    const v = video.current;
    if (!v?.videoWidth) return;
    const c = document.createElement("canvas");
    const scale = Math.min(1, 3200 / Math.max(v.videoWidth, v.videoHeight));
    c.width = Math.round(scale * v.videoWidth);
    c.height = Math.round(scale * v.videoHeight);
    c.getContext("2d")?.drawImage(v, 0, 0, c.width, c.height);
    c.toBlob(
      (b) => {
        if (video.current !== v || !stream.current) return;
        if (!b || b.size > 10 * 1024 * 1024) {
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
  return (
    <div className="camera">
      <video
        hidden={!active}
        ref={video}
        playsInline
        muted
        aria-label="Kamera önizlemesi"
      />
      {!active && (
        <>
          <Lens size={38} />
          <h2>Ders sayfasını çekin</h2>
          <p>Sayfayı düz tutun ve ışığın yeterli olduğundan emin olun.</p>
        </>
      )}
      {error && <p role="alert">{error}</p>}
      <div className="flex flex-wrap justify-center gap-2">
        {active ? (
          <>
            <button onClick={stop}>
              <VideoOff />
              Kapat
            </button>
            <button className="primary" onClick={shoot}>
              <Lens />
              Fotoğraf çek
            </button>
          </>
        ) : (
          <>
            <button className="primary" disabled={waiting} onClick={start}>
              {waiting ? "İzin bekleniyor…" : "Kamerayı aç"}
            </button>
            <label className="button">
              <ImagePlus />
              Cihazdan seç
              <input
                className="sr-only"
                type="file"
                capture="environment"
                accept="image/*"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) onFile(f);
                  e.target.value = "";
                }}
              />
            </label>
          </>
        )}
      </div>
    </div>
  );
}
