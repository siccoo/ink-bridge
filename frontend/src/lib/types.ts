export type ColumnType = "text" | "name" | "age" | "int" | "phone" | "enum" | "date";

export interface Column {
  key: string;
  label: string;
  type?: ColumnType;
  required?: boolean;
  aliases?: string[];
  values?: Record<string, string>;
}

export interface HeaderField {
  key: string;
  label: string;
  type?: string;
}

export interface SourceTemplate {
  id: string;
  name: string;
  description: string;
  columns: Column[];
  header_fields: HeaderField[];
}

export interface DestField {
  key: string;
  label: string;
  type?: string;
  required?: boolean;
  options?: string[];
  multi?: boolean;
  generated?: boolean;
  default?: string;
  aliases?: string[];
}

export interface Destination {
  id: string;
  name: string;
  description: string;
  kind: "export" | "webhook" | "browser";
  fields: DestField[];
  config: Record<string, unknown>;
}

export interface Stats {
  total: number;
  needs_review: number;
  verified: number;
  transferred: number;
  rejected: number;
  pending: number;
}

export type BatchStatus = "uploaded" | "processing" | "review" | "verified" | "transferred" | "failed";

export interface Batch {
  id: string;
  name: string;
  source_template_id: string;
  destination_id: string | null;
  status: BatchStatus;
  header: Record<string, string>;
  error: string | null;
  created_at: string;
  updated_at: string;
  pages?: number;
  stats?: Stats;
}

export interface Page {
  id: string;
  batch_id: string;
  filename: string;
  status: "pending" | "processing" | "done" | "failed";
  ocr_provider: string | null;
  meta: {
    rotation?: number;
    table_quality?: number;
    rows?: number;
    synthetic?: boolean;
    deskew_degrees?: number;
  } & Record<string, unknown>;
  error: string | null;
  position: number;
}

export interface Cell {
  value: string | number | null;
  raw: string;
  confidence: number;
  flags: string[];
  edited?: boolean;
  suggestion?: string | number;
}

export interface RecordRow {
  id: string;
  batch_id: string;
  page_id: string;
  row_index: number;
  cells: Record<string, Cell>;
  flags: string[];
  needs_review: boolean;
  status: "pending" | "verified" | "rejected" | "transferred";
  transfer_result: { ok: boolean; error?: string; method?: string; at?: string; dry_run?: boolean } | null;
}

export interface BatchDetail {
  batch: Batch;
  template: SourceTemplate;
  pages: Page[];
  records: RecordRow[];
  stats: Stats;
}

export interface Rule {
  source: string | null;
  method: "synonym" | "fuzzy" | "ai" | "manual" | "default" | "generated" | "unmapped";
  confidence: number;
  transform?: string | null;
  constant?: string | null;
  value_map?: Record<string, string>;
}

export interface MappingView {
  id: string;
  rules: Record<string, Rule>;
  fields: DestField[];
  sources: { key: string; label: string; values: Record<string, string> }[];
}

export interface PreviewRow {
  record_id: string;
  status: RecordRow["status"];
  values: Record<string, unknown>;
  missing: string[];
  warnings: string[];
}

export interface AppConfig {
  ocr_provider: "google" | "openai" | "demo";
  openai_enabled: boolean;
  auth_enabled: boolean;
  browser_transfer_available: boolean;
  review_threshold: number;
  transforms: string[];
  user: { id: string; email: string | null };
}
