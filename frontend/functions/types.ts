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

export interface DeckContent {
  title: string;
  subtitle?: string;
  audience: string;
  slides: Slide[];
}

export interface OutlineSlide {
  title: string;
  layout: SlideLayout;
  purpose: string;
}

export interface Outline {
  title: string;
  subtitle?: string;
  audience: string;
  goals: string[];
  slides: OutlineSlide[];
}

export type ChatJson = (system: string, user: string) => Promise<Record<string, unknown>>;