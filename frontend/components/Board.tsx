"use client";
import { useRef, useState, useEffect } from "react";
import { ArrowLeft, ArrowRight, Maximize2, Minimize2, X } from "lucide-react";
import type { Variant } from "../lib/generation";

export function Board({
  example = false,
  variant,
  wide,
  onClose,
}: {
  example?: boolean;
  variant: Variant;
  wide: boolean;
  onClose: () => void;
}) {
  const [pos, setPos] = useState(0);
  const [full, setFull] = useState(false);
  const box = useRef<HTMLDialogElement>(null);
  const page = useRef<HTMLDivElement>(null);
  const { prompt, choices } = variant.items[pos];
  const end = variant.items.length - 1;
  useEffect(() => {
    const d = box.current!;
    const owner = d.parentElement;
    const change = () => setFull(document.fullscreenElement === owner);
    d.showModal();
    const key = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight") setPos((i) => Math.min(end, i + 1));
      if (e.key === "ArrowLeft") setPos((i) => Math.max(0, i - 1));
    };
    document.addEventListener("keydown", key);
    document.addEventListener("fullscreenchange", change);
    return () => {
      document.removeEventListener("keydown", key);
      document.removeEventListener("fullscreenchange", change);
      if (document.fullscreenElement === owner && document.fullscreenElement)
        void document.exitFullscreen().catch(() => {});
      d.close();
    };
  }, [end]);
  useEffect(() => {
    page.current?.scrollTo(0, 0);
  }, [pos]);
  return (
    <dialog
      ref={box}
      className="mlBoard"
      aria-label="Ders tahtası"
      onCancel={onClose}
    >
      <div className="mlBar">
        <strong>{example ? "Örnek tahta" : "Payda · Tahta"}</strong>
        <div className="mlTools">
          {typeof document !== "undefined" && document.fullscreenEnabled && (
            <button
              className="icon"
              aria-label={full ? "Tam ekrandan çık" : "Tam ekran"}
              onClick={() => {
                if (full) void document.exitFullscreen().catch(() => {});
                else
                  void box.current?.parentElement
                    ?.requestFullscreen()
                    .catch(() => {});
              }}
            >
              {full ? <Minimize2 /> : <Maximize2 />}
            </button>
          )}
          <button onClick={onClose}>
            <X />
            Tahtadan çık
          </button>
        </div>
      </div>
      <div
        className="mlSlide"
        ref={page}
        style={{ lineHeight: wide ? 1.95 : 1.45 }}
        aria-live="polite"
      >
        {pos === 0 &&
          [variant.intro, variant.secondNote].map(
            (line, i) =>
              line && (
                <p key={i} dir="auto">
                  {line}
                </p>
              ),
          )}
        <div dir="auto">{prompt}</div>
        {choices.map((choice, i) => (
          <div className="mlAnswerOption" dir="auto" key={i}>
            {i + 1}. {choice}
          </div>
        ))}
      </div>
      <div className="mlBar">
        <button
          disabled={!pos}
          onClick={() => setPos(pos - 1)}
          aria-label="Önceki soru"
        >
          <ArrowLeft />
          Önceki
        </button>
        <span>
          {pos + 1} / {end + 1}
        </span>
        <button
          disabled={pos === end}
          onClick={() => setPos(pos + 1)}
          aria-label="Sonraki soru"
        >
          Sonraki
          <ArrowRight />
        </button>
      </div>
    </dialog>
  );
}
