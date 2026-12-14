export interface SlideCode {
  language: string;
  content: string;
  output?: string;
}

export interface SlidePoint {
  text: string;
  highlight?: boolean;
}

export type SlideLayout =
  | "cover" | "bullets" | "code" | "summary" | "exercise"
  | "intro" | "objectives" | "concept" | "result" | "case"
  | "compare" | "flow" | "mistakes" | "answer";

export type CoverTheme = "code" | "math" | "physics" | "history" | "general";

export interface FlowStep {
  label: string;
  desc: string;
}

export interface CompareRow {
  aspect: string;
  a: string;
  b: string;
}

export interface CompareSpec {
  a_name: string;
  b_name: string;
  rows: CompareRow[];
}

export interface Mistake {
  wrong: string;
  fix: string;
  why: string;
}

export interface Solution {
  q: string;
  a: string;
  why: string;
}

export interface Slide {
  layout: SlideLayout;
  title: string;
  subtitle?: string;
  points?: SlidePoint[];
  code?: SlideCode;
  explanation?: string;
  note?: string;
  theme?: CoverTheme;
  en_title?: string;
  category?: string;
  level?: string;
  tagline?: string;
  scenario?: string;
  example?: string;
  steps?: SlidePoint[];
  flow?: FlowStep[];
  compare?: CompareSpec;
  mistakes?: Mistake[];
  solutions?: Solution[];
}

export interface Deck {
  id: string;
  title: string;
  subtitle?: string;
  audience: string;
  prompt: string;
  slides: Slide[];
  created_at: string;
}

export interface DeckSummary {
  id: string;
  title: string;
  subtitle?: string;
  audience: string;
  slide_count: number;
  created_at: string;
  updated_at: string;
  cover_slide?: Slide | null;
}

export interface LectureSegment {
  text: string;
  target: string;
}

export interface ApiError {
  detail: { code: string; message: string } | string;
}

export type JobStageStatus = "pending" | "running" | "done" | "failed" | "skipped";

export interface JobStage {
  name: string;
  label: string;
  status: JobStageStatus;
  ms: number | null;
  error_code: string | null;
}

export interface JobState {
  task_id: string;
  status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
  error_code: string | null;
  error_message: string | null;
  cancel_requested: boolean;
  deck_id: string | null;
  slides: number;
  model: string;
  thinking_mode: string;
  content_mode: string | null;
  total_ms: number | null;
  llm_call_count: number;
  stages: JobStage[];
}