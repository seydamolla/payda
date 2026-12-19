import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { ENV } from '../../core/config/env';
import { CreateProjectPayload, paydaApi, UploadFileSourcePayload } from '../../core/api/endpoints';
import { isPaydaApiError, PaydaApiError } from '../../core/api/errors';
import { safeLogger } from '../../core/logging/safeLogger';
import {
  assertApproveAllowed,
  isLocalOnlyProjectId,
  offlineDraftStore,
  reconcileDraftWithServer,
} from '../../core/storage/offlineDraftStore';
import type {
  Block,
  ExportArtifact,
  ExportKind,
  FindingStatus,
  Job,
  OfflineDraft,
  Project,
  VariantKind,
  VariantSupportConfig,
} from '../../domain/models';

export const DEFAULT_SUPPORT_CONFIG: Record<VariantKind, VariantSupportConfig> = {
  standard: {
    short_sentences: false,
    wide_spacing: false,
    step_by_step: false,
    hints: false,
    glossary: false,
    second_language: false,
  },
  supported: {
    short_sentences: true,
    wide_spacing: true,
    step_by_step: true,
    hints: true,
    glossary: false,
    second_language: false,
  },
};

interface ProjectWorkflowContextValue {
  project: Project | null;
  recentProjects: Project[];
  pendingProjects: Project[];
  recentSubjects: string[];
  offlineDraft: OfflineDraft | null;
  isOfflineMode: boolean;
  isLoading: boolean;
  activeJob: Job | null;
  exportsHistory: ExportArtifact[];
  lastError: PaydaApiError | string | null;
  clearError: () => void;
  refreshProjectsList: () => Promise<void>;
  loadProjectById: (projectId: string) => Promise<Project | null>;
  createNewProject: (payload: CreateProjectPayload) => Promise<Project | null>;
  createSampleProject: (sample: {
    project: CreateProjectPayload;
    sampleText: string;
  }) => Promise<Project | null>;
  deleteCurrentProject: () => Promise<boolean>;
  addTextSource: (text: string) => Promise<boolean>;
  uploadFileSource: (payload: Omit<UploadFileSourcePayload, 'base_rev'>) => Promise<boolean>;
  saveSourceBlocks: (
    sourceId: string,
    blocks: Pick<Block, 'id' | 'text' | 'order' | 'included' | 'teacher_confirmed'>[]
  ) => Promise<boolean>;
  saveGoalsAndGenerate: (params: {
    learning_goal: string;
    support_preferences: Record<VariantKind, VariantSupportConfig>;
    regenerate_item_id?: string;
    variant_kind?: VariantKind;
  }) => Promise<boolean>;
  updateRevisionItem: (params: {
    variant_kind: VariantKind;
    item_id: string;
    prompt?: string;
    choices?: string[];
    teacher_answer?: string;
    is_locked?: boolean;
  }) => Promise<boolean>;
  runChecks: () => Promise<boolean>;
  reviewFinding: (
    findingId: string,
    status: Exclude<FindingStatus, 'OPEN'>,
    rationale: string
  ) => Promise<boolean>;
  approveProject: () => Promise<boolean>;
  createExport: (params: {
    kind: ExportKind;
    variant_kind?: VariantKind;
    copy_count?: number;
    preview_confirmed: boolean;
  }) => Promise<ExportArtifact | null>;
  syncLatestFromServer: () => Promise<void>;
  compareDraft: () => Promise<void>;
  saveDraftCopy: () => Promise<void>;
  comparison: Project | null;
  resetWorkspace: () => void;
}

const ProjectWorkflowContext = createContext<ProjectWorkflowContextValue | null>(null);

