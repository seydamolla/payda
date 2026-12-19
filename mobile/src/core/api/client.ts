import { connectionHint, ENV, mobileServer } from '../config/env';
import { safeLogger } from '../logging/safeLogger';
import { mapHttpError, PaydaApiError } from './errors';

export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

export interface RequestOptions {
  method: HttpMethod;
  path: string;
  body?: Record<string, unknown>;
  formData?: FormData;
  baseRev?: number;
  timeoutMs?: number;
  headers?: Record<string, string>;
}

export interface ApiClientConfig {
  baseUrl: string;
  fetchImpl?: typeof fetch;
  timeoutMs?: number;
}

const MUTATION_METHODS = new Set<HttpMethod>(['POST', 'PUT', 'PATCH']);

export class PaydaApiClient {
  private readonly baseUrl: string;
  private readonly fetchImpl: typeof fetch;
  private readonly timeoutMs: number;

  constructor(config?: Partial<ApiClientConfig>) {
    this.baseUrl = (config?.baseUrl ?? ENV.apiBaseUrl).replace(/\/+$/, '');
    this.fetchImpl = config?.fetchImpl ?? fetch;
    this.timeoutMs = config?.timeoutMs ?? ENV.requestTimeoutMs;
  }

  /**
   * Central request executor:
   * - Enforces `base_rev` on every PUT/PATCH/POST mutation.
   * - Maps 409, 413, 422, 503 and network failures to user-friendly Turkish PaydaApiError.
   * - Never logs source text or sensitive payloads.
   */
  async request<T>(options: RequestOptions): Promise<T> {
    const { method, path, body, formData, baseRev, timeoutMs, headers } = options;

    if (!mobileServer(this.baseUrl)) {
      throw new PaydaApiError({
        code: 'WRONG_SERVICE',
        userMessage: 'Mobil API adresini kontrol edin. Örnek adres http://localhost:8000/api/v1',
        isRetryable: false,
      });
    }

    let finalBody: BodyInit | undefined;
    const requestHeaders: Record<string, string> = {
      Accept: 'application/json',
      ...headers,
    };

    if (MUTATION_METHODS.has(method)) {
      const resolvedBaseRev =
        typeof baseRev === 'number'
          ? baseRev
          : body && typeof body.base_rev === 'number'
            ? body.base_rev
            : undefined;

      if (typeof resolvedBaseRev !== 'number' || Number.isNaN(resolvedBaseRev)) {
        throw new PaydaApiError({
          code: 'MISSING_BASE_REV',
          isRetryable: false,
          userMessage:
            'Güvenlik kuralı: Değişiklik isteği temel sürüm (base_rev) olmadan gönderilemez.',
        });
      }

      if (formData) {
        if (!formData.has('base_rev')) {
          formData.append('base_rev', String(resolvedBaseRev));
        }
        finalBody = formData;
      } else {
        const jsonPayload = {
          ...(body ?? {}),
          base_rev: resolvedBaseRev,
        };
        requestHeaders['Content-Type'] = 'application/json';
        finalBody = JSON.stringify(jsonPayload);
      }
    } else if (body) {
      requestHeaders['Content-Type'] = 'application/json';
      finalBody = JSON.stringify(body);
    }

    const url = `${this.baseUrl}${path.startsWith('/') ? path : `/${path}`}`;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs ?? this.timeoutMs);

    safeLogger.info('API request started', {
      method,
      path,
      base_rev: baseRev ?? body?.base_rev,
    });

    try {
      // The server can change after reconnect. Check project reads and every write.
      if (method !== 'GET' || path === '/projects' || path.startsWith('/projects/')) {
        const probe = await this.fetchImpl(this.baseUrl + '/capabilities', {
          method: 'GET', headers: { Accept: 'application/json' }, signal: controller.signal,
        });
        if (probe.status >= 500) throw mapHttpError(probe.status, {});
        const info = probe.ok ? await probe.json().catch(() => null) : null;
        if (info?.service !== 'payda-mobile' || !Array.isArray(info.capabilities) ||
            !info.capabilities.includes('projects') || !info.capabilities.includes('sync-draft')) {
          throw new PaydaApiError({
            code: 'WRONG_SERVICE',
            userMessage: 'Mobil API doğrulanamadı. Bilgisayarda backend.api.main:app servisini başlatın. ' +
              'EXPO_PUBLIC_API_BASE_URL için mobil API adresini kullanın (varsayılan port 8000, yol /api/v1). ' +
              connectionHint(this.baseUrl),
          });
        }
      }
      const response = await this.fetchImpl(url, {
        method,
        headers: requestHeaders,
        body: finalBody,
        signal: controller.signal,
      });

      const rawText = await response.text();
      let parsedPayload: unknown = undefined;
      if (rawText) {
        try {
          parsedPayload = JSON.parse(rawText);
        } catch {
          parsedPayload = { detail: rawText };
        }
      }

      if (!response.ok) {
        const mapped = mapHttpError(response.status, parsedPayload);
        safeLogger.warn('API request failed', {
          method,
          path,
          status: response.status,
          code: mapped.code,
        });
        throw mapped;
      }

      safeLogger.info('API request succeeded', {
        method,
        path,
        status: response.status,
      });

      return (parsedPayload ?? ({} as T)) as T;
    } catch (err) {
      if (err instanceof PaydaApiError) {
        throw err;
      }
      const isAbort = err instanceof Error && err.name === 'AbortError';
      safeLogger.warn('API network failure', {
        method,
        path,
        aborted: isAbort,
      });
      throw new PaydaApiError({
        code: 'NETWORK_UNAVAILABLE',
        isRetryable: true,
        causeMessage: err instanceof Error ? err.message : 'Network error',
        userMessage: connectionHint(this.baseUrl) + " " + (isAbort
          ? 'Sunucu yanıt vermedi (zaman aşımı). Değişiklikleriniz yerel taslak olarak korunur; bağlantı sağlandığında güncel sürümle karşılaştırabilirsiniz.'
          : 'Sunucuya erişilemiyor. Çevrimdışı taslak olarak çalışmaya devam edebilirsiniz; ancak onaylama işlemi yalnızca çevrimiçi ve sunucu sürümüyle eşitken yapılabilir.'),
      });
    } finally {
      clearTimeout(timer);
    }
  }
}

export const defaultApiClient = new PaydaApiClient();
