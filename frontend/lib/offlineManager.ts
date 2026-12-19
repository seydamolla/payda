"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { putDraft } from "./indexedDB";
import type { Draft } from "./types";

type SaveState = "idle" | "saving" | "saved" | "error";
type Write = { draft: Draft; promise: Promise<void> };

/**
 * Give this hook immutable, edited snapshots only. A caller switching away
 * from an editor can await flush() to check for a quota or storage error.
 */
export function useAutoSave(draft: Draft | null): {
  state: SaveState;
  flush: () => Promise<void>;
} {
  const latest = useRef<Write | null>(null);
  const [outcome, setOutcome] = useState<{
    draft: Draft;
    state: "error" | "saved";
  } | null>(null);

  const flush = useCallback((): Promise<void> => {
    if (!draft) return Promise.resolve();
    if (latest.current?.draft === draft) return latest.current.promise;

    // Start the local write immediately, even while the API is unreachable.
    // IndexedDB serializes writes to the same store in transaction order.
    const write: Write = { draft, promise: putDraft(draft) };
    latest.current = write;
    void write.promise.then(
      () => {
        if (latest.current === write) setOutcome({ draft, state: "saved" });
      },
      () => {
        if (latest.current !== write) return;
        latest.current = null; // allow an explicit retry with the same snapshot
        setOutcome({ draft, state: "error" });
      },
    );
    return write.promise;
  }, [draft]);

  useEffect(() => {
    if (!draft) {
      latest.current = null;
      return;
    }
    void flush();
    const retry = () => {
      void flush();
    };
    const onVisibility = () => {
      if (document.hidden) retry();
    };
    window.addEventListener("offline", retry);
    window.addEventListener("online", retry);
    window.addEventListener("pagehide", retry);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.removeEventListener("offline", retry);
      window.removeEventListener("online", retry);
      window.removeEventListener("pagehide", retry);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [draft, flush]);

  const state = !draft
    ? "idle"
    : outcome?.draft === draft
      ? outcome.state
      : "saving";
  return { state, flush };
}
