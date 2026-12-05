import { postJson, request } from "../../../shared/api/http";

export interface Lesson {
  id: string;
  title: string;
  word_count: number;
}

export interface Presentation {
  id: string;
  lesson_id: string;
  word_id: string;
  prompt_ru: string;
}

export type Submission =
  { action: "answer"; answer: string } | { action: "dont_know" };

export interface SemanticAssessment {
  verdict: "correct" | "incorrect" | "unverified";
  similarity: number;
  explanation_ru: string;
}

export interface ReviewResult {
  verdict: "correct" | "incorrect" | "unverified";
  answer_ja: string | null;
  accepted_ja: string[];
  next_due_at: string | null;
  first_recall: "remembered" | "not_remembered" | null;
  semantic: SemanticAssessment | null;
}

const presentations = "/api/study/presentations";

export async function loadLessons(signal: AbortSignal): Promise<Lesson[]> {
  const response = await request("/api/study/lessons", { signal });
  return (await response.json()) as Lesson[];
}

export async function loadCard(lessonId: string): Promise<Presentation | null> {
  const response = await postJson(presentations, { lesson_id: lessonId });
  return response.status === 204
    ? null
    : ((await response.json()) as Presentation);
}

export async function gradeCard(
  id: string,
  submission: Submission,
): Promise<ReviewResult> {
  const response = await postJson(
    `${presentations}/${encodeURIComponent(id)}/answer`,
    submission,
  );
  return (await response.json()) as ReviewResult;
}
