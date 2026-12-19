"use client";

import { sessionHeaders } from "../lib/session";
import { useCallback, useEffect, useRef, useState } from "react";

type NetworkStatus = {
  internet: boolean | null;
  api: boolean | null;
  ocr: boolean | null;
};

const unknown: NetworkStatus = { internet: null, api: null, ocr: null };

export function useConnectivity(): NetworkStatus & { refresh: () => void } {
  const [status, setStatus] = useState<NetworkStatus>(unknown);
  const active = useRef<AbortController | null>(null);

  const refresh = useCallback(() => {
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;

    // The browser's network hint does not prove public Internet reachability.
    // Never contact a third party or skip the local check based on this hint.
    const internet = navigator.onLine;
    setStatus((previous) =>
      internet === previous.internet ? previous : { ...previous, internet },
    );
    const timer = window.setTimeout(() => controller.abort(), 4500);
    const check = async () => {
      let api = false;
      let ocr: boolean | null = null;
      try {
        const res = await fetch("/api/health", {
          cache: "no-store",
          headers: sessionHeaders(),
          mode: "same-origin",
          redirect: "error",
          signal: controller.signal,
        });
        if (res.ok) {
          const health = await res.json();
          api = health?.ok === true;
          if (api && typeof health.ocr === "boolean") ocr = health.ocr;
        }
      } catch {
        // Timeouts and malformed responses leave the local service unavailable.
      } finally {
        window.clearTimeout(timer);
        if (active.current === controller) {
          active.current = null;
          setStatus({ internet, api, ocr });
        }
      }
    };
    void check();
  }, []);

  useEffect(() => {
    const visibleCheck = () => {
      if (!document.hidden) refresh();
    };
    const timer = window.setInterval(visibleCheck, 15_000);
    window.addEventListener("online", refresh);
    window.addEventListener("offline", refresh);
    window.addEventListener("hashchange", refresh);
    document.addEventListener("visibilitychange", visibleCheck);
    refresh();
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("online", refresh);
      window.removeEventListener("offline", refresh);
      window.removeEventListener("hashchange", refresh);
      document.removeEventListener("visibilitychange", visibleCheck);
      active.current?.abort();
      active.current = null;
    };
  }, [refresh]);

  return { ...status, refresh };
}
