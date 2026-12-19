import { sessionHeaders } from "./session";
import type { Draft } from "./types";
export async function extract(
  d: Draft,
  signal: AbortSignal,
): Promise<Pick<Draft, "pages" | "warnings" | "method">> {
  const data = new FormData();
  if (d.file) data.set("file", d.file, d.fileName);
  else data.set("text", d.raw);
  let res: Response;
  try {
    res = await fetch("/api/documents/extract", {
      method: "POST",
      body: data,
      signal,
      cache: "no-store",
      headers: sessionHeaders(),
    });
  } catch {
    throw new Error(
      "Yerel servise ulaşılamadı. Bağlantıyı kontrol edip tekrar deneyin.",
    );
  }
  const result = await res.json().catch(() => null);
  if (
    !res.ok ||
    !Array.isArray(result?.pages) ||
    !result.pages.length ||
    !Array.isArray(result.warnings)
  ) {
    throw new Error(
      typeof result?.detail === "string"
        ? result.detail
        : "Metin alınamadı. Dosyayı veya yerel servisi kontrol edin.",
    );
  }
  return {
    pages: result.pages,
    warnings: result.warnings,
    method: result.method,
  };
}
