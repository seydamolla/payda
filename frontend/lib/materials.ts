import { defaultLesson, lessonError, type Lesson } from "./lesson";
import { choiceError, type Generation, type Variant, type Item } from "./generation";
import type { Page } from "./types";

export type Source = { title: string; pages: Page[] };
export type Material = Source & {
  id: string;
  lesson: Lesson;
  content: Generation;
  origin: "manual" | "example" | "import" | "queue";
  serverRevision?: number;
  serverProjectId?: string;
  original?: Generation;
  approvedAt?: number;
  updatedAt: number;
  revision: number;
};

export const waterText =
  "Suyun yolculuğu\n\nGüneş, denizlerdeki suyu ısıtır. Isınan su buharlaşarak havaya karışır. Yükselen su buharı soğuyunca küçük damlacıklara dönüşür.\n\nDamlacıklar birleşir, bulutları oluşturur. Yağmurla yeryüzüne dönen su yeniden denizlere ulaşır.";
export const waterSource: Source = {
  title: "Suyun yolculuğu",
  pages: [{ number: 1, text: waterText, paragraphs: waterText.split("\n\n") }],
};
export const uid = () =>
  crypto.randomUUID?.() ??
  Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) =>
    n.toString(16).padStart(2, "0"),
  ).join("");
export function newItem(): Item {
  return {
    id: uid(),
    prompt: "",
    teacher_answer: "",
    choices: [],
    hints: [],
    step_guides: [],
    glossary_terms: [],
    source_refs: [],
  };
}
export function createMaterial(source: Source, demoSelected = false): Material {
  const id = uid();
  // Text equality alone never selects a sample. Edits invalidate the explicit choice.
  const sample = source === waterSource ||
    (demoSelected && source.pages.length === 1 && source.pages[0].text === waterText);
  const variant: Variant = {
    id: uid(),
    kind: "standard",
    label: "Standart",
    intro: "",
    secondNote: "",
    items: [],
  };
  if (sample) {
    variant.intro = "Suyun doğadaki yolculuğunu düşünerek soruları yanıtlayın.";
    variant.items = [
      {
        ...newItem(),
        prompt: "Denizlerdeki suyun buharlaşmasını sağlayan nedir?",
        teacher_answer: "Güneşin suyu ısıtması.",
        choices: [
          "Rüzgârın durması",
          "Güneşin suyu ısıtması",
          "Bulutların birleşmesi",
        ],
        source_refs: [{ source_id: id, block_id: "p1-b2" }],
      },
      {
        ...newItem(),
        prompt: "Yağmurla yeryüzüne dönen su nereye ulaşır?",
        teacher_answer: "Yeniden denizlere ulaşır.",
        source_refs: [{ source_id: id, block_id: "p1-b3" }],
      },
    ];
  }
  const content = { variants: [variant], findings: [] };
  return {
    ...source,
    id,
    revision: 0,
    updatedAt: 0,
    lesson: sample
      ? {
          ...defaultLesson,
          subject: "Fen Bilimleri",
          topic: "Su döngüsü",
          question_count: 2,
          learning_goal: "Suyun doğadaki döngüsünü açıklar.",
        }
      : defaultLesson,
    content,
    origin: sample ? "example" : "manual",
    original: sample ? content : undefined,
  };
}

export function approvalProblem(m: Material) {
  const issue = lessonError(m.lesson);
  if (issue) return issue;
  for (const variant of m.content.variants) {
    for (const item of variant.items) {
      const error = choiceError(item);
      if (error) return error;
    }
  }
  if (
    m.content.findings.some(
      (f) => f.severity === "blocking" && f.status === "OPEN",
    )
  )
    return "Engelleyici uyarı var. Düzeltilmiş çıktıyı içe aktarın.";
  if (
    !m.content.variants.length ||
    m.content.variants.some(
      (v) =>
        !v.items.length ||
        v.items.some(
          (i) => !i.prompt.trim() || i.choices.some((c) => !c.trim()),
        ),
    )
  )
    return "Her sürümde en az bir soru olmalı. Boş soru ve seçenekleri doldurun.";
  return "";
}

const storeName = "materials";
const conflict =
  "Bu materyal başka bir sekmede değişti veya silindi. Kütüphaneden güncel kaydı açın.";
// Separate database keeps the original drafts and older clients intact.
function openLibrary(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("payda-materials", 1);
    request.onupgradeneeded = () =>
      request.result.createObjectStore(storeName, { keyPath: "id" });
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}
export async function listMaterials(): Promise<Material[]> {
  const db = await openLibrary();
  try {
    const req = db.transaction(storeName).objectStore(storeName).getAll();
    return await new Promise<Material[]>((resolve, reject) => {
      req.onsuccess = () =>
        resolve(
          req.result.sort(
            (a: Material, b: Material) => b.updatedAt - a.updatedAt,
          ),
        );
      req.onerror = () => reject(req.error);
    });
  } finally {
    db.close();
  }
}

export async function getMaterial(id: string): Promise<Material | undefined> {
  const db = await openLibrary();
  try {
    const req = db.transaction(storeName).objectStore(storeName).get(id);
    return await new Promise<Material | undefined>((resolve, reject) => {
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  } finally {
    db.close();
  }
}

export async function checkApproval(m: Material) {
  const stored = await getMaterial(m.id);
  return !!stored?.approvedAt && stored.revision === m.revision && !approvalProblem(stored);
}

export type Action = "edit" | "approve" | "withdraw" | "delete";
export async function writeMaterial(
  m: Material,
  action: Action,
): Promise<Material> {
  const now = Date.now();
  const next: Material = {
    ...m,
    updatedAt: now,
    revision: m.revision + 1,
    approvedAt: undefined,
  };
  const db = await openLibrary();
  try {
    return await new Promise<Material>((resolve, reject) => {
      const tx = db.transaction(storeName, "readwrite");
      const store = tx.objectStore(storeName);
      const req = store.get(m.id);
      let message = "";
      tx.oncomplete = () => resolve(next);
      tx.onabort = () =>
        reject(
          new Error(
            message ||
              "Materyal kaydedilemedi. Cihazın boş alanını kontrol edin.",
          ),
        );
      req.onsuccess = () => {
        const current: Material | undefined = req.result;
        if (
          (current?.revision ?? 0) !== m.revision ||
          (!current && action !== "edit")
        ) {
          message = conflict;
          tx.abort();
          return;
        }
        if (action === "delete") {
          store.delete(m.id);
          return;
        }
        // Approve only the last stored revision. Any edit creates an unapproved copy.
        if (current && (action === "approve" || action === "withdraw")) {
          Object.assign(next, current, {
            updatedAt: now,
            revision: current.revision + 1,
            approvedAt: action === "approve" ? now : undefined,
          });
          if (action === "approve") message = approvalProblem(current);
        }
        if (!next.title.trim() || lessonError(next.lesson))
          message = "Materyal adını ve ders bilgilerini kontrol edin.";
        if (message) {
          tx.abort();
          return;
        }
        store.put(next);
      };
    });
  } finally {
    db.close();
  }
}
