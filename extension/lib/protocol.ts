/**
 * Wire types shared by the extension UI, background worker and content reader.
 * Keep this in sync with daemon/src/micropen/protocol.py.
 */

export const PROTOCOL_VERSION = 1;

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
};

export type FillPlan = {
  url: string;
  title: string;
  proposals: Proposal[];
  unresolved: Unresolved[];
  profile_schema: string;
  generated_at: string;
  session_id: number;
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
