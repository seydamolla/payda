import type { CheckSummary } from '../../domain/models';

/**
 * PAYDA V4 Privacy & Terminology Guard:
 * - No student names, diagnoses, BEP labels, or parent phone numbers.
 * - Outputs must not use stigmatizing or misleading terms ("kolay", "BEP", diagnosis codes).
 * - Never claim "yüzde yüz doğru" / "%100 doğru"; always report exact check counts.
 */

const FORBIDDEN_TERM_PATTERNS: { label: string; regex: RegExp }[] = [
  { label: 'kolay', regex: /\bkolay\b/i },
  { label: 'BEP', regex: /\bbep\b/i },
  { label: 'tanı kodu (ICD/F-kodu)', regex: /\b[Ff]\d{2}(?:\.\d+)?\b/ },
  { label: 'yüzde yüz doğru', regex: /yüzde\s*yüz\s*doğru|%100\s*doğru/i },
];

export function findForbiddenTerms(text: string): string[] {
  if (!text.trim()) return [];
  const hits: string[] = [];
  for (const rule of FORBIDDEN_TERM_PATTERNS) {
    if (rule.regex.test(text)) {
      hits.push(rule.label);
    }
  }
  return hits;
}

export function formatCheckSummaryText(checks?: CheckSummary): string {
  if (!checks) {
    return 'Henüz doğrulama kontrolü çalıştırılmadı.';
  }
  const parts = [`${checks.passed_count} kontrol geçti`];
  if (checks.pending_teacher_review_count > 0) {
    parts.push(`${checks.pending_teacher_review_count} alan öğretmen incelemesi bekliyor`);
  }
  if (checks.failed_count > 0) {
    parts.push(`${checks.failed_count} kontrol uyarı verdi`);
  }
  return parts.join(', ');
}

export const PRIVACY_NOTICE_TEXT =
  'Gizlilik Kuralı: Öğrenci adı, tanı bilgisi, BEP raporu veya veli telefonu girmeyin; görsellerdeki kişisel notları yüklemeden önce kırpın.';
