const DEFAULT_API_BASE_URL = 'http://localhost:8000/api/v1';

export const ENV = {
  apiBaseUrl:
    (typeof process !== 'undefined' && process.env?.EXPO_PUBLIC_API_BASE_URL) ||
    DEFAULT_API_BASE_URL,
  requestTimeoutMs: 25_000,
  jobPollIntervalMs: 1_500,
} as const;
