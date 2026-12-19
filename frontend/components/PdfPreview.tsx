"use client";

import { useEffect, useRef, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  FileSearch,
  Maximize,
  Minimize,
  Minus,
  Plus,
  X,
} from "lucide-react";
import type {
  PDFDocumentLoadingTask,
  PDFDocumentProxy,
  RenderTask,
} from "pdfjs-dist";
import "../styles/pdf.css";

export function PdfPreview({ file }: { file: Blob }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button className="pdf-open" type="button" onClick={() => setOpen(true)}>
        <FileSearch aria-hidden /> PDF önizleme
      </button>
      {open && <PreviewDialog file={file} close={() => setOpen(false)} />}
    </>
  );
}

function PreviewDialog({ file, close }: { file: Blob; close: () => void }) {
  const modal = useRef<HTMLDialogElement>(null);
  const viewer = useRef<HTMLDivElement>(null);
  const sheet = useRef<HTMLDivElement>(null);
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [error, setError] = useState("");
  const [drawing, setDrawing] = useState(true);
  const [board, setBoard] = useState(false);
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(100);
  const [viewport, setViewport] = useState({ width: 0, height: 0 });
  const count = pdf?.numPages ?? 0;

  useEffect(() => {
    const dialog = modal.current!;
    dialog.showModal();
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setViewport({ width, height });
    });
    observer.observe(sheet.current!.parentElement!);
    const sync = () => setBoard(document.fullscreenElement === viewer.current);
    document.addEventListener("fullscreenchange", sync);
    return () => {
      document.removeEventListener("fullscreenchange", sync);
      observer.disconnect();
      dialog.close();
    };
  }, []);

  useEffect(() => {
    let active = true;
    let task: PDFDocumentLoadingTask | undefined;
    setPdf(null);
    setPage(1);
    setZoom(100);
    setError("");
    setDrawing(true);
    async function load() {
      if (file.size > 10 * 1024 * 1024) {
        setError("PDF boyutu 10 MB sınırını aşıyor.");
        return;
      }
      const [api, data] = await Promise.all([
        import("pdfjs-dist/legacy/build/pdf.mjs"),
        file.arrayBuffer(),
      ]);
      if (!active) return;
      api.GlobalWorkerOptions.workerSrc = "/pdf.worker.js";
      task = api.getDocument({
        data,
        useWasm: false,
        useWorkerFetch: false,
        useSystemFonts: true,
        enableXfa: false,
        maxImageSize: 25_000_000,
      });
      const doc = await task.promise;
      if (!active) return;
      if (doc.numPages > 5) {
        setError("PDF en fazla 5 sayfa olabilir. Daha kısa bir belge seçin.");
        return;
      }
      setPdf(doc);
    }
    load().catch((e: unknown) => {
      if (!active) return;
      setError(
        e instanceof Error && e.name === "PasswordException"
          ? "Şifreli PDF açılamıyor. Şifresiz bir kopya yükleyin."
          : "PDF açılamadı. Dosyanın sağlam olduğundan emin olun.",
      );
    });
    return () => {
      active = false;
      void task?.destroy().catch(() => {});
    };
  }, [file]);

  useEffect(() => {
    if (!pdf || viewport.width <= 0 || viewport.height <= 0) return;
    const host = sheet.current!;
    const canvas = document.createElement("canvas");
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", "PDF sayfası " + page);
    let active = true;
    let rendering: RenderTask | undefined;
    setError("");
    setDrawing(true);
    async function draw(doc: PDFDocumentProxy) {
      const source = await doc.getPage(page);
      if (!active) return;
      const base = source.getViewport({ scale: 1 });
      const fit = Math.min(
        viewport.width / base.width,
        viewport.height / base.height,
      );
      if (!Number.isFinite(fit) || fit <= 0) throw new Error();
      const scale = (fit * zoom) / 100;
      const cssWidth = base.width * scale,
        cssHeight = base.height * scale;
      // Bound memory on tablets even at 300% zoom.
      const ratio = Math.min(
        window.devicePixelRatio || 1,
        3200 / Math.max(cssWidth, cssHeight),
      );
      const view = source.getViewport({ scale: scale * ratio });
      canvas.width = Math.max(1, Math.floor(view.width));
      canvas.height = Math.max(1, Math.floor(view.height));
      canvas.style.width = Math.floor(cssWidth) + "px";
      canvas.style.height = Math.floor(cssHeight) + "px";
      rendering = source.render({ canvas, viewport: view });
      await rendering.promise;
      if (!active) return;
      host.replaceChildren(canvas);
      host.scrollTop = 0;
      host.scrollLeft = 0;
      setDrawing(false);
    }
    draw(pdf).catch(() => {
      if (active) setError("Bu sayfa görüntülenemedi. Farklı bir PDF deneyin.");
    });
    return () => {
      active = false;
      rendering?.cancel();
      canvas.remove();
      canvas.width = canvas.height = 0;
    };
  }, [pdf, page, zoom, viewport]);

  function toggleBoard() {
    const node = viewer.current;
    if (!node) return;
    if (board) {
      setBoard(false);
      if (document.fullscreenElement === node)
        void document.exitFullscreen().catch(() => {});
    } else {
      // CSS covers the viewport when native fullscreen is unavailable (e.g. iOS).
      setBoard(true);
      if (
        document.fullscreenEnabled &&
        node.requestFullscreen &&
        !matchMedia("(pointer: coarse)").matches
      ) {
        void node.requestFullscreen().catch(() => {});
      }
    }
  }

  return (
    <dialog
      ref={modal}
      aria-label="PDF önizleme"
      className={"pdf-modal" + (board ? " pdf-board" : "")}
      onCancel={(event) => {
        event.preventDefault();
        if (board) toggleBoard();
        else close();
      }}
      onKeyDown={(event) => {
        if (event.key === "ArrowRight" && page < count) setPage(page + 1);
        else if (event.key === "ArrowLeft" && page > 1) setPage(page - 1);
        else return;
        event.preventDefault();
      }}
    >
      <div className="pdf-viewer" ref={viewer}>
        <div className="pdf-bar">
          <strong>Kaynak PDF</strong>
          <button
            type="button"
            className="pdf-present"
            disabled={!pdf}
            onClick={toggleBoard}
          >
            {board ? <Minimize aria-hidden /> : <Maximize aria-hidden />}
            {board ? "Tahtadan çık" : "Tahta modu"}
          </button>
          <button
            type="button"
            aria-label="PDF önizlemeyi kapat"
            onClick={close}
          >
            <X />
          </button>
        </div>
        <div className="pdf-paper">
          <div
            className="pdf-sheet"
            ref={sheet}
            aria-busy={drawing && !error}
          />
          {error ? (
            <div className="pdf-notice" role="alert">
              {error}
            </div>
          ) : (
            drawing && (
              <div className="pdf-notice" role="status">
                Sayfa hazırlanıyor…
              </div>
            )
          )}
        </div>
        <div className="pdf-controls">
          <div>
            <button
              type="button"
              aria-label="Önceki sayfa"
              disabled={page <= 1}
              onClick={() => setPage(page - 1)}
            >
              <ChevronLeft />
            </button>
            <span aria-live="polite" aria-label="Sayfa">
              {count ? page + " / " + count : "—"}
            </span>
            <button
              type="button"
              aria-label="Sonraki sayfa"
              disabled={page >= count}
              onClick={() => setPage(page + 1)}
            >
              <ChevronRight />
            </button>
          </div>
          <div>
            <button
              type="button"
              aria-label="Uzaklaştır"
              disabled={!pdf || zoom <= 50}
              onClick={() => setZoom(zoom - 25)}
            >
              <Minus />
            </button>
            <button
              type="button"
              aria-label="Sayfaya sığdır"
              title="Sayfaya sığdır"
              disabled={!pdf}
              onClick={() => setZoom(100)}
            >
              %{zoom}
            </button>
            <button
              type="button"
              aria-label="Yakınlaştır"
              disabled={!pdf || zoom >= 300}
              onClick={() => setZoom(zoom + 25)}
            >
              <Plus />
            </button>
          </div>
        </div>
      </div>
    </dialog>
  );
}
