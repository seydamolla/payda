export const languages = {
  tr: "Türkçe",
  en: "İngilizce",
  de: "Almanca",
  fr: "Fransızca",
  ar: "Arapça",
} as const;

export type Supports = {
  short_sentences: boolean;
  wide_spacing: boolean;
  step_by_step: boolean;
  hints: boolean;
  glossary: boolean;
  second_language: boolean;
};

export type Lesson = {
  subject: string;
  topic: string;
  grade_level: number;
  output_language: keyof typeof languages;
  second_language: keyof typeof languages;
  estimated_minutes: number;
  question_count: number;
  learning_goal: string;
  supports: Supports;
};

export const defaultLesson: Lesson = {
  subject: "",
  topic: "",
  grade_level: 5,
  output_language: "tr",
  second_language: "en",
  estimated_minutes: 25,
  question_count: 4,
  learning_goal: "",
  supports: {
    short_sentences: false,
    wide_spacing: false,
    step_by_step: false,
    hints: false,
    glossary: false,
    second_language: false,
  },
};

const between = (n: number, min: number, max: number) =>
  Number.isInteger(n) && n >= min && n <= max;

const knownLanguage = (key: string) =>
  Object.prototype.hasOwnProperty.call(languages, key);

export function lessonErrors(l: Lesson): Partial<Record<keyof Lesson, string>> {
  const errors: Partial<Record<keyof Lesson, string>> = {};
  if (!l.subject?.trim())
    errors.subject = "Ders seçin veya bir ders adı yazın.";
  else if (l.subject.length > 120)
    errors.subject = "Ders adı en fazla 120 karakter olabilir.";
  if (!between(l.grade_level, 1, 12))
    errors.grade_level = "1 ile 12 arasında bir sınıf seçin.";
  if (l.topic?.length > 200)
    errors.topic = "Konu en fazla 200 karakter olabilir.";
  if (!l.learning_goal || l.learning_goal.trim().length < 5)
    errors.learning_goal = "Öğrenme hedefini en az 5 karakterle açıklayın.";
  else if (l.learning_goal.length > 800)
    errors.learning_goal = "Öğrenme hedefi en fazla 800 karakter olabilir.";
  if (!knownLanguage(l.output_language))
    errors.output_language = "Etkinlik dilini seçin.";
  if (!between(l.estimated_minutes, 5, 180))
    errors.estimated_minutes =
      "Süre için 5 ile 180 arasında bir tam sayı girin.";
  if (!between(l.question_count, 1, 40))
    errors.question_count =
      "Soru sayısı için 1 ile 40 arasında bir tam sayı girin.";
  if (l.supports.second_language) {
    if (!knownLanguage(l.second_language))
      errors.second_language = "İkinci dili seçin.";
    else if (l.second_language === l.output_language)
      errors.second_language = "İkinci dil, etkinlik dilinden farklı olmalı.";
  }
  return errors;
}

export function lessonError(l: Lesson): string {
  return Object.values(lessonErrors(l))[0] ?? "";
}
