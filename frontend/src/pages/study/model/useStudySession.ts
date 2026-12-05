import { useEffect, useRef, useState } from "react";

import { HttpError } from "../../../shared/api/http";
import { gradeCard, loadCard, loadLessons } from "../api/study";
import type {
  Lesson,
  Presentation,
  ReviewResult,
  Submission,
} from "../api/study";

type Lessons =
  { state: "loading" | "error" } | { state: "ready"; items: Lesson[] };

type View =
  | { state: "idle" | "loading" | "done" | "error" | "stale" }
  | { state: "card"; card: Presentation }
  | { state: "feedback"; result: ReviewResult };

export function useStudySession() {
  const [lessons, setLessons] = useState<Lessons>({ state: "loading" });
  const [loadVersion, setLoadVersion] = useState(0);
  const [lessonId, setLessonId] = useState<string>();
  const [view, setView] = useState<View>({ state: "idle" });
  const [busy, setBusy] = useState(false);
  const [answerError, setAnswerError] = useState<false | "send" | "online">(
    false,
  );
  const inFlight = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    void loadLessons(controller.signal).then(
      (items) => {
        if (controller.signal.aborted) return;
        setLessons({ state: "ready", items });
        setLessonId((current) =>
          items.some((lesson) => lesson.id === current && lesson.word_count > 0)
            ? current
            : items.find((lesson) => lesson.word_count > 0)?.id,
        );
      },
      () => {
        if (!controller.signal.aborted) setLessons({ state: "error" });
      },
    );
    return () => controller.abort();
  }, [loadVersion]);

  function retryLessons() {
    setLessons({ state: "loading" });
    setLoadVersion((version) => version + 1);
  }

  function chooseLesson(id: string) {
    if (inFlight.current || id === lessonId) return;
    setLessonId(id);
    setView({ state: "idle" });
    setAnswerError(false);
  }

  async function nextCard() {
    if (lessonId === undefined || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setAnswerError(false);
    setView({ state: "loading" });
    try {
      const card = await loadCard(lessonId);
      setView(card ? { state: "card", card } : { state: "done" });
    } catch {
      setView({ state: "error" });
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  async function submitAnswer(submission: Submission) {
    if (view.state !== "card" || inFlight.current) return;
    const { card } = view;
    inFlight.current = true;
    setBusy(true);
    setAnswerError(false);
    try {
      const result = await gradeCard(card.id, submission);
      setView({ state: "feedback", result });
    } catch (error) {
      if (error instanceof HttpError && error.status === 409) {
        setView({ state: "stale" });
      } else {
        setAnswerError(
          error instanceof HttpError && error.status === 503
            ? "online"
            : "send",
        );
      }
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return {
    lessons,
    lessonId,
    view,
    busy,
    answerError,
    retryLessons,
    chooseLesson,
    nextCard,
    submitAnswer,
  };
}
