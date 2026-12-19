import { validatedGoal } from '../validation/learningGoal';
import type {
  Block,
  CheckSummary,
  ExportArtifact,
  ExportKind,
  Finding,
  FindingStatus,
  Job,
  OutputLanguage,
  Project,
  Revision,
  Source,
  VariantKind,
  VariantSupportConfig,
} from '../../domain/models';
import { defaultApiClient, PaydaApiClient } from './client';

export interface CreateProjectPayload {
  subject: string;
  grade_level: number;
  output_language: OutputLanguage;
  estimated_minutes: number;
  question_count: number;
  learning_goal?: string;
  support_preferences?: Record<VariantKind, VariantSupportConfig>;
}

export interface AddTextSourcePayload {
  base_rev: number;
  kind: 'text';
  text: string;
}

export interface UploadFileSourcePayload {
  base_rev: number;
  kind: 'image' | 'pdf';
  uri: string;
  name: string;
  mime_type: string;
  size_bytes?: number;
  page_count?: number;
  contrast_preset?: 'normal' | 'high' | 'document';
}

export interface UpdateSourceBlocksPayload {
  base_rev: number;
  blocks: Pick<Block, 'id' | 'text' | 'order' | 'included' | 'teacher_confirmed'>[];
}

export interface GenerateProjectPayload {
  base_rev: number;
  learning_goal: string;
  support_preferences: Record<VariantKind, VariantSupportConfig>;
  regenerate_item_id?: string;
  variant_kind?: VariantKind;
}

export interface GenerateAcceptedResponse {
  job_id: string;
  status: Job['status'];
}

export interface PatchRevisionPayload {
  base_rev: number;
  learning_goal?: string;
  variant_kind?: VariantKind;
  item_id?: string;
  prompt?: string;
  choices?: string[];
  teacher_answer?: string;
  is_locked?: boolean;
}

export interface ReviewFindingPayload {
  base_rev: number;
  status: Exclude<FindingStatus, 'OPEN'>;
  rationale: string;
}

export interface ApproveProjectPayload {
  base_rev: number;
}

export interface CreateExportPayload {
  base_rev: number;
  kind: ExportKind;
  variant_kind?: VariantKind;
  copy_count?: number;
  preview_confirmed: boolean;
}

export interface ChecksResponse {
  rev: number;
  checks: CheckSummary;
  findings: Finding[];
}

