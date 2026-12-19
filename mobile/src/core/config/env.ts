const DEFAULT_API_BASE_URL = 'http://localhost:8000/api/v1';

export const ENV = {
  apiBaseUrl:
    (typeof process !== 'undefined' && process.env && process.env.EXPO_PUBLIC_API_BASE_URL?.trim()) ||
    DEFAULT_API_BASE_URL,
  requestTimeoutMs: 25_000,
  jobPollIntervalMs: 1_500,
} as const;

export function connectionHint(baseUrl: string): string {
  const local = /^https?:\/\/(?:localhost|127\.0\.0\.1|\[::1\])(?::(\d+))?(?:\/|$)/i.exec(baseUrl);
  if (!local) return 'Mobil sunucu adresini ve bağlantıyı kontrol edin.';
  const port = local[1] ?? (baseUrl.startsWith('https:') ? '443' : '80');
  return 'Bu adres cihazın kendisine bağlanır. Bilgisayarda mobil sunucuyu başlatın. ' +
    'USB ile bağlı Android telefon veya emülatör için bilgisayarda ' +
    `adb reverse tcp:${port} tcp:${port} çalıştırın. iOS simülatöründe yerel sunucuyu kontrol edin.`;
}

// Keep credentials, query strings and fragments out of the connection label.
export function mobileServer(baseUrl: string): string | null {
  try {
    const url = new URL(baseUrl);
    if (!['http:', 'https:'].includes(url.protocol) || !url.hostname ||
        url.username || url.password || url.search || url.hash ||
        !url.pathname.replace(/\/+$/, '').endsWith('/api/v1')) return null;
    return url.host;
  } catch {
    return null;
  }
}
