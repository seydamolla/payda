import type { Page } from "./types";
import type { Lesson, Supports } from "./lesson";

type Kind = "standard" | "supported";

export type SourceBlockInput = {
  id: string;
  source_id: string;
  order: number;
  text: string;
  page_number: number;
  included: boolean;
  teacher_confirmed: boolean;
};

export type Item = {
  id: string;
  prompt: string;
  choices: string[];
  teacher_answer: string;
  hints: string[];
  step_guides: string[];
  glossary_terms: { term: string; definition: string }[];
  source_refs: { source_id: string; block_id: string; excerpt?: string }[];
};

export function choiceError(item: Item) {
  if (!item.choices.length) return "";
  const normalize = (raw: string) => raw.normalize("NFKC")
    .toLocaleLowerCase("tr-TR").replace(/\s+/g, " ").trim().replace(/[.!?…]+$/, "").trim();
  const choices = item.choices.map(normalize);
  if (choices.length < 2 || choices.some((v) => !v))
    return "En az iki dolu seçenek girin veya tüm seçenekleri kaldırın.";
  if (new Set(choices).size !== choices.length)
    return "Seçenekler birbirinden farklı olmalı.";
  if (!choices.includes(normalize(item.teacher_answer)))
    return "Öğretmen yanıtı tek bir seçeneğin metniyle eşleşmeli.";
  return "";
}

export type Variant = {
  id: string;
  kind: Kind;
  label: string;
  intro: string;
  secondNote: string;
  items: Item[];
};

export type Finding = {
  message: string;
  severity: "info" | "warning" | "blocking";
  status: "OPEN" | "RESOLVED" | "ACKNOWLEDGED";
  variant_kind?: Kind;
  item_id?: string;
};

export type Generation = { variants: Variant[]; findings: Finding[] };

export function sourceBlocks(id: string, pages: Page[]): SourceBlockInput[] {
  const blocks: SourceBlockInput[] = [];
  for (const page of pages) {
    page.paragraphs.forEach((paragraph, index) => {
      const text = paragraph.trim();
      if (!text) return;
      blocks.push({
        id: `p${page.number}-b${index + 1}`,
        source_id: id,
        order: blocks.length + 1,
        text,
        page_number: page.number,
        included: true,
        teacher_confirmed: false,
      });
    });
  }
  return blocks;
}

export function generationRequest(id: string, pages: Page[], lesson: Lesson) {
  const standard: Supports = {
    short_sentences: false,
    wide_spacing: false,
    step_by_step: false,
    hints: false,
    glossary: false,
    second_language: false,
  };
  return {
    project_id: id,
    subject: lesson.subject,
    grade_level: lesson.grade_level,
    output_language: lesson.output_language,
    estimated_minutes: lesson.estimated_minutes,
    question_count: lesson.question_count,
    learning_goal: lesson.learning_goal,
    source_blocks: sourceBlocks(id, pages),
    support_preferences: { standard, supported: { ...lesson.supports } },
    second_language: lesson.second_language,
  };
}

function record(value: unknown, name: string): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error(`${name} bir JSON nesnesi olmalı.`);
  }
  return value as Record<string, unknown>;
}

function list(value: unknown, name: string, max: number, min = 0): unknown[] {
  if (!Array.isArray(value)) throw new Error(`${name} bir liste olmalı.`);
  if (value.length < min || value.length > max) {
    throw new Error(
      `${name} için kayıt sayısı ${min} ile ${max} arasında olmalı.`,
    );
  }
  return value;
}

function text(
  value: unknown,
  name: string,
  max: number,
  allowEmpty = false,
): string {
  if (typeof value !== "string" || (!allowEmpty && !value.trim())) {
    throw new Error(`${name} için geçerli bir metin gerekli.`);
  }
  if (Array.from(value).length > max) {
    throw new Error(`${name} en fazla ${max} karakter olabilir.`);
  }
  return value.trim();
}

function strings(value: unknown, name: string) {
  return list(value ?? [], name, 100).map((entry) => text(entry, name, 1500));
}

function kindOf(value: unknown): Kind {
  if (value !== "standard" && value !== "supported") {
    throw new Error("Sürüm türü standard veya supported olmalı.");
  }
  return value;
}

function uniqueId(value: unknown, name: string, seen: Set<string>): string {
  const id = text(value, name, 256);
  if (seen.has(id)) throw new Error(`${name} birden fazla kez kullanılmış.`);
  seen.add(id);
  return id;
}