export function createPaydaApi(client: PaydaApiClient = defaultApiClient) {
  return {
    createProject(payload: CreateProjectPayload): Promise<Project> {
      return client.request<Project>({
        method: 'POST',
        path: '/projects',
        baseRev: 0,
        body: payload as unknown as Record<string, unknown>,
      });
    },

    syncDraft(project: Project, baseRev: number, operationId?: string): Promise<Project> {
      return client.request<Project>({
        method: 'POST',
        path: '/projects/sync-draft',
        baseRev,
        body: { project_snapshot: project, operation_id: operationId },
      });
    },

    listProjects(): Promise<Project[]> {
      return client.request<Project[]>({
        method: 'GET',
        path: '/projects',
      });
    },

    getProject(projectId: string): Promise<Project> {
      return client.request<Project>({
        method: 'GET',
        path: `/projects/${encodeURIComponent(projectId)}`,
      });
    },

    deleteProject(projectId: string): Promise<{ deleted: boolean }> {
      return client.request<{ deleted: boolean }>({
        method: 'DELETE',
        path: `/projects/${encodeURIComponent(projectId)}`,
      });
    },

    addTextSource(projectId: string, payload: AddTextSourcePayload): Promise<Source> {
      return client.request<Source>({
        method: 'POST',
        path: `/projects/${encodeURIComponent(projectId)}/sources`,
        baseRev: payload.base_rev,
        body: {
          kind: payload.kind,
          text: payload.text,
        },
      });
    },

    uploadFileSource(projectId: string, payload: UploadFileSourcePayload): Promise<Source> {
      const formData = new FormData();
      formData.append('base_rev', String(payload.base_rev));
      formData.append('kind', payload.kind);
      if (typeof payload.page_count === 'number') {
        formData.append('page_count', String(payload.page_count));
      }
      if (typeof payload.size_bytes === 'number') {
        formData.append('size_bytes', String(payload.size_bytes));
      }
      if (payload.contrast_preset) {
        formData.append('contrast_preset', payload.contrast_preset);
      }
      formData.append('file', {
        uri: payload.uri,
        name: payload.name,
        type: payload.mime_type,
      } as unknown as Blob);

      return client.request<Source>({
        method: 'POST',
        path: `/projects/${encodeURIComponent(projectId)}/sources`,
        baseRev: payload.base_rev,
        formData,
      });
    },

    updateSourceBlocks(
      projectId: string,
      sourceId: string,
      payload: UpdateSourceBlocksPayload
    ): Promise<Source> {
      return client.request<Source>({
        method: 'PUT',
        path: `/projects/${encodeURIComponent(projectId)}/sources/${encodeURIComponent(sourceId)}`,
        baseRev: payload.base_rev,
        body: {
          blocks: payload.blocks,
        },
      });
    },

    generateProject(
      projectId: string,
      payload: GenerateProjectPayload
    ): Promise<GenerateAcceptedResponse> {
      const goal = validatedGoal(payload.learning_goal);
      if (!goal) return Promise.reject(new Error('Öğrenme hedefi 5 ile 800 karakter arasında olmalı.'));
      return client.request<GenerateAcceptedResponse>({
        method: 'POST',
        path: `/projects/${encodeURIComponent(projectId)}/generate`,
        baseRev: payload.base_rev,
        body: {
          learning_goal: goal,
          support_preferences: payload.support_preferences,
          regenerate_item_id: payload.regenerate_item_id,
          variant_kind: payload.variant_kind,
        },
      });
    },

    getJob(jobId: string): Promise<Job> {
      return client.request<Job>({
        method: 'GET',
        path: `/jobs/${encodeURIComponent(jobId)}`,
      });
    },

    patchRevision(projectId: string, payload: PatchRevisionPayload): Promise<Revision> {
      return client.request<Revision>({
        method: 'PATCH',
        path: `/projects/${encodeURIComponent(projectId)}/revisions`,
        baseRev: payload.base_rev,
        body: {
          learning_goal: payload.learning_goal,
          variant_kind: payload.variant_kind,
          item_id: payload.item_id,
          prompt: payload.prompt,
          choices: payload.choices,
          teacher_answer: payload.teacher_answer,
          is_locked: payload.is_locked,
        },
      });
    },

    runChecks(projectId: string, baseRev: number): Promise<ChecksResponse> {
      return client.request<ChecksResponse>({
        method: 'POST',
        path: `/projects/${encodeURIComponent(projectId)}/checks`,
        baseRev,
        body: {},
      });
    },

    reviewFinding(
      projectId: string,
      findingId: string,
      payload: ReviewFindingPayload
    ): Promise<Finding> {
      return client.request<Finding>({
        method: 'POST',
        path: `/projects/${encodeURIComponent(projectId)}/findings/${encodeURIComponent(findingId)}/review`,
        baseRev: payload.base_rev,
        body: {
          status: payload.status,
          rationale: payload.rationale,
        },
      });
    },

    approveProject(projectId: string, payload: ApproveProjectPayload): Promise<Project> {
      return client.request<Project>({
        method: 'POST',
        path: `/projects/${encodeURIComponent(projectId)}/approve`,
        baseRev: payload.base_rev,
        body: {},
      });
    },

    createExport(projectId: string, payload: CreateExportPayload): Promise<ExportArtifact> {
      return client.request<ExportArtifact>({
        method: 'POST',
        path: `/projects/${encodeURIComponent(projectId)}/exports`,
        baseRev: payload.base_rev,
        body: {
          kind: payload.kind,
          variant_kind: payload.variant_kind,
          copy_count: payload.copy_count,
          preview_confirmed: payload.preview_confirmed,
        },
      });
    },
  };
}

export const paydaApi = createPaydaApi();
