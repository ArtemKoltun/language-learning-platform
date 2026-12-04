import { postJson, request } from "../../../shared/api/http";
import type { SemanticAssessment } from "./study";

export interface GrammarLesson {
  id: string;
  title: string;
  exercise_count: number;
}

export interface GrammarPrompt {
  rule_id: string;
  exercise_id: string;
  rule_title: string;
  prompt_ru: string;
  revision: string;
}

export interface GrammarFeedback {
  diagnosis:
    | "correct"
    | "missing_particle"
    | "wrong_particle"
    | "missing_desu"
    | "incorrect"
    | "revealed"
    | "unverified";
  particle: string;
  accepted_ja: string[];
  semantic: SemanticAssessment | null;
}

export async function grammarLessons(
  signal: AbortSignal,
): Promise<GrammarLesson[]> {
  const response = await request("/api/grammar/lessons", { signal });
  return (await response.json()) as GrammarLesson[];
}

export async function grammarPrompts(
  lessonId: string,
): Promise<GrammarPrompt[]> {
  const query = new URLSearchParams({ lesson_id: lessonId });
  const response = await request(`/api/grammar/exercises?${query}`);
  return (await response.json()) as GrammarPrompt[];
}

export async function gradeGrammar(
  lessonId: string,
  prompt: GrammarPrompt,
  answer: string | null,
): Promise<GrammarFeedback> {
  const response = await postJson("/api/grammar/answer", {
    lesson_id: lessonId,
    rule_id: prompt.rule_id,
    exercise_id: prompt.exercise_id,
    revision: prompt.revision,
    answer,
  });
  return (await response.json()) as GrammarFeedback;
}
