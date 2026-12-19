/**
 * Privacy-safe logger.
 * Rule: Never write raw source text, extracted blocks, or sensitive PII fields to logs.
 */

const REDACTED_KEYS = new Set([
  'text',
  'raw_text',
  'source_text',
  'blocks',
  'content',
  'excerpt',
  'source_refs',
  'student_name',
  'diagnosis',
  'parent_phone',
  'report',
  'token',
  'authorization',
]);

function sanitizeLogPayload(value: unknown, depth = 0): unknown {
  if (depth > 4) {
    return '[depth-limit]';
  }
  if (value === null || value === undefined) {
    return value;
  }
  if (typeof value === 'string') {
    return value.length > 240 ? `${value.slice(0, 240)}…[truncated]` : value;
  }
  if (typeof value !== 'object') {
    return value;
  }
  if (Array.isArray(value)) {
    return value.slice(0, 20).map((item) => sanitizeLogPayload(item, depth + 1));
  }

  const out: Record<string, unknown> = {};
  for (const [key, entry] of Object.entries(value as Record<string, unknown>)) {
    if (REDACTED_KEYS.has(key.toLowerCase())) {
      out[key] = '[REDACTED]';
    } else {
      out[key] = sanitizeLogPayload(entry, depth + 1);
    }
  }
  return out;
}

export const safeLogger = {
  info(message: string, meta?: Record<string, unknown>): void {
    if (__DEV_FLAG__) {
      console.info(`[PAYDA] ${message}`, meta ? sanitizeLogPayload(meta) : '');
    }
  },
  warn(message: string, meta?: Record<string, unknown>): void {
    console.warn(`[PAYDA] ${message}`, meta ? sanitizeLogPayload(meta) : '');
  },
  error(message: string, meta?: Record<string, unknown>): void {
    console.error(`[PAYDA] ${message}`, meta ? sanitizeLogPayload(meta) : '');
  },
  sanitizeForTest: sanitizeLogPayload,
};

const __DEV_FLAG__ = typeof __DEV__ !== 'undefined' ? __DEV__ : true;
