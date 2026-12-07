import { invoke } from "@tauri-apps/api/core";

export type Mode = "token" | "redact" | "fake";

export interface Category {
  code: string;
  pl: string;
  en: string;
  color: string;
  default_enabled: boolean;
}

export interface Settings {
  language: "pl" | "en";
  theme: "system" | "light" | "dark";
  visible_id: boolean;
  default_modes: Record<string, Mode>;
  enabled_categories: Record<string, boolean>;
  auto_delete_days: number;
  output_suffix: string;
  custom_terms: [string, string][];
  custom_regex: [string, string][];
  ai_guard: boolean;
}

export interface VaultStatus {
  initialized: boolean;
  unlocked: boolean;
  sessions: number;
}

export interface Meta {
  version: string;
  categories: Category[];
  formats: string[];
  settings: Settings;
  vault: VaultStatus;
}

export interface Occ {
  oid: string;
  eid: string;
  start: number;
  end: number;
}

export interface Unit {
  id: string;
  text: string;
  loc: string;
  kind: string;
  preview: boolean;
  occ: Occ[];
}

export interface SheetCell {
  ref: string;
  unit: string | null;
  value: string;
}

export interface DocView {
  id: string;
  name: string;
  path: string;
  format: string;
  units: Unit[];
  layout:
    | { type: "sheets"; sheets: { name: string; rows: SheetCell[][] }[] }
    | { type: "sections"; sections: { title: string; units: string[] }[] }
    | null;
}

export interface EntityView {
  id: string;
  category: string;
  label: string;
  count: number;
  mode: Mode;
  enabled: boolean;
  token: string;
  preview: string;
  manual: boolean;
}

export interface Snapshot {
  job_id?: string;
  errors?: { path: string; code: string; message: string }[];
  entities: EntityView[];
  docs?: DocView[];
}

export interface ExportResult {
  session_id: string;
  files: string[];
  warnings: { file: string; leaks: number; parts: string[] }[];
  instruction: string;
  stats: { entities: number; occurrences: number; redacted: number };
}

export interface SessionSummary {
  id: string;
  created: number;
  files: string[];
  counts: Record<string, number>;
  label?: string;
}

export interface RestoreMatch {
  id: string;
  unit_id: string;
  loc: string;
  start: number;
  end: number;
  found: string;
  replacement: string;
  kind: "token" | "fake" | "fuzzy";
  sure: boolean;
  entry: number;
  context: string;
  note: string;
}

export interface RestoreReport {
  job_id: string;
  session_id: string | null;
  candidates: { id: string; reasons: string[]; score: number; summary?: SessionSummary }[];
  matches: RestoreMatch[];
  unknown_tokens: { unit_id: string; loc: string; found: string; token: string; context: string }[];
  missing: { entry: number; category: string; mode: string; replacement: string; original: string }[];
  stats: { replacements: number; uncertain: number; unknown: number; missing: number };
  is_text: boolean;
  recent?: SessionSummary[];
}

export class EngineError extends Error {
  code: string;
  detail?: string;
  constructor(code: string, message: string, detail?: string) {
    super(message);
    this.code = code;
    this.detail = detail;
  }
}

const inTauri = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

/** Tylko `npm run dev` w zwykłej przeglądarce (scripts/dev_bridge.py). W buildzie ten kod jest usuwany. */
async function devBridge<T>(method: string, params: Record<string, unknown>): Promise<T> {
  const r = await fetch("http://127.0.0.1:1421/", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ method, params }) });
  const body = await r.json();
  if (body.error) throw new EngineError(body.error.code, body.error.message);
  return body.result as T;
}

export async function call<T = unknown>(method: string, params: Record<string, unknown> = {}): Promise<T> {
  if (import.meta.env.DEV && !inTauri) return devBridge<T>(method, params);
  try {
    return await invoke<T>("engine_call", { method, params });
  } catch (e) {
    const err = e as { code?: string; message?: string; detail?: string } | string;
    if (typeof err === "string") throw new EngineError("internal", err);
    throw new EngineError(err.code ?? "internal", err.message ?? String(e), err.detail);
  }
}

const noTauri = <T,>(v: T) => Promise.resolve(v);

export const keychain = {
  get: () => (inTauri ? invoke<string | null>("keychain_get") : noTauri<string | null>(null)),
  set: (key: string) => (inTauri ? invoke<void>("keychain_set", { key }) : noTauri<void>(undefined)),
  remove: () => (inTauri ? invoke<void>("keychain_delete") : noTauri<void>(undefined)),
};

export const startupFiles = () => (inTauri ? invoke<string[]>("startup_files") : noTauri<string[]>([]));

export const restartEngine = () => (inTauri ? invoke<void>("engine_restart") : noTauri<void>(undefined));

/** Strażnik AI: pytanie przy uruchomieniu ChatGPT/Claude + start w tle z systemem. */
export const guard = {
  set: (enabled: boolean) => invoke<void>("guard_set", { enabled }),
  openMain: () => invoke<void>("guard_open_main"),
  close: () => invoke<void>("guard_close"),
};
