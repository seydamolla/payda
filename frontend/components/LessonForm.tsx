"use client";

import { useId, useState } from "react";
import {
  languages,
  lessonErrors,
  type Lesson,
  type Supports,
} from "../lib/lesson";
import "../styles/lesson.css";

const subjects = [
  "Türkçe",
  "Matematik",
  "Fen Bilimleri",
  "Sosyal Bilgiler",
  "Hayat Bilgisi",
  "İngilizce",
  "Türk Dili ve Edebiyatı",
  "Tarih",
  "Coğrafya",
  "Fizik",
  "Kimya",
  "Biyoloji",
  "Görsel Sanatlar",
  "Müzik",
  "Bilişim Teknolojileri",
];

const supports: [keyof Supports, string][] = [
  ["short_sentences", "Kısa cümleler"],
  ["wide_spacing", "Geniş satır aralığı"],
  ["step_by_step", "Adım adım yönergeler"],
  ["hints", "İpuçları"],
  ["glossary", "Kavram sözlüğü"],
  ["second_language", "İkinci dil desteği"],
];

export function LessonForm({
  value,
  onChange,
}: {
  value: Lesson;
  onChange: (next: Lesson) => void;
}) {
  const id = useId();
  const [custom, setCustom] = useState(false);
  const [touched, setTouched] = useState<
    Partial<Record<keyof Lesson, boolean>>
  >({});
  const customSubject =
    custom || (!!value.subject && !subjects.includes(value.subject));
  const errors = lessonErrors(value);
  const edit = (changes: Partial<Lesson>) => onChange({ ...value, ...changes });

  function field(key: keyof Lesson) {
    const invalid =
      !!errors[key] &&
      (touched[key] || !["subject", "learning_goal"].includes(key));
    const name = id + "-" + key;
    return {
      props: {
        id: name,
        "aria-invalid": invalid,
        "aria-describedby": invalid ? name + "-error" : undefined,
        onBlur: () => setTouched((previous) => ({ ...previous, [key]: true })),
      },
      error: invalid && (
        <small id={name + "-error"} role="alert">
          {errors[key]}
        </small>
      ),
    };
  }

  function language(key: "output_language" | "second_language", label: string) {
    const { props, error } = field(key);
    return (
      <div className="lf-field">
        <label htmlFor={props.id}>{label}</label>
        <select
          {...props}
          value={value[key]}
          onChange={(event) => edit({ [key]: event.target.value })}
        >
          {Object.entries(languages).map(([code, text]) => (
            <option key={code} value={code}>
              {text}
            </option>
          ))}
        </select>
        {error}
      </div>
    );
  }

  function numberField(
    key: "question_count" | "estimated_minutes",
    label: string,
    min: number,
    max: number,
  ) {
    const { props, error } = field(key);
    return (
      <div className="lf-field">
        <label htmlFor={props.id}>{label}</label>
        <input
          {...props}
          type="number"
          inputMode="numeric"
          required
          min={min}
          max={max}
          value={Number.isFinite(value[key]) ? value[key] : ""}
          onChange={(event) => edit({ [key]: event.target.valueAsNumber })}
        />
        {error}
      </div>
    );
  }

  const subject = field("subject");
  const grade = field("grade_level");
  const topic = field("topic");
  const goal = field("learning_goal");
  return (
    <div className="payda-lesson">
      <div className="lf-pair">
        <div className="lf-field">
          <label htmlFor={id + "-course"}>Ders</label>
          <select
            {...(customSubject ? {} : subject.props)}
            id={id + "-course"}
            required
            value={customSubject ? "other" : value.subject}
            onChange={(event) => {
              const next = event.target.value;
              setCustom(next === "other");
              edit({ subject: next === "other" ? "" : next });
            }}
          >
            <option value="">Ders seçin</option>
            {subjects.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
            <option value="other">Diğer</option>
          </select>
          {customSubject && (
            <>
              <label htmlFor={subject.props.id}>Ders adı</label>
              <input
                {...subject.props}
                required
                maxLength={120}
                value={value.subject}
                onChange={(event) => edit({ subject: event.target.value })}
              />
            </>
          )}
          {subject.error}
        </div>
        <div className="lf-field">
          <label htmlFor={grade.props.id}>Sınıf</label>
          <select
            {...grade.props}
            value={value.grade_level}
            onChange={(event) =>
              edit({ grade_level: Number(event.target.value) })
            }
          >
            {Array.from({ length: 12 }, (_, i) => (
              <option key={i} value={i + 1}>
                {i + 1}. sınıf
              </option>
            ))}
          </select>
          {grade.error}
        </div>
      </div>
      <div className="lf-field">
        <label htmlFor={topic.props.id}>
          Konu <span aria-hidden="true">(isteğe bağlı)</span>
        </label>
        <input
          {...topic.props}
          maxLength={200}
          value={value.topic}
          placeholder="Örn. Su döngüsü"
          onChange={(event) => edit({ topic: event.target.value })}
        />
        {topic.error}
      </div>
      <div className="lf-field">
        <label htmlFor={goal.props.id}>Öğrenme hedefi</label>
        <textarea
          {...goal.props}
          required
          minLength={5}
          maxLength={800}
          rows={3}
          placeholder="Örn. Öğrenci su döngüsünün aşamalarını kendi sözleriyle açıklar."
          value={value.learning_goal}
          onChange={(event) => edit({ learning_goal: event.target.value })}
        />
        {goal.error}
      </div>
      <div className="lf-numbers">
        {language("output_language", "Etkinlik dili")}
        {numberField("estimated_minutes", "Süre (dakika)", 5, 180)}
        {numberField("question_count", "Soru sayısı", 1, 40)}
      </div>
      <fieldset>
        <legend>Öğrenme destekleri</legend>
        <div className="lf-options">
          {supports.map(([key, text]) => (
            <label key={key}>
              <input
                type="checkbox"
                checked={value.supports[key]}
                onChange={(event) =>
                  edit({
                    supports: {
                      ...value.supports,
                      [key]: event.target.checked,
                    },
                  })
                }
              />
              {text}
            </label>
          ))}
        </div>
      </fieldset>
      {value.supports.second_language &&
        language("second_language", "İkinci dil")}
    </div>
  );
}
