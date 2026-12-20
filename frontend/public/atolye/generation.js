"use strict";
// Keep only pending or interrupted teacher work in this tab. Never persist learner data.
const workshopJob = (() => {
  const key = "payda:teacher-generation";
  const stages = {
    QUEUED: "Sırada",
    SOURCE_ANALYSIS: "Kaynak inceleniyor",
    QUESTION_GENERATION: "Sorular hazırlanıyor",
    SUPPORT_GENERATION: "İpuçları hazırlanıyor",
    VALIDATION: "Yanıtlar kontrol ediliyor",
  };
  let active, pending;

  function makeId() {
    if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function")
      return crypto.randomUUID();
    const bytes = new Uint8Array(16);
    if (typeof crypto !== "undefined" && typeof crypto.getRandomValues === "function")
      crypto.getRandomValues(bytes);
    else for (let i = 0; i < 16; i++) bytes[i] = Math.floor(Math.random() * 256);
    return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  }

  function buildPayload(input) {
    if (input.source_mode === "topic") {
      const payload = {
        source_mode: "topic",
        subject: input.subject,
        topic: input.topic,
        goal: input.goal,
      };
      if (input.grade_level) payload.grade_level = input.grade_level;
      if (input.source) payload.source = input.source;
      return payload;
    }
    const payload = { source: input.source, goal: input.goal };
    if (input.source_mode) payload.source_mode = input.source_mode;
    return payload;
  }

  function store(state) {
    pending = state;
    try {
      if (state) sessionStorage.setItem(key, JSON.stringify(state));
      else sessionStorage.removeItem(key);
    } catch {
      /* This tab can still follow the job in memory. */
    }
  }
  function finish(state) {
    if (active !== state) return;
    clearTimeout(state.timer);
    active = null;
    $("brand").onclick = home;
    store(null);
  }
  function progress(job) {
    const stage = job.stage || job.status;
    const index = Object.keys(stages).indexOf(stage);
    $("jobStage").textContent =
      stages[stage] || job.stage_message || "Üretim sürüyor";
    if (Number.isInteger(job.progress))
      $("jobStage").textContent += " · %" + job.progress;
    $("jobSteps").innerHTML = Object.entries(stages)
      .map(
        ([k, label], i) =>
          `<li class="${i < index ? "passed" : k === stage ? "now" : ""}" ${k === stage ? 'aria-current="step"' : ""}>${label}</li>`,
      )
      .join("");
  }
  function paused(state, message) {
    if (active !== state) return;
    $("jobStage").textContent = message;
    $("checkJob").hidden = false;
    $("checkJob").onclick = () => poll(state);
    $("cancelJob").disabled = false;
  }
  function back(state, message) {
    finish(state);
    store({ input: state.input, message });
    source(true, state.input);
    note.className = "error";
    note.textContent = message;
    const btn = $("createLesson");
    if (btn) btn.textContent = "Yeniden dene";
  }
  async function poll(state, job) {
    if (active !== state || state.cancelling) return;
    $("checkJob").hidden = true;
    try {
      job ??= await api(state.path, undefined, state.headers);
      if (active !== state || state.cancelling) return;
      if (job.status === "SUCCEEDED") {
        const draft =
          job.result?.lesson ?? job.lesson ?? job.result ?? job.draft;
        checkDraft(draft);
        let sources = { blocks: [], by_step: {} };
        try {
          const fetched = await api(
            state.path + "/sources",
            undefined,
            state.headers,
          );
          if (Array.isArray(fetched?.blocks)) sources = fetched;
          else if (state.input.source_mode !== "topic") throw Error();
        } catch (e) {
          if (active !== state || state.cancelling) return;
          if (state.input.source_mode !== "topic") {
            if ([404, 410].includes(e.status))
              return back(
                state,
                "Üretim kaydı bulunamadı. Kaynaktan yeniden üret.",
              );
            return paused(
              state,
              "Kaynak bağlantıları alınamadı. Aynı işi tekrar kontrol et.",
            );
          }
        }
        if (active !== state || state.cancelling) return;
        for (const step of ["initial", "plain", "probe", "transfer"]) {
          const refs = sources.by_step?.[step];
          if (draft[step] && refs?.length) draft[step].source_refs = refs;
        }
        preview(draft, state.input, {
          ...(job.result?.lesson ? job.result : job),
          generationId: state.id,
          headers: state.headers,
          blocks: sources.blocks,
          supported_fields: ["hint", "follow_up"],
        });
        finish(state);
      } else if (["FAILED", "CANCELLED"].includes(job.status)) {
        back(
          state,
          (job.error &&
            [stages[job.stage], job.error].filter(Boolean).join(" · ")) ||
            job.error_message ||
            job.message ||
            (job.status === "FAILED"
              ? "Üretim başarısız. Kaynağın korunuyor."
              : "Üretim iptal edildi."),
        );
      } else {
        if (
          !Object.hasOwn(stages, job.status) &&
          job.status !== "RUNNING" &&
          job.status !== "PENDING"
        )
          throw Error("Üretim aşaması alınamadı.");
        progress(job);
        state.timer = setTimeout(() => poll(state), 2000);
      }
    } catch (e) {
      if (active !== state || state.cancelling) return;
      if ([404, 410].includes(e.status) || job?.status === "SUCCEEDED")
        return back(state, e.message);
      paused(
        state,
        "Durum alınamadı. Yeni bir iş başlatmadan bağlantıyı kontrol et.",
      );
    }
  }
  function track(saved, job) {
    const state = {
      ...saved,
      headers: { "X-Generation-Key": saved.owner },
      path: "generations/" + encodeURIComponent(saved.id),
    };
    active = state;
    view(
      "Öğretmen",
      `<small>02 / BULUTTA ÜRETİM</small><h2 id="jobStage" role="status">İş durumu alınıyor…</h2>
      <p>${escapeText(state.input.goal)}</p><ol class="jobSteps" id="jobSteps"></ol>
      <p class="helper">Bu sekmeyi yenilediğinde aynı işin durumunu kontrol ederiz.</p>
      <div class="row"><button id="checkJob" hidden>Durumu tekrar kontrol et</button><button class="alt" id="cancelJob">Üretimi iptal et</button></div>`,
    );
    $("back").hidden = true;
    $("brand").onclick = () => {};
    $("cancelJob").onclick = async () => {
      if (state.cancelling) return;
      state.cancelling = true;
      clearTimeout(state.timer);
      $("checkJob").hidden = true;
      $("cancelJob").disabled = true;
      try {
        const result = await api(
          state.path,
          undefined,
          state.headers,
          "DELETE",
        );
        if (result?.status && result.status !== "CANCELLED") {
          state.cancelling = false;
          $("cancelJob").disabled = false;
          await poll(state, result);
        } else back(state, "Üretim iptal edildi. Ders notun korunuyor.");
      } catch {
        state.cancelling = false;
        paused(state, "İptal doğrulanamadı. İş durumunu tekrar kontrol et.");
      }
    };
    void poll(state, job);
  }
  function checkDraft(draft) {
    const filled = (value) =>
      typeof value === "string" && value.trim().length > 0;

    if (
      !draft ||
      ![draft.skill, draft.foundation, draft.strategy].every(filled) ||
      (draft.plain && !filled(draft.reading)) ||
      (draft.misconceptions &&
        !Object.values(draft.misconceptions).every(
          (t) => filled(t?.ad) && filled(t?.note),
        )) ||
      ![
        "initial",
        "probe",
        "transfer",
        ...(draft.plain ? ["plain"] : []),
      ].every((k) => {
        const q = draft[k];
        return (
          [q?.prompt, q?.correct, q?.explanation].every(filled) &&
          Array.isArray(q.wrong) &&
          q.wrong.length === 2 &&
          q.wrong.every(filled)
        );
      })
    )
      throw Error("Taslak eksik. Ders notun korunuyor. Yeniden dene.");
  }
  async function start(input) {
    const body = buildPayload(input);
    let job;
    let prior = pending;
    try {
      prior ??= JSON.parse(sessionStorage.getItem(key));
    } catch {}
    const same =
      prior?.input?.source === input.source &&
      prior?.input?.goal === input.goal &&
      prior?.input?.source_mode === input.source_mode &&
      prior?.input?.topic === input.topic &&
      prior?.input?.subject === input.subject &&
      prior?.input?.grade_level === input.grade_level;
    const submission = {
      input,
      owner: (same && prior.owner) || makeId(),
      token: (same && prior.token) || makeId(),
    };
    store(submission);
    try {
      job = await api("generations", body, {
        "X-Generation-Key": submission.owner,
        "Idempotency-Key": submission.token,
      });
    } catch (e) {
      // Older servers or route-mock tests only support the synchronous /draft endpoint.
      if (![404, 405].includes(e.status)) {
        if (e.status && e.status < 500) store({ input });
        throw e;
      }
      store({ input });
      const lesson = await api("draft", body);
      checkDraft(lesson);
      preview(lesson, input);
      store(null);
      return;
    }
    const id = job?.id || job?.job_id || job?.generation_id;
    if (typeof id !== "string" || !/^[A-Za-z0-9_-]+$/.test(id))
      throw Error("Üretim kimliği alınamadı. Notların korunuyor.");
    const saved = { id, input, owner: submission.owner };
    store(saved);
    track(
      saved,
      job.status && !["FAILED", "SUCCEEDED", "CANCELLED"].includes(job.status)
        ? job
        : undefined,
    );
  }
  function restore() {
    let saved;
    try {
      saved = JSON.parse(sessionStorage.getItem(key));
    } catch {
      return false;
    }
    if (!saved?.input?.source && !saved?.input?.topic) return false;
    if (saved.id && saved.owner) track(saved);
    else {
      source(true, saved.input);
      note.textContent =
        saved.message ||
        "Ders notu geri yüklendi. Önceki isteğin sonucu doğrulanamadı.";
      const btn = $("createLesson");
      if (btn) btn.textContent = "Yeniden dene";
    }
    return true;
  }
  return { start, restore, buildPayload, clear: () => store(null) };
})();
