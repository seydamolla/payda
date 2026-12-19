"use client";
import ReactCrop, { type PercentCrop } from "react-image-crop";
import { useState, useRef, useEffect } from "react";
import { RotateCw, Crop, Undo2, Check } from "lucide-react";

export function ImageEditor({
  file,
  onDone,
  disabled,
}: {
  file: Blob;
  onDone: (blob: Blob) => void;
  disabled: boolean;
}) {
  const [url, setUrl] = useState(""),
    [editing, setEditing] = useState(false),
    [error, setError] = useState("");
  const [crop, setCrop] = useState<PercentCrop>();
  const image = useRef<HTMLImageElement>(null);
  useEffect(() => {
    const u = URL.createObjectURL(file);
    setUrl(u);
    setEditing(false);
    setCrop(undefined);
    setError("");
    return () => URL.revokeObjectURL(u);
  }, [file]);
  async function transform(rotate: boolean) {
    const img = image.current;
    if (!img?.naturalWidth) return;
    const w = img.naturalWidth,
      h = img.naturalHeight;
    const c =
      !rotate && crop
        ? [
            (w * crop.x) / 100,
            (h * crop.y) / 100,
            (w * crop.width) / 100,
            (h * crop.height) / 100,
          ]
        : [0, 0, w, h];
    if (c[2] < 8 || c[3] < 8) {
      setError("Daha büyük bir alan seçin.");
      return;
    }
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(rotate ? h : c[2]);
    canvas.height = Math.round(rotate ? w : c[3]);
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      setError("Görsel düzenlenemedi.");
      return;
    }
    ctx.fillStyle = "white";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    if (rotate) {
      ctx.translate(h, 0);
      ctx.rotate(Math.PI / 2);
    }
    ctx.drawImage(img, c[0], c[1], c[2], c[3], 0, 0, c[2], c[3]);
    canvas.toBlob(
      (blob) => {
        if (image.current !== img || img.src !== url) return;
        if (!blob || blob.size > 10 * 1024 * 1024) {
          setError("Görsel çok büyük. Daha küçük bir alan seçin.");
          return;
        }
        onDone(blob);
      },
      "image/jpeg",
      0.95,
    );
  }
  return (
    <div>
      <div className="photobox">
        <ReactCrop
          crop={crop}
          disabled={!editing || disabled}
          onChange={(_, c) => setCrop(c)}
        >
          {url && (
            <img
              ref={image}
              src={url}
              alt="Yüklenen ders sayfası"
              onError={() => setError("Fotoğraf görüntülenemedi.")}
            />
          )}
        </ReactCrop>
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="tools flex flex-wrap gap-2">
        {editing ? (
          <>
            <button
              disabled={disabled}
              onClick={() => {
                setEditing(false);
                setError("");
                setCrop(undefined);
              }}
            >
              <Undo2 />
              Vazgeç
            </button>
            <button
              className="primary"
              disabled={disabled || !crop?.width}
              onClick={() => transform(false)}
            >
              <Check />
              Kırpmayı uygula
            </button>
          </>
        ) : (
          <>
            <button
              disabled={disabled}
              onClick={() => {
                setEditing(true);
                setCrop({ unit: "%", x: 5, y: 5, width: 90, height: 90 });
              }}
            >
              <Crop />
              Kırp
            </button>
            <button disabled={disabled} onClick={() => transform(true)}>
              <RotateCw />
              Sağa döndür
            </button>
          </>
        )}
      </div>
      {editing && (
        <p className="muted">
          Alanı köşelerinden ayarlayın ve kırpmayı uygulayın.
        </p>
      )}
    </div>
  );
}
