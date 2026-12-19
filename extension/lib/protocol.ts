/**
 * Wire types shared by the extension UI, background worker and content reader.
 * Keep this in sync with daemon/src/micropen/protocol.py.
 */

export const PROTOCOL_VERSION = 2;

export type Sensitivity = "low" | "medium" | "high";

export type OptionSnapshot = { value: string; label: string };

export type FieldSnapshot = {
  id: string;
  kind: string;
  label: string;
  name: string;
  element_id: string;
  placeholder: string;
  autocomplete: string;
  required: boolean;
  disabled: boolean;
  read_only: boolean;
  options: OptionSnapshot[];
  current_value: string;
  max_length: number | null;
  pattern: string;
  section: string;
};

export type PageSnapshot = {
  url: string;
  title: string;
  content?: string;
  fields: FieldSnapshot[];
};

export type Proposal = {
  field_id: string;
  label: string;
  key: string;
  value: string;
  action: "set_value" | "select_option" | "choose_radio";
  option_label?: string | null;
  source: string;
  confidence: number;
  sensitivity: Sensitivity;
  requires_confirmation: boolean;
  notes?: string | null;
};

export type Unresolved = {
  field_id: string;
  label: string;
  kind: string;
  reason: string;
  required: boolean;
  key?: string | null;
  askable?: boolean;
  options?: string[];
};

export type FillPlan = {
  url: string;
  title: string;
  proposals: Proposal[];
  unresolved: Unresolved[];
  profile_schema: string;
  generated_at: string;
  session_id: number;
  // Completion stats for UI progress bar
  total_fields: number;
  required_fields: number;
  optional_fields: number;
  filled_required: number;
  filled_optional: number;
  skipped_optional: number;
};

export type ApplyAction = {
  field_id: string;
  kind: Proposal["action"];
  value: string;
  label?: string;
};

export type ApplyResult = {
  field_id: string;
  ok: boolean;
  value: string;
  error?: string;
};

export type VerifyResult = {
  field_id: string;
  ok: boolean;
  value: string;
  error?: string | null;
};

export type ProfileSummary = {
  path: string;
  schema: string;
  locale: string;
  name?: string;
  email?: string;
  facts: number;
  warnings: string[];
  sections: Record<string, number>;
};

// --- Stage 2 types ---

export type ModelInfo = {
  kind: "ollama" | "lm_studio" | "llama_cpp" | "cloud" | "none";
  name: string;
  base_url: string;
  version?: string | null;
  models: string[];
  device?: string | null;
  vram_free_mb?: number | null;
  ram_free_mb?: number | null;
  requires_warning: boolean;
};

export type ModelProposal = {
  field_id: string;
  value: string;
  confidence: number;
  reasoning?: string | null;
};

export type ModelProposeRequest = {
  snapshot: PageSnapshot;
  unresolved: Unresolved[];
  model_name?: string | null;
  force_cpu?: boolean;
};

export type ModelProposeResponse = {
  proposals: ModelProposal[];
  model_name: string;
  runtime_device: string;
  raw_response: string;
};

export type ChatMessage = {
  text: string;
  profile_summary?: Record<string, unknown> | null;
  page_context?: string;
};

export type ChatResponse = {
  reply: string;
};

export type DocumentFolder = {
  path: string;
  label: string;
  granted: boolean;
};

export type DocumentGrantRequest = {
  path: string;
  grant: boolean;
};

export type DocumentFile = {
  path: string;
  name: string;
  size_bytes: number;
  mime_type?: string | null;
  modified_at: string;
};

export type DocumentListRequest = {
  path: string;
  recursive?: boolean;
  extensions?: string[];
};

export type DocumentListResponse = {
  folders: Array<{ path: string; label: string; granted: boolean }>;
};

export type DocumentReadRequest = {
  path: string;
};

export type DocumentReadResponse = {
  path: string;
  name: string;
  size_bytes: number;
  mime_type: string;
  content: string;
  truncated: boolean;
};

export type AttachmentsListRequest = {
  extensions?: string[];
};

export type AttachmentsListResponse = {
  files: DocumentFile[];
};

export type FileUploadProposal = {
  field_id: string;
  label: string;
  proposed_file?: DocumentFile | null;
  alternatives: DocumentFile[];
  requires_confirmation: boolean;
};

export type RuntimeListResponse = {
  runtimes: ModelInfo[];
  current?: ModelInfo | null;
};

export type ModelListResponse = {
  models: ManagedModelInfo[];
  default?: string | null;
  total_size_bytes: number;
};

export type ManagedModelInfo = {
  name: string;
  filename: string;
  size_bytes: number;
  runtime_kind: string;
  quantization: string;
  source_url: string;
  sha256?: string | null;
  licence?: string | null;
  description: string;
  is_default: boolean;
};

export type ModelDownloadRequest = {
  key: string;
};

export type ModelDownloadProgress = {
  key: string;
  downloaded: number;
  total: number;
  status: "downloading" | "completed" | "failed";
};

export type ModelDownloadResponse = {
  success: boolean;
  model?: ManagedModelInfo | null;
  error?: string | null;
};

export type DoctorResponse = {
  daemon: Record<string, unknown>;
  profile: Record<string, unknown>;
  model: Record<string, unknown>;
  runtime: Record<string, unknown>;
  audit: Record<string, unknown>;
};

export type WSMessage = {
  type: string;
  id?: string | null;
  payload: Record<string, unknown>;
};

export type Envelope = {
  type: string;
  v: number;
  id?: string | null;
  [key: string]: unknown;
};

export function envelope(type: string, id: string | null = null, payload: Record<string, unknown> = {}): Envelope {
  const env: Envelope = { type, v: PROTOCOL_VERSION };
  if (id) env.id = id;
  Object.assign(env, payload);
  return env;
}