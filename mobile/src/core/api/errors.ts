export type ApiErrorCode =
  | 'WRONG_SERVICE'
  | 'REVISION_CONFLICT'
  | 'PAYLOAD_TOO_LARGE'
  | 'VALIDATION_OR_CONTENT_BLOCK'
  | 'SERVICE_UNAVAILABLE'
  | 'NETWORK_UNAVAILABLE'
  | 'MISSING_BASE_REV'
  | 'OFFLINE_APPROVE_FORBIDDEN'
  | 'HTTP_ERROR';

export interface FieldValidationDetail {
  field: string;
  message: string;
}

export class PaydaApiError extends Error {
  readonly code: ApiErrorCode;
  readonly status?: number;
  readonly userMessage: string;
  readonly serverRev?: number;
  readonly fieldErrors?: FieldValidationDetail[];
  readonly isRetryable: boolean;

  constructor(params: {
    code: ApiErrorCode;
    userMessage: string;
    status?: number;
    serverRev?: number;
    fieldErrors?: FieldValidationDetail[];
    isRetryable?: boolean;
    causeMessage?: string;
  }) {
    super(params.causeMessage || params.userMessage);
    this.name = 'PaydaApiError';
    this.code = params.code;
    this.status = params.status;
    this.userMessage = params.userMessage;
    this.serverRev = params.serverRev;
    this.fieldErrors = params.fieldErrors;
    this.isRetryable = params.isRetryable ?? false;
  }
}

interface FastApiDetailItem {
  loc?: (string | number)[];
  msg?: string;
  type?: string;
}

function parseServerRev(payload: unknown): number | undefined {
  if (!payload || typeof payload !== 'object') return undefined;
  const obj = payload as Record<string, unknown>;
  if (typeof obj.current_rev === 'number') return obj.current_rev;
  if (typeof obj.server_rev === 'number') return obj.server_rev;
  if (obj.detail && typeof obj.detail === 'object') {
    const detail = obj.detail as Record<string, unknown>;
    if (typeof detail.current_rev === 'number') return detail.current_rev;
    if (typeof detail.server_rev === 'number') return detail.server_rev;
  }
  return undefined;
}

function parseValidationDetails(payload: unknown): {
  summary?: string;
  fieldErrors: FieldValidationDetail[];
} {
  if (!payload || typeof payload !== 'object') {
    return { fieldErrors: [] };
  }
  const obj = payload as Record<string, unknown>;
  const detail = obj.detail ?? obj.message;

  if (typeof detail === 'string') {
    return { summary: detail, fieldErrors: [] };
  }

  if (Array.isArray(detail)) {
    const fieldErrors: FieldValidationDetail[] = [];
    for (const item of detail as FastApiDetailItem[]) {
      const loc = Array.isArray(item.loc)
        ? item.loc.filter((seg) => seg !== 'body').join('.')
        : 'alan';
      if (item.msg) {
        fieldErrors.push({ field: loc || 'alan', message: item.msg });
      }
    }
    return {
      summary: fieldErrors.map((f) => `${f.field}: ${f.message}`).join(' • '),
      fieldErrors,
    };
  }

  if (detail && typeof detail === 'object') {
    const dObj = detail as Record<string, unknown>;
    if (typeof dObj.message === 'string') {
      return { summary: dObj.message, fieldErrors: [] };
    }
    if (typeof dObj.reason === 'string') {
      return { summary: dObj.reason, fieldErrors: [] };
    }
  }

  return { fieldErrors: [] };
}

export function mapHttpError(status: number, payload: unknown): PaydaApiError {
  switch (status) {
    case 409: {
      const serverRev = parseServerRev(payload);
      const revSuffix =
        typeof serverRev === 'number' ? ` (Sunucudaki güncel sürüm: rev ${serverRev})` : '';
      return new PaydaApiError({
        code: 'REVISION_CONFLICT',
        status: 409,
        serverRev,
        isRetryable: false,
        userMessage:
          `Eşzamanlı sürüm çakışması: Çalışma sunucuda başka bir işlemle güncellenmiş${revSuffix}. ` +
          'Devam etmeden önce sunucudaki güncel sürümü yükleyip taslağınızla karşılaştırın.',
      });
    }

    case 413:
      return new PaydaApiError({
        code: 'PAYLOAD_TOO_LARGE',
        status: 413,
        isRetryable: false,
        userMessage:
          'Dosya boyutu izin verilen sınırı (10 MB) aşıyor. Lütfen görselleri kırpın/küçültün veya en fazla 5 sayfalık bir PDF yükleyin.',
      });

    case 422: {
      const parsed = parseValidationDetails(payload);
      const detailText = parsed.summary ? ` (${parsed.summary})` : '';
      return new PaydaApiError({
        code: 'VALIDATION_OR_CONTENT_BLOCK',
        status: 422,
        fieldErrors: parsed.fieldErrors,
        isRetryable: false,
        userMessage:
          `Gönderilen veride geçersiz alan veya içerik kuralı engeli var${detailText}. ` +
          'Lütfen girdiğiniz alanları ve kurallara uygunluğu kontrol edin.',
      });
    }

    case 503:
      return new PaydaApiError({
        code: 'SERVICE_UNAVAILABLE',
        status: 503,
        isRetryable: true,
        userMessage:
          'Üretim modeli veya sunucu servisi şu anda kullanılamıyor (503). ' +
          'Çalışmanız yerel taslak olarak korundu; kısa bir süre sonra yeniden deneyebilirsiniz.',
      });

    default: {
      const parsed = parseValidationDetails(payload);
      return new PaydaApiError({
        code: 'HTTP_ERROR',
        status,
        isRetryable: status >= 500,
        userMessage:
          parsed.summary ||
          `Sunucu isteği tamamlayamadı (Hata kodu: ${status}). Lütfen tekrar deneyin.`,
      });
    }
  }
}

export function isPaydaApiError(err: unknown): err is PaydaApiError {
  return err instanceof PaydaApiError;
}
