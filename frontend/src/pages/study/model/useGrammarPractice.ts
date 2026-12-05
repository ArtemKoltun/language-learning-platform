import { useEffect, useRef, useState } from "react";

import { HttpError } from "../../../shared/api/http";
import { gradeGrammar, grammarLessons, grammarPrompts } from "../api/grammar";
import type {
  GrammarFeedback,
  GrammarLesson,
  GrammarPrompt,
} from "../api/grammar";
import type { Submission } from "../api/study";

type Lessons =
  { state: "loading" | "error" } | { state: "ready"; items: GrammarLesson[] };
type View =
  | { state: "idle" | "loading" | "error" | "changed" | "empty" | "done" }
  | {
      state: "exercise";
      prompts: GrammarPrompt[];
      position: number;
      feedback?: GrammarFeedback;
    };

export function useGrammarPractice() {
  const [lessons, setLessons] = useState<Lessons>({ state: "loading" });
  const [loadVersion, setLoadVersion] = useState(0);
  const [lessonId, setLessonId] = useState("");
  const [view, setView] = useState<View>({ state: "idle" });
  const [busy, setBusy] = useState(false);
  const [answerError, setAnswerError] = useState<false | "send" | "online">(
    false,
  );
  const inFlight = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    void grammarLessons(controller.signal).then(
      (items) => {
        if (controller.signal.aborted) return;
        setLessons({ state: "ready", items });
        setLessonId(items[0]?.id ?? "");
      },
      () => {
        if (!controller.signal.aborted) setLessons({ state: "error" });
      },
    );
    return () => controller.abort();
  }, [loadVersion]);

  function reloadLessons() {
    setLessons({ state: "loading" });
    setView({ state: "idle" });
    setLoadVersion((version) => version + 1);
  }

  function chooseLesson(id: string) {
    if (inFlight.current) return;
    setLessonId(id);
    setView({ state: "idle" });
  }

  async function start() {
    if (!lessonId || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setAnswerError(false);
    setView({ state: "loading" });
    try {
      const prompts = await grammarPrompts(lessonId);
      setView(
        prompts.length
          ? { state: "exercise", prompts, position: 0 }
          : { state: "empty" },
      );
    } catch (error) {
      setView({
        state:
          error instanceof HttpError && error.status === 404
            ? "changed"
            : "error",
      });
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  async function submit(submission: Submission) {
    if (view.state !== "exercise" || view.feedback || inFlight.current) return;
    const { prompts, position } = view;
    inFlight.current = true;
    setBusy(true);
    setAnswerError(false);
    try {
      const answer = submission.action === "answer" ? submission.answer : null;
      const feedback = await gradeGrammar(lessonId, prompts[position], answer);
      setView({ ...view, feedback });
    } catch (error) {
      if (
        error instanceof HttpError &&
        (error.status === 404 || error.status === 409)
      ) {
        setView({ state: "changed" });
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

  function next() {
    if (view.state !== "exercise" || !view.feedback) return;
    const position = view.position + 1;
    setView(
      position < view.prompts.length
        ? { state: "exercise", prompts: view.prompts, position }
        : { state: "done" },
    );
  }

  return {
    lessons,
    lessonId,
    view,
    busy,
    answerError,
    reloadLessons,
    chooseLesson,
    start,
    submit,
    next,
  };
}