function readItem(
  value: unknown,
  answers: Map<string, string>,
  ids: Set<string>,
  firstOrder: number,
) {
  const row = record(value, "Soru");
  const id = uniqueId(row.id, "Soru kimliği", ids);
  const order = row.order;
  if (
    typeof order !== "number" ||
    !Number.isSafeInteger(order) ||
    order < firstOrder
  ) {
    throw new Error(
      `Soru sırası ${firstOrder} veya daha büyük bir tam sayı olmalı.`,
    );
  }
  const item: Item = {
    id,
    prompt: text(row.prompt, "Soru metni", 1500),
    choices: strings(row.choices, "Seçenekler"),
    teacher_answer:
      text(row.teacher_answer ?? "", "Öğretmen yanıtı", 2500, true) ||
      answers.get(id) ||
      "",
    hints: strings(row.hints, "İpuçları"),
    step_guides: strings(row.step_guides, "Çözüm adımları"),
    glossary_terms: list(row.glossary_terms ?? [], "Sözlük", 100).map(
      (entry) => {
        const term = record(entry, "Sözlük maddesi");
        return {
          term: text(term.term, "Terim", 120),
          definition: text(term.definition, "Terim tanımı", 400),
        };
      },
    ),
    source_refs: list(row.source_refs ?? [], "Kaynaklar", 500).map((entry) => {
      const ref = record(entry, "Kaynak");
      return {
        source_id: text(ref.source_id, "Kaynak kimliği", 256),
        block_id: text(ref.block_id, "Paragraf kimliği", 256),
        ...(ref.excerpt == null
          ? {}
          : { excerpt: text(ref.excerpt, "Alıntı", 1200, true) }),
      };
    }),
  };
  const issue = choiceError(item);
  if (issue) throw new Error(issue);
  return { order, item };
}

function readFinding(value: unknown): Finding {
  const row = record(value, "Bulgu");
  const { severity = "warning", status = "OPEN" } = row;
  if (
    severity !== "info" &&
    severity !== "warning" &&
    severity !== "blocking"
  ) {
    throw new Error("Bulgunun önem düzeyi geçersiz.");
  }
  if (status !== "OPEN" && status !== "RESOLVED" && status !== "ACKNOWLEDGED") {
    throw new Error("Bulgunun durumu geçersiz.");
  }
  return {
    message: text(row.message, "Bulgu metni", 4000),
    severity,
    status,
    ...(row.variant_kind == null
      ? {}
      : { variant_kind: kindOf(row.variant_kind) }),
    ...(row.item_id == null
      ? {}
      : { item_id: text(row.item_id, "Bulgu soru kimliği", 256) }),
  };
}

export function parseGeneration(
  input: string,
  firstOrder: 0 | 1 = 1,
): Generation {
  if (typeof input !== "string" || input.length > 2_000_000) {
    throw new Error(
      "Üretim dosyası en fazla 2 milyon karakterlik JSON metni olmalı.",
    );
  }
  let data: unknown;
  try {
    data = JSON.parse(input.trim());
  } catch {
    throw new Error(
      "JSON okunamadı. Üretim sonucunun eksiksiz olduğunu kontrol edin.",
    );
  }
  const root = record(data, "Üretim sonucu");
  const {
    material_intros = {},
    second_language_notes = {},
    teacher_answer_keys = {},
    findings = [],
  } = root;
  const intros = record(material_intros, "Giriş metinleri");
  const notes = record(second_language_notes, "İkinci dil notları");
  const keys = record(teacher_answer_keys, "Yanıt anahtarları");
  const variants = new Set<string>();
  const kinds = new Set<Kind>();
  const items = new Set<string>();
  const result = list(root.variants, "Sürümler", 2, 1).map((entry): Variant => {
    const row = record(entry, "Sürüm");
    const id = uniqueId(row.id, "Sürüm kimliği", variants);
    const kind = kindOf(row.kind);
    if (kinds.has(kind)) throw new Error("Aynı sürüm türü iki kez eklenmiş.");
    kinds.add(kind);
    const answers = new Map<string, string>();
    for (const raw of list(keys[kind] ?? [], "Yanıt anahtarı", 40)) {
      const key = record(raw, "Yanıt anahtarı kaydı");
      const itemId = text(key.item_id, "Yanıt anahtarı soru kimliği", 256);
      if (answers.has(itemId))
        throw new Error("Aynı sorunun birden fazla yanıt anahtarı var.");
      answers.set(itemId, text(key.answer, "Yanıt", 1200));
    }
    return {
      id,
      kind,
      label: text(row.label, "Sürüm adı", 120),
      intro: text(intros[kind] ?? "", "Giriş metni", 1200, true),
      secondNote: text(notes[kind] ?? "", "İkinci dil notu", 800, true),
      items: list(row.items, "Sorular", 40, 1)
        .map((value) => readItem(value, answers, items, firstOrder))
        .sort((a, b) => a.order - b.order)
        .map(({ item }) => item),
    };
  });
  return {
    variants: result,
    findings: list(findings, "Bulgular", 1000).map(readFinding),
  };
}
