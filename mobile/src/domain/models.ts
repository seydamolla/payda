export type OutputLanguage = 'tr' | 'en' | 'de' | 'fr' | 'ar';

export type ProjectStatus =
  | 'DRAFT'
  | 'SOURCES_READY'
  | 'GENERATING'
  | 'IN_REVIEW'
  | 'APPROVED';

export type SourceKind = 'text' | 'image' | 'pdf';

export type AllowedImageMime = 'image/jpeg' | 'image/png' | 'image/webp';
export type AllowedSourceMime = AllowedImageMime | 'application/pdf' | 'text/plain';

export interface Block {
  id: string;
  source_id: string;
  order: number;
  text: string;
  page_number?: number;
  included: boolean;
  teacher_confirmed: boolean;
}

export interface Source {
  id: string;
  project_id: string;
  kind: SourceKind;
  filename?: string;
  mime_type?: AllowedSourceMime;
  size_bytes?: number;
  page_count?: number;
  blocks: Block[];
  created_at: string;
}

export type SupportOptionKey =
  | 'short_sentences'
  | 'wide_spacing'
  | 'step_by_step'
  | 'hints'
  | 'glossary'
  | 'second_language';

export type VariantKind = 'standard' | 'supported';

export interface VariantSupportConfig {
  short_sentences: boolean;
  wide_spacing: boolean;
  step_by_step: boolean;
  hints: boolean;
  glossary: boolean;
  second_language: boolean;
}

export interface SourceRef {
  source_id: string;
  block_id: string;
  excerpt?: string;
}

export interface Item {
  id: string;
  order: number;
  prompt: string;
  choices?: string[];
  /**
   * Teacher-only answer/explanation. Never rendered in student_pdf or board views.
   */
  teacher_answer?: string;
  hints?: string[];
  step_guides?: string[];
  glossary_terms?: { term: string; definition: string }[];
  source_refs: SourceRef[];
  is_locked: boolean;
  estimated_pages?: number;
}

export interface Variant {
  id: string;
  kind: VariantKind;
  label: string;
  supports: VariantSupportConfig;
  material_intro?: string;
  second_language_note?: string | null;
  items: Item[];
  estimated_pages: number;
}

export type FindingStatus = 'OPEN' | 'RESOLVED' | 'ACKNOWLEDGED';
export type FindingSeverity = 'info' | 'warning' | 'blocking';

export interface Finding {
  id: string;
  item_id?: string;
  variant_kind?: VariantKind;
  code: string;
  message: string;
  severity: FindingSeverity;
  status: FindingStatus;
  review_rationale?: string;
  reviewed_at?: string;
}

export interface CheckSummary {
  passed_count: number;
  pending_teacher_review_count: number;
  failed_count: number;
  last_run_at?: string;
}

export interface Revision {
  rev: number;
  learning_goal: string;
  variants: Variant[];
  findings: Finding[];
  checks: CheckSummary;
  updated_at: string;
}

export type JobStatus = 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'FAILED' | 'CANCELLED';

export interface Job {
  id: string;
  project_id: string;
  status: JobStatus;
  progress_percent: number;
  stage_message?: string;
  error_message?: string;
  result_rev?: number;
  created_at: string;
  updated_at: string;
}

export type ExportKind = 'student_pdf' | 'board' | 'teacher_key';

export interface ExportArtifact {
  id: string;
  project_id: string;
  rev: number;
  kind: ExportKind;
  variant_kind?: VariantKind;
  copy_count?: number;
  page_count: number;
  download_url: string;
  filename: string;
  created_at: string;
}

export interface Project {
  id: string;
  rev: number;
  status: ProjectStatus;
  subject: string;
  grade_level: number;
  output_language: OutputLanguage;
  estimated_minutes: number;
  question_count: number;
  learning_goal: string;
  support_preferences: Record<VariantKind, VariantSupportConfig>;
  sources: Source[];
  current_revision?: Revision;
  approved_rev?: number;
  approved_at?: string;
  created_at: string;
  updated_at: string;
}

export interface OfflineDraft {
  operation_id?: string;
  project_id: string;
  base_rev: number;
  is_dirty: boolean;
  /**
   * Offline drafts NEVER hold approval authority.
   * Approval always requires online server verification & rev match.
   */
  can_approve: false;
  project_snapshot: Project;
  pending_note?: string;
  saved_at: string;
}
