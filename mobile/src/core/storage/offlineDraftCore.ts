import { PaydaApiError } from '../api/errors';
import type { OfflineDraft, Project } from '../../domain/models';

const DRAFT_PREFIX = 'payda_v4:draft:';
const RECENT_SUBJECTS_KEY = 'payda_v4:recent_subjects';
const ACTIVE_PROJECT_ID_KEY = 'payda_v4:active_project_id';
const MAX_RECENT_SUBJECTS = 8;
const LOCAL_PROJECT_PREFIX = 'local-';

export function isLocalOnlyProjectId(projectId: string | null | undefined): boolean {
  return typeof projectId === 'string' && projectId.startsWith(LOCAL_PROJECT_PREFIX);
}

export interface KeyValueStorage {
  getItem(key: string): Promise<string | null>;
  setItem(key: string, value: string): Promise<void>;
  removeItem(key: string): Promise<void>;
}

export interface DraftReconciliationResult {
  status: 'MATCHED' | 'CONFLICT';
  localBaseRev: number;
  serverRev: number;
  canProceedToOnlineSync: boolean;
  message: string;
}

export function reconcileDraftWithServer(
  draft: OfflineDraft,
  serverProject: Project
): DraftReconciliationResult {
  if (draft.base_rev === serverProject.rev) {
    return {
      status: 'MATCHED',
      localBaseRev: draft.base_rev,
      serverRev: serverProject.rev,
      canProceedToOnlineSync: true,
      message: `Yerel taslak sunucu sürümüyle uyumlu (rev ${serverProject.rev}). Değişiklikler gönderilebilir.`,
    };
  }

  return {
    status: 'CONFLICT',
    localBaseRev: draft.base_rev,
    serverRev: serverProject.rev,
    canProceedToOnlineSync: false,
    message:
      `Sürüm uyuşmazlığı: Yerel taslak rev ${draft.base_rev} üzerine kurulu, ancak sunucuda güncel sürüm rev ${serverProject.rev}. ` +
      'Onay veya kayıt öncesi sunucudaki güncel sürümü yüklemeniz gerekir.',
  };
}

/**
 * Enforces the strict rule: offline drafts can NEVER execute approve.
 */
export function assertApproveAllowed(params: {
  isOfflineMode: boolean;
  hasUnsyncedDraft: boolean;
  localBaseRev: number;
  serverRev?: number;
}): void {
  if (params.isOfflineMode) {
    throw new PaydaApiError({
      code: 'OFFLINE_APPROVE_FORBIDDEN',
      isRetryable: true,
      userMessage:
        'Yerel (çevrimdışı) taslaklar onay yetkisi taşımaz. Onay için internet bağlantısı gerekir ve sunucudaki güncel sürümle eşitlik doğrulanmalıdır.',
    });
  }

  if (params.hasUnsyncedDraft) {
    throw new PaydaApiError({
      code: 'OFFLINE_APPROVE_FORBIDDEN',
      isRetryable: false,
      userMessage:
        'Senkronize edilmemiş yerel taslak değişiklikleri varken onay verilemez. Önce değişiklikleri sunucuyla eşitleyin.',
    });
  }

  if (typeof params.serverRev === 'number' && params.serverRev !== params.localBaseRev) {
    throw new PaydaApiError({
      code: 'REVISION_CONFLICT',
      status: 409,
      serverRev: params.serverRev,
      isRetryable: false,
      userMessage:
        `Onay engellendi: Yerel sürüm (rev ${params.localBaseRev}) sunucu sürümüyle (rev ${params.serverRev}) eşleşmiyor.`,
    });
  }
}

export class OfflineDraftStore {
  private readonly storage: KeyValueStorage;

  constructor(storage: KeyValueStorage) {
    this.storage = storage;
  }

  async saveDraft(project: Project, baseRev: number, pendingNote?: string): Promise<OfflineDraft> {
    const draft: OfflineDraft = {
      project_id: project.id,
      base_rev: baseRev,
      is_dirty: true,
      can_approve: false,
      project_snapshot: project,
      pending_note: pendingNote,
      saved_at: new Date().toISOString(),
    };
    await this.storage.setItem(`${DRAFT_PREFIX}${project.id}`, JSON.stringify(draft));
    await this.storage.setItem(ACTIVE_PROJECT_ID_KEY, project.id);
    return draft;
  }

  async getDraft(projectId: string): Promise<OfflineDraft | null> {
    const raw = await this.storage.getItem(`${DRAFT_PREFIX}${projectId}`);
    if (!raw) return null;
    try {
      const parsed = JSON.parse(raw) as OfflineDraft;
      return {
        ...parsed,
        can_approve: false,
      };
    } catch {
      return null;
    }
  }

  async clearDraft(projectId: string): Promise<void> {
    await this.storage.removeItem(`${DRAFT_PREFIX}${projectId}`);
  }

  async getActiveProjectId(): Promise<string | null> {
    return this.storage.getItem(ACTIVE_PROJECT_ID_KEY);
  }

  async setActiveProjectId(projectId: string | null): Promise<void> {
    if (!projectId) {
      await this.storage.removeItem(ACTIVE_PROJECT_ID_KEY);
      return;
    }
    await this.storage.setItem(ACTIVE_PROJECT_ID_KEY, projectId);
  }

  async getRecentSubjects(): Promise<string[]> {
    const raw = await this.storage.getItem(RECENT_SUBJECTS_KEY);
    if (!raw) return ['Matematik', 'Türkçe', 'Fen Bilimleri', 'Sosyal Bilgiler'];
    try {
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed.filter((s) => typeof s === 'string') : [];
    } catch {
      return [];
    }
  }

  async addRecentSubject(subject: string): Promise<string[]> {
    const trimmed = subject.trim();
    if (!trimmed) return this.getRecentSubjects();
    const existing = await this.getRecentSubjects();
    const updated = [
      trimmed,
      ...existing.filter((item) => item.toLowerCase() !== trimmed.toLowerCase()),
    ].slice(0, MAX_RECENT_SUBJECTS);
    await this.storage.setItem(RECENT_SUBJECTS_KEY, JSON.stringify(updated));
    return updated;
  }
}