export function ProjectWorkflowProvider({ children }: { children: React.ReactNode }) {
  const [project, setProject] = useState<Project | null>(null);
  const [comparison, setComparison] = useState<Project | null>(null);
  const [pendingProjects, setPendingProjects] = useState<Project[]>([]);
  const [recentProjects, setRecentProjects] = useState<Project[]>([]);
  const [recentSubjects, setRecentSubjects] = useState<string[]>([]);
  const [offlineDraft, setOfflineDraft] = useState<OfflineDraft | null>(null);
  const [isOfflineMode, setIsOfflineMode] = useState<boolean>(false);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [activeJob, setActiveJob] = useState<Job | null>(null);
  const [exportsHistory, setExportsHistory] = useState<ExportArtifact[]>([]);
  const [lastError, setLastError] = useState<PaydaApiError | string | null>(null);

  const clearError = useCallback(() => setLastError(null), []);

  useEffect(() => {
    void (async () => {
      const subjects = await offlineDraftStore.getRecentSubjects();
      setRecentSubjects(subjects);
      const activeId = await offlineDraftStore.getActiveProjectId();
      if (activeId) {
        const draft = await offlineDraftStore.getDraft(activeId);
        if (draft) {
          setOfflineDraft(draft);
          setProject(draft.project_snapshot);
        }
      }
    })();
  }, []);

  const handleApiFailure = useCallback(
    async (err: unknown, fallbackDraftProject?: Project, note?: string) => {
      if (isPaydaApiError(err)) {
        setLastError(err);
        if (err.code === 'NETWORK_UNAVAILABLE' || err.code === 'SERVICE_UNAVAILABLE' || err.code === 'REVISION_CONFLICT') {
          if (err.code === 'NETWORK_UNAVAILABLE') {
            setIsOfflineMode(true);
          }
          if (fallbackDraftProject) {
            const previous = await offlineDraftStore.getDraft(fallbackDraftProject.id);
            if (previous && (previous.base_rev !== fallbackDraftProject.rev ||
                previous.project_snapshot.updated_at !== project?.updated_at)) {
              setLastError('Daha yeni bir yerel taslak var. Kaydınızı korumak için projeyi yeniden açın.');
              return;
            }
            const saved = await offlineDraftStore.saveDraft(
              fallbackDraftProject,
              fallbackDraftProject.rev,
              note
            );
            setOfflineDraft(saved);
            setProject(fallbackDraftProject);
          }
        }
      } else {
        setLastError(err instanceof Error ? err.message : 'Beklenmeyen bir hata oluştu.');
      }
    },
    [project]
  );

  const refreshProjectsList = useCallback(async () => {
    setIsLoading(true);
    try {
      const drafts = await offlineDraftStore.listPending();
      setPendingProjects(drafts.map(d => d.project_snapshot));
      const list = await paydaApi.listProjects();
      setRecentProjects(list);
      setIsOfflineMode(false);
    } catch (err) {
      await handleApiFailure(err);
    } finally {
      setIsLoading(false);
    }
  }, [handleApiFailure]);

  const loadProjectById = useCallback(
    async (projectId: string): Promise<Project | null> => {
      if (isLocalOnlyProjectId(projectId)) {
        const localDraft = await offlineDraftStore.getDraft(projectId);
        if (localDraft) {
          setProject(localDraft.project_snapshot);
          setOfflineDraft(localDraft);
          await offlineDraftStore.setActiveProjectId(projectId);
          return localDraft.project_snapshot;
        }
        setLastError('Yerel taslak bulunamadı.');
        return null;
      }

      setIsLoading(true);
      setLastError(null);
      try {
        const serverProject = await paydaApi.getProject(projectId);
        setIsOfflineMode(false);

        const existingDraft = await offlineDraftStore.getDraft(projectId);
        if (existingDraft) {
          const check = reconcileDraftWithServer(existingDraft, serverProject);
          if (check.status === 'CONFLICT') {
            setComparison(serverProject);
            setLastError(check.message);
          }
          setOfflineDraft(existingDraft);
          setProject(existingDraft.project_snapshot);
          await offlineDraftStore.setActiveProjectId(projectId);
          return existingDraft.project_snapshot;
        }

        setOfflineDraft(null);
        setProject(serverProject);
        await offlineDraftStore.setActiveProjectId(serverProject.id);
        return serverProject;
      } catch (err) {
        const fallbackDraft = await offlineDraftStore.getDraft(projectId);
        if (fallbackDraft) {
          setProject(fallbackDraft.project_snapshot);
          setOfflineDraft(fallbackDraft);
          await offlineDraftStore.setActiveProjectId(projectId);
        }
        await handleApiFailure(err);
        return fallbackDraft?.project_snapshot ?? null;
      } finally {
        setIsLoading(false);
      }
    },
    [handleApiFailure]
  );

  const compareDraft = async () => {
    if (!project) return;
    setComparison(null);
    try {
      setComparison(await paydaApi.getProject(project.id));
    } catch (error) {
      await handleApiFailure(error);
    }
  };

  const saveDraftCopy = async () => {
    if (!project || offlineDraft?.project_id !== project.id) return;
    try {
      const copy = await offlineDraftStore.saveConflictCopy(project);
      setProject(copy.project_snapshot);
      setOfflineDraft(copy);
      setComparison(null);
      setLastError(null);
    } catch (error) {
      await handleApiFailure(error);
    }
  };

  useEffect(() => { setComparison(null); }, [project?.id]);

  const flushDraft = useCallback(async (current: Project): Promise<Project> => {
    const synced = await offlineDraftStore.syncPending(current, offlineDraft, paydaApi.syncDraft);
    if (synced !== current) {
      setProject(synced);
      setOfflineDraft(null);
      setIsOfflineMode(false);
    }
    return synced;
  }, [offlineDraft]);

  const syncLatestFromServer = useCallback(async () => {
    if (!project) return;
    setIsLoading(true);
    setLastError(null);
    try {
      const synced = await flushDraft(project);
      if (synced === project) await loadProjectById(project.id);
    } catch (err) {
      await handleApiFailure(err);
    } finally {
      setIsLoading(false);
    }
  }, [flushDraft, handleApiFailure, loadProjectById, project]);

  const createNewProject = useCallback(
    async (payload: CreateProjectPayload): Promise<Project | null> => {
      setIsLoading(true);
      setLastError(null);
      try {
        const updatedSubjects = await offlineDraftStore.addRecentSubject(payload.subject);
        setRecentSubjects(updatedSubjects);

        const created = await paydaApi.createProject({
          ...payload,
          support_preferences: payload.support_preferences ?? DEFAULT_SUPPORT_CONFIG,
        });
        setIsOfflineMode(false);
        setOfflineDraft(null);
        setExportsHistory([]);
        setActiveJob(null);
        setProject(created);
        await offlineDraftStore.setActiveProjectId(created.id);
        return created;
      } catch (err) {
        const now = new Date().toISOString();
        const localFallback: Project = {
          id: `local-${Date.now()}`,
          rev: 0,
          status: 'DRAFT',
          subject: payload.subject,
          grade_level: payload.grade_level,
          output_language: payload.output_language,
          estimated_minutes: payload.estimated_minutes,
          question_count: payload.question_count,
          learning_goal: payload.learning_goal ?? '',
          support_preferences: payload.support_preferences ?? DEFAULT_SUPPORT_CONFIG,
          sources: [],
          created_at: now,
          updated_at: now,
        };
        await handleApiFailure(err, localFallback, 'Çevrimdışı yeni çalışma taslağı');
        return isPaydaApiError(err) && err.code === 'NETWORK_UNAVAILABLE' ? localFallback : null;
      } finally {
        setIsLoading(false);
      }
    },
    [handleApiFailure]
  );

  const createSampleProject = useCallback(
    async (sample: {
      project: CreateProjectPayload;
      sampleText: string;
    }): Promise<Project | null> => {
      const created = await createNewProject(sample.project);
      if (!created) return null;

      if (created.id.startsWith('local-')) {
        const now = new Date().toISOString();
        const sourceId = `local-src-${Date.now()}`;
        const withSample: Project = {
          ...created,
          status: 'SOURCES_READY',
          sources: [
            {
              id: sourceId,
              project_id: created.id,
              kind: 'text',
              blocks: [
                {
                  id: `blk-${Date.now()}`,
                  source_id: sourceId,
                  order: 1,
                  text: sample.sampleText,
                  included: true,
                  teacher_confirmed: false,
                },
              ],
              created_at: now,
            },
          ],
        };
        const saved = await offlineDraftStore.saveDraft(withSample, 0, 'Örnek yerel taslak');
        setOfflineDraft(saved);
        setProject(withSample);
        return withSample;
      }

      try {
        const addedSource = await paydaApi.addTextSource(created.id, {
          base_rev: created.rev,
          kind: 'text',
          text: sample.sampleText,
        });
        const refreshed = await paydaApi.getProject(created.id);
        setProject(
          refreshed.sources.length > 0
            ? refreshed
            : { ...created, sources: [addedSource], status: 'SOURCES_READY' }
        );
        return refreshed;
      } catch (err) {
        await handleApiFailure(err);
        return created;
      }
    },
    [createNewProject, handleApiFailure]
  );

  const deleteCurrentProject = useCallback(async (): Promise<boolean> => {
    if (!project) return false;
    setIsLoading(true);
    setLastError(null);
    try {
      if (offlineDraft?.is_dirty || (await offlineDraftStore.getDraft(project.id))?.is_dirty) {
        setLastError('Eşitlenmemiş çalışma silinmedi. Önce taslağı sunucuyla eşitleyin.');
        return false;
      }
      if (!project.id.startsWith('local-')) {
        await paydaApi.deleteProject(project.id);
      }
      await offlineDraftStore.clearDraft(project.id);
      await offlineDraftStore.setActiveProjectId(null);
      setProject(null);
      setOfflineDraft(null);
      setActiveJob(null);
      setExportsHistory([]);
      return true;
    } catch (err) {
      await handleApiFailure(err);
      return false;
    } finally {
      setIsLoading(false);
    }
  }, [handleApiFailure, offlineDraft, project]);

  const addTextSource = useCallback(
    async (text: string): Promise<boolean> => {
      if (!project) return false;
      if (isLocalOnlyProjectId(project.id)) {
        const now = new Date().toISOString();
        const localSourceId = `local-src-${Date.now()}`;
        const updatedLocal: Project = {
          ...project,
          status: project.status === 'DRAFT' ? 'SOURCES_READY' : project.status,
          sources: [
            ...project.sources,
            {
              id: localSourceId,
              project_id: project.id,
              kind: 'text',
              blocks: [
                {
                  id: `blk-${Date.now()}`,
                  source_id: localSourceId,
                  order: 1,
                  text,
                  included: true,
                  teacher_confirmed: false,
                },
              ],
              created_at: now,
            },
          ],
          updated_at: now,
        };
        const saved = await offlineDraftStore.saveDraft(
          updatedLocal,
          updatedLocal.rev,
          'Çevrimdışı metin kaynağı eklendi'
        );
        setOfflineDraft(saved);
        setProject(updatedLocal);
        return true;
      }

      setIsLoading(true);
      setLastError(null);
      let current = project;
      try {
        current = await flushDraft(project);
        const source = await paydaApi.addTextSource(project.id, {
          base_rev: current.rev,
          kind: 'text',
          text,
        });
        const refreshed = await paydaApi.getProject(project.id);
        setProject({
          ...refreshed,
          sources: refreshed.sources.length > 0 ? refreshed.sources : [...current.sources, source],
        });
        setIsOfflineMode(false);
        return true;
      } catch (err) {
        const now = new Date().toISOString();
        const localSourceId = `local-src-${Date.now()}`;
        const updatedLocal: Project = {
          ...current,
          sources: [
            ...current.sources,
            {
              id: localSourceId,
              project_id: project.id,
              kind: 'text',
              blocks: [
                {
                  id: `blk-${Date.now()}`,
                  source_id: localSourceId,
                  order: 1,
                  text,
                  included: true,
                  teacher_confirmed: false,
                },
              ],
              created_at: now,
            },
          ],
          updated_at: now,
        };
        await handleApiFailure(err, updatedLocal, 'Çevrimdışı metin kaynağı eklendi');
        return false;
      } finally {
        setIsLoading(false);
      }
    },
    [flushDraft, handleApiFailure, project]
  );

  const uploadFileSource = useCallback(
    async (payload: Omit<UploadFileSourcePayload, 'base_rev'>): Promise<boolean> => {
      if (!project) return false;
      if (isLocalOnlyProjectId(project.id)) {
        setLastError(
          'Görsel veya PDF yüklemek için önce yerel taslağı sunucuyla eşitleyin (çevrimiçi bağlantı gerekir).'
        );
        return false;
      }
      setIsLoading(true);
      setLastError(null);
      let current = project;
      try {
        current = await flushDraft(project);
        const source = await paydaApi.uploadFileSource(project.id, {
          ...payload,
          base_rev: current.rev,
        });
        const refreshed = await paydaApi.getProject(project.id);
        setProject({
          ...refreshed,
          sources: refreshed.sources.length > 0 ? refreshed.sources : [...current.sources, source],
        });
        setIsOfflineMode(false);
        return true;
      } catch (err) {
        await handleApiFailure(err);
        return false;
      } finally {
        setIsLoading(false);
      }
    },
    [flushDraft, handleApiFailure, project]
  );

  const saveSourceBlocks = useCallback(
    async (
      sourceId: string,
      blocks: Pick<Block, 'id' | 'text' | 'order' | 'included' | 'teacher_confirmed'>[]
    ): Promise<boolean> => {
      if (!project) return false;
      if (isLocalOnlyProjectId(project.id)) {
        const updatedSources = project.sources.map((src) =>
          src.id === sourceId
            ? {
                ...src,
                blocks: blocks.map((b) => ({ ...b, source_id: sourceId })),
              }
            : src
        );
        const updatedLocal: Project = {
          ...project,
          sources: updatedSources,
          updated_at: new Date().toISOString(),
        };
        const saved = await offlineDraftStore.saveDraft(
          updatedLocal,
          updatedLocal.rev,
          'Kaynak blok düzenlemesi (yerel taslak)'
        );
        setOfflineDraft(saved);
        setProject(updatedLocal);
        return true;
      }
      setIsLoading(true);
      setLastError(null);
      let current = project;
      try {
        current = await flushDraft(project);
        await paydaApi.updateSourceBlocks(project.id, sourceId, {
          base_rev: current.rev,
          blocks,
        });
        const refreshed = await paydaApi.getProject(project.id);
        setProject(refreshed);
        return true;
      } catch (err) {
        const updatedSources = current.sources.map((src) =>
          src.id === sourceId
            ? {
                ...src,
                blocks: blocks.map((b) => ({ ...b, source_id: sourceId })),
              }
            : src
        );
        const updatedLocal: Project = {
          ...current,
          sources: updatedSources,
          updated_at: new Date().toISOString(),
        };
        await handleApiFailure(err, updatedLocal, 'Kaynak blok düzenlemesi (yerel taslak)');
        return false;
      } finally {
        setIsLoading(false);
      }
    },
    [flushDraft, handleApiFailure, project]
  );

  const pollJobUntilDone = useCallback(async (jobId: string): Promise<Job | null> => {
    for (let attempt = 0; attempt < 400; attempt += 1) {
      const job = await paydaApi.getJob(jobId);
      setActiveJob(job);
      if (job.status === 'SUCCEEDED' || job.status === 'FAILED' || job.status === 'CANCELLED') {
        return job;
      }
      await new Promise((resolve) => setTimeout(resolve, ENV.jobPollIntervalMs));
    }
    return null;
  }, []);

  const saveGoalsAndGenerate = useCallback(
    async (params: {
      learning_goal: string;
      support_preferences: Record<VariantKind, VariantSupportConfig>;
      regenerate_item_id?: string;
      variant_kind?: VariantKind;
    }): Promise<boolean> => {
      if (!project) return false;
      if (isLocalOnlyProjectId(project.id)) {
        const localDraftProject: Project = {
          ...project,
          learning_goal: params.learning_goal,
          support_preferences: params.support_preferences,
          updated_at: new Date().toISOString(),
        };
        const saved = await offlineDraftStore.saveDraft(
          localDraftProject,
          localDraftProject.rev,
          'Hedef ve destek tercihleri (yerel taslak)'
        );
        setOfflineDraft(saved);
        setProject(localDraftProject);
        setLastError(
          'Üretim başlatmak için sunucu bağlantısı gerekir. Hedef ve destek tercihleri yerel taslak olarak kaydedildi.'
        );
        return false;
      }
      setIsLoading(true);
      setLastError(null);
      let current = project;
      try {
        current = await flushDraft(project);
        const accepted = await paydaApi.generateProject(project.id, {
          base_rev: current.rev,
          learning_goal: params.learning_goal,
          support_preferences: params.support_preferences,
          regenerate_item_id: params.regenerate_item_id,
          variant_kind: params.variant_kind,
        });
        setActiveJob({
          id: accepted.job_id,
          project_id: project.id,
          status: accepted.status,
          progress_percent: 10,
          stage_message: 'Üretim kuyruğa alındı…',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        });

        const finished = await pollJobUntilDone(accepted.job_id);
        const refreshed = await paydaApi.getProject(project.id);
        setProject(refreshed);
        if (!finished || finished.status !== 'SUCCEEDED') {
          setLastError(finished?.error_message || (finished
            ? 'Üretim işi tamamlanamadı.'
            : 'Üretim sunucuda devam ediyor. Daha sonra güncel çalışmayı yükleyin.'));
          return false;
        }
        return true;
      } catch (err) {
        const localDraftProject: Project = {
          ...current,
          learning_goal: params.learning_goal,
          support_preferences: params.support_preferences,
          updated_at: new Date().toISOString(),
        };
        await handleApiFailure(err, localDraftProject, 'Hedef ve destek tercihleri (taslak)');
        return false;
      } finally {
        setIsLoading(false);
      }
    },
    [flushDraft, handleApiFailure, pollJobUntilDone, project]
  );

  const updateRevisionItem = useCallback(
    async (params: {
      variant_kind: VariantKind;
      item_id: string;
      prompt?: string;
      choices?: string[];
      teacher_answer?: string;
      is_locked?: boolean;
    }): Promise<boolean> => {
      if (!project) return false;
      if (isLocalOnlyProjectId(project.id)) {
        setLastError('Soruları düzenlemek için önce yerel taslağı sunucuyla eşitleyin.');
        return false;
      }
      setIsLoading(true);
      setLastError(null);
      try {
        const updatedRevision = await paydaApi.patchRevision(project.id, {
          base_rev: project.rev,
          ...params,
        });
        setProject((prev) =>
          prev
            ? {
                ...prev,
                rev: updatedRevision.rev,
                current_revision: updatedRevision,
                updated_at: updatedRevision.updated_at,
              }
            : prev
        );
        return true;
      } catch (err) {
        await handleApiFailure(err);
        return false;
      } finally {
        setIsLoading(false);
      }
    },
    [handleApiFailure, project]
  );

  const runChecks = useCallback(async (): Promise<boolean> => {
    if (!project) return false;
    if (isLocalOnlyProjectId(project.id)) {
      setLastError('Kontrolleri çalıştırmak için önce yerel taslağı sunucuyla eşitleyin.');
      return false;
    }
    setIsLoading(true);
    setLastError(null);
    try {
      const result = await paydaApi.runChecks(project.id, project.rev);
      setProject((prev) =>
        prev && prev.current_revision
          ? {
              ...prev,
              rev: result.rev,
              current_revision: {
                ...prev.current_revision,
                rev: result.rev,
                checks: result.checks,
                findings: result.findings,
              },
            }
          : prev
      );
      return true;
    } catch (err) {
      await handleApiFailure(err);
      return false;
    } finally {
      setIsLoading(false);
    }
  }, [handleApiFailure, project]);

  const reviewFinding = useCallback(
    async (
      findingId: string,
      status: Exclude<FindingStatus, 'OPEN'>,
      rationale: string
    ): Promise<boolean> => {
      if (!project) return false;
      if (isLocalOnlyProjectId(project.id)) {
        setLastError('Bulgu incelemesi kaydetmek için önce yerel taslağı sunucuyla eşitleyin.');
        return false;
      }
      setIsLoading(true);
      setLastError(null);
      try {
        const updatedFinding = await paydaApi.reviewFinding(project.id, findingId, {
          base_rev: project.rev,
          status,
          rationale,
        });
        const refreshed = await paydaApi.getProject(project.id);
        if (refreshed.current_revision) {
          setProject(refreshed);
        } else if (project.current_revision) {
          setProject({
            ...project,
            current_revision: {
              ...project.current_revision,
              findings: project.current_revision.findings.map((f) =>
                f.id === findingId ? updatedFinding : f
              ),
            },
          });
        }
        return true;
      } catch (err) {
        await handleApiFailure(err);
        return false;
      } finally {
        setIsLoading(false);
      }
    },
    [handleApiFailure, project]
  );

  const approveProject = useCallback(async (): Promise<boolean> => {
    if (!project) return false;
    if (isLocalOnlyProjectId(project.id)) {
      setLastError(
        'Yerel (çevrimdışı) taslaklar onay yetkisi taşımaz. Önce taslağı sunucuyla eşitleyin.'
      );
      return false;
    }
    setIsLoading(true);
    setLastError(null);
    try {
      // Check latest server rev before approving, and strictly forbid offline draft approve.
      assertApproveAllowed({
        isOfflineMode,
        hasUnsyncedDraft: Boolean(offlineDraft?.is_dirty),
        localBaseRev: project.rev,
      });

      const serverProject = await paydaApi.getProject(project.id);
      assertApproveAllowed({
        isOfflineMode: false,
        hasUnsyncedDraft: Boolean(offlineDraft?.is_dirty),
        localBaseRev: project.rev,
        serverRev: serverProject.rev,
      });

      const approved = await paydaApi.approveProject(project.id, {
        base_rev: serverProject.rev,
      });
      setProject(approved);
      safeLogger.info('Project approved on server', {
        project_id: approved.id,
        rev: approved.rev,
      });
      return true;
    } catch (err) {
      await handleApiFailure(err);
      return false;
    } finally {
      setIsLoading(false);
    }
  }, [handleApiFailure, isOfflineMode, offlineDraft, project]);

  const createExport = useCallback(
    async (params: {
      kind: ExportKind;
      variant_kind?: VariantKind;
      copy_count?: number;
      preview_confirmed: boolean;
    }): Promise<ExportArtifact | null> => {
      if (!project) return null;
      if (isLocalOnlyProjectId(project.id)) {
        setLastError('Çıktı üretmek için önce yerel taslağı sunucuyla eşitleyin.');
        return null;
      }
      setIsLoading(true);
      setLastError(null);
      try {
        const artifact = await paydaApi.createExport(project.id, {
          base_rev: project.rev,
          ...params,
        });
        setExportsHistory((prev) => [artifact, ...prev]);
        return artifact;
      } catch (err) {
        await handleApiFailure(err);
        return null;
      } finally {
        setIsLoading(false);
      }
    },
    [handleApiFailure, project]
  );

  const resetWorkspace = useCallback(() => {
    setProject(null);
    setOfflineDraft(null);
    setActiveJob(null);
    setExportsHistory([]);
    setLastError(null);
    void offlineDraftStore.setActiveProjectId(null);
  }, []);

  return (
    <ProjectWorkflowContext.Provider
      value={{
        project,
        recentProjects, pendingProjects,
        recentSubjects,
        offlineDraft,
        isOfflineMode,
        isLoading,
        activeJob,
        exportsHistory,
        lastError,
        clearError,
        refreshProjectsList,
        loadProjectById,
        createNewProject,
        createSampleProject,
        deleteCurrentProject,
        addTextSource,
        uploadFileSource,
        saveSourceBlocks,
        saveGoalsAndGenerate,
        updateRevisionItem,
        runChecks,
        reviewFinding,
        approveProject,
        createExport,
        syncLatestFromServer,
        saveDraftCopy, compareDraft, comparison,
        resetWorkspace,
      }}
    >
      {children}
    </ProjectWorkflowContext.Provider>
  );
}

export function useProjectWorkflow(): ProjectWorkflowContextValue {
  const ctx = useContext(ProjectWorkflowContext);
  if (!ctx) {
    throw new Error('useProjectWorkflow must be used within ProjectWorkflowProvider');
  }
  return ctx;
}
