import { projectApi } from "./api";
import { generationRequest, parseGeneration } from "./generation";
import type { Variant } from "./generation";
import type { Material } from "./materials";

export type Target = { id: string; kind: Variant["kind"] };
type Project = {
  sources: Source[];
  id: string;
  rev: number;
  current_revision?: { rev: number };
};
type Source = {
  id: string;
  project_id: string;
  blocks: { id: string; order: number; text: string }[];
};
type Job = {
  project_id: string;
  status: string;
  stage_message: string;
  progress_percent: number;
  error_message?: string;
  result_rev?: number;
};

function waitForPoll(signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    const abort = () => {
      clearTimeout(timer);
      reject(signal.reason);
    };
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", abort);
      resolve();
    }, 1000);
    signal.addEventListener("abort", abort, { once: true });
    if (signal.aborted) abort();
  });
}

export async function generateMaterial(
  m: Material,
  signal: AbortSignal,
  progress: (message: string) => void,
  target?: Target,
) {
  const {
    subject,
    grade_level,
    output_language,
    estimated_minutes,
    question_count,
    learning_goal,
    support_preferences,
    source_blocks,
  } = generationRequest(m.id, m.pages, m.lesson);
  const lines = source_blocks.map((b) =>
    b.text.replace(/[\r\n\v\f\u001c-\u001e\u0085\u2028\u2029]+/g, " "),
  );
  if (
    !lines.length ||
    lines.length > 500 ||
    Array.from(lines.join("")).length > 10000
  )
    throw new Error(
      "Üretim için 1–500 paragraf ve en fazla 10.000 karakter seçin.",
    );

  const service = await projectApi<{ service: string; capabilities: string[] }>(
    "capabilities",
    signal,
  );
  if (
    service.service !== "payda-web" ||
    !service.capabilities?.includes("materials")
  )
    throw new Error("Materyal üretimi için PAYDA web sunucusunu kullanın.");
  let project: Project;
  if (target) {
    if (!m.serverProjectId || !m.serverRevision)
      throw new Error("Bu materyalin sunucu kaydı bulunamadı.");
    project = await projectApi<Project>(
      "projects/" + encodeURIComponent(m.serverProjectId),
      signal,
    );
    if (
      project.id !== m.serverProjectId ||
      project.rev !== m.serverRevision ||
      project.sources.length !== 1
    )
      throw new Error("Sunucu sürümü değişti. Mevcut materyali kontrol edin.");
  } else {
    progress("Yerel proje oluşturuluyor…");
    project = await projectApi<Project>("projects", signal, "POST", {
      base_rev: 0,
      subject,
      grade_level,
      output_language,
      estimated_minutes,
      question_count,
      learning_goal,
      support_preferences,
    });
  }
  const path = "projects/" + project.id;
  const source = target
    ? project.sources[0]
    : await projectApi<Source>(path + "/sources", signal, "POST", {
        base_rev: project.rev,
        kind: "text",
        text: lines.join("\n"),
      });
  // The source endpoints return a source, not the resulting project revision.
  async function current(expected: number) {
    const p = await projectApi<Project>(path, signal);
    if (p.id !== project.id || p.rev !== expected)
      throw new Error("Üretim sırasında proje sürümü değişti.");
    return p;
  }
  if (
    source.project_id !== project.id ||
    source.blocks.length !== lines.length ||
    source.blocks.some((b, i) => b.text !== lines[i] || b.order !== i)
  )
    throw new Error("Sunucudaki kaynak onayladığınız metinle eşleşmedi.");
  let confirmed = project;
  if (!target) {
    const saved = await current(project.rev + 1);
    await projectApi<Source>(path + "/sources/" + source.id, signal, "PUT", {
      base_rev: saved.rev,
      blocks: source.blocks.map(({ id, text, order }) => ({
        id,
        text,
        order,
        included: true,
        teacher_confirmed: true,
      })),
    });
    confirmed = await current(saved.rev + 1);
  }
  progress("Üretim kuyruğa alınıyor…");
  const { job_id } = await projectApi<{ job_id: string }>(
    path + "/generate",
    signal,
    "POST",
    {
      base_rev: confirmed.rev,
      ...(target
        ? { regenerate_item_id: target.id, variant_kind: target.kind }
        : {}),
      learning_goal,
      support_preferences,
    },
  );
  const jobPath = "jobs/" + job_id;
  let finished = false;
  try {
    for (;;) {
      const job = await projectApi<Job>(jobPath, signal);
      if (job.project_id !== project.id)
        throw new Error("Üretim başka bir projeye ait.");
      if (job.status === "QUEUED" || job.status === "RUNNING") {
        progress(job.stage_message + " · %" + job.progress_percent);
        await waitForPoll(signal);
        continue;
      }
      finished = true;
      if (job.status === "CANCELLED") throw new Error("Üretim iptal edildi.");
      if (job.status !== "SUCCEEDED" || job.result_rev == null)
        throw new Error(
          job.error_message ||
            "Üretim başarısız. Ollama ve model durumunu kontrol edin.",
        );
      const revision = (await current(job.result_rev)).current_revision;
      if (revision?.rev !== job.result_rev)
        throw new Error("Üretilen revizyon bulunamadı.");
      // Server item order starts at zero. Downloadable JSON uses one-based order.
      const content = parseGeneration(JSON.stringify(revision), 0);
      const blocks = new Map(
        source.blocks.map((b, i) => [b.id, source_blocks[i].id]),
      );
      for (const variant of content.variants)
        for (const item of variant.items)
          for (const ref of item.source_refs) {
            const local = blocks.get(ref.block_id);
            if (!local || ref.source_id !== source.id)
              throw new Error("Sorunun kaynağı doğrulanamadı.");
            ref.block_id = local;
            ref.source_id = m.id;
          }
      const original = content;
      if (target) {
        const replacement = content.variants
          .find((v) => v.kind === target.kind)
          ?.items.find((q) => q.id === target.id);
        if (
          !replacement ||
          !m.content.variants.some(
            (v) =>
              v.kind === target.kind && v.items.some((q) => q.id === target.id),
          )
        )
          throw new Error("Yenilenen soru bu materyalle eşleşmedi.");
        // Keep local teacher edits, including questions the server has never seen.
        const variants = m.content.variants.map((v) =>
          v.kind !== target.kind
            ? v
            : {
                ...v,
                items: v.items.map((q) =>
                  q.id === target.id ? replacement : q,
                ),
              },
        );
        const findings = [
          ...m.content.findings.filter(
            (f) => f.item_id && f.item_id !== target.id,
          ),
          ...content.findings.filter(
            (f) => !f.item_id || f.item_id === target.id,
          ),
        ];
        return {
          content: { variants, findings },
          original,
          rev: revision.rev,
          projectId: project.id,
        };
      }
      return { content, original, rev: revision.rev, projectId: project.id };
    }
  } finally {
    if (!finished) {
      const cancel = new AbortController();
      const timer = setTimeout(() => cancel.abort(), 4000);
      try {
        await projectApi(jobPath, cancel.signal, "DELETE");
      } catch {
        throw new Error("İşin sunucuda durdurulduğu doğrulanamadı.");
      } finally {
        clearTimeout(timer);
      }
    }
  }
}
