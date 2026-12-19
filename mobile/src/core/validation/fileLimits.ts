import type { AllowedSourceMime } from '../../domain/models';

export const MAX_SOURCE_FILE_BYTES = 10 * 1024 * 1024; // 10 MB
export const MAX_PAGES_PER_SELECTION = 5;

const ALLOWED_IMAGE_MIME_TYPES = new Set<string>([
  'image/jpeg',
  'image/jpg',
  'image/png',
  'image/webp',
]);

const ALLOWED_EXTENSIONS = new Set<string>(['jpg', 'jpeg', 'png', 'webp', 'pdf']);

export interface SelectedSourceFile {
  uri: string;
  name: string;
  mimeType?: string | null;
  sizeBytes?: number | null;
  pageCount?: number | null;
}

export interface FileValidationResult {
  valid: boolean;
  normalizedMime?: AllowedSourceMime;
  errorMessage?: string;
}

function getFileExtension(name: string): string {
  const parts = name.toLowerCase().split('.');
  return parts.length > 1 ? parts[parts.length - 1] : '';
}

export function normalizeSourceMime(
  mimeType?: string | null,
  filename?: string
): AllowedSourceMime | undefined {
  const normalized = mimeType?.toLowerCase().trim();
  if (normalized === 'image/jpg' || normalized === 'image/jpeg') return 'image/jpeg';
  if (normalized === 'image/png') return 'image/png';
  if (normalized === 'image/webp') return 'image/webp';
  if (normalized === 'application/pdf') return 'application/pdf';

  if (filename) {
    const ext = getFileExtension(filename);
    if (ext === 'jpg' || ext === 'jpeg') return 'image/jpeg';
    if (ext === 'png') return 'image/png';
    if (ext === 'webp') return 'image/webp';
    if (ext === 'pdf') return 'application/pdf';
  }
  return undefined;
}

/**
 * Validates a single selected source file against PAYDA V4 client-side rules:
 * - Allowed formats: JPG, PNG, WebP, PDF
 * - Max file size: 10 MB
 * - Max page count: 5 pages
 */
export function validateSingleSourceFile(file: SelectedSourceFile): FileValidationResult {
  const ext = getFileExtension(file.name);
  const normalizedMime = normalizeSourceMime(file.mimeType, file.name);

  if (
    !normalizedMime ||
    (!ALLOWED_IMAGE_MIME_TYPES.has(normalizedMime) && normalizedMime !== 'application/pdf') ||
    (ext && !ALLOWED_EXTENSIONS.has(ext))
  ) {
    return {
      valid: false,
      errorMessage:
        'Desteklenmeyen dosya türü. Yalnızca JPG, PNG, WebP görselleri veya PDF dosyaları yükleyebilirsiniz.',
    };
  }

  if (typeof file.sizeBytes === 'number' && file.sizeBytes > MAX_SOURCE_FILE_BYTES) {
    const mb = (file.sizeBytes / (1024 * 1024)).toFixed(1);
    return {
      valid: false,
      errorMessage: `Dosya boyutu ${mb} MB. Tek seferde en fazla 10 MB boyutunda dosya yükleyebilirsiniz.`,
    };
  }

  if (typeof file.pageCount === 'number' && file.pageCount > MAX_PAGES_PER_SELECTION) {
    return {
      valid: false,
      errorMessage: `Seçilen dosya ${file.pageCount} sayfa içeriyor. Seçim başına en fazla ${MAX_PAGES_PER_SELECTION} sayfa yüklenebilir.`,
    };
  }

  return {
    valid: true,
    normalizedMime,
  };
}

/**
 * Validates a multi-file selection (e.g. multiple gallery photos or pages)
 * ensuring total size <= 10 MB and total page count <= 5.
 */
export function validateSourceSelection(files: SelectedSourceFile[]): FileValidationResult {
  if (files.length === 0) {
    return { valid: false, errorMessage: 'En az bir dosya seçmelisiniz.' };
  }

  let totalBytes = 0;
  let totalPages = 0;

  for (const file of files) {
    const singleResult = validateSingleSourceFile(file);
    if (!singleResult.valid) {
      return singleResult;
    }
    totalBytes += file.sizeBytes ?? 0;
    totalPages += file.pageCount ?? 1;
  }

  if (totalPages > MAX_PAGES_PER_SELECTION) {
    return {
      valid: false,
      errorMessage: `Toplam ${totalPages} sayfa seçildi. Seçim başına en fazla ${MAX_PAGES_PER_SELECTION} sayfa ekleyebilirsiniz.`,
    };
  }

  if (totalBytes > MAX_SOURCE_FILE_BYTES) {
    const mb = (totalBytes / (1024 * 1024)).toFixed(1);
    return {
      valid: false,
      errorMessage: `Seçilen dosyaların toplam boyutu ${mb} MB. Maksimum 10 MB sınırını aşamazsınız.`,
    };
  }

  return {
    valid: true,
    normalizedMime: normalizeSourceMime(files[0].mimeType, files[0].name),
  };
}

/**
 * Estimates PDF page count from raw ASCII/Latin1 bytes by counting `/Type /Page` markers
 * when picker metadata does not provide page count.
 */
export function estimatePdfPageCountFromBytes(rawContent: string): number | undefined {
  const matches = rawContent.match(/\/Type\s*\/Page\b(?!s)/g);
  if (!matches || matches.length === 0) {
    return undefined;
  }
  return matches.length;
}
