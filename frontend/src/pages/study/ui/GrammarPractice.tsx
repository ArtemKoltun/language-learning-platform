import { useEffect, useRef } from "react";

import type { AnswerScript } from "../api/study";
import type { GrammarFeedback } from "../api/grammar";
import { useGrammarPractice } from "../model/useGrammarPractice";
import { AnswerForm } from "./AnswerForm";
import { scriptInstruction } from "./scriptInstruction";
import styles from "./study.module.css";

function GrammarResult({
  feedback,
  requiredScript,
  next,
}: {
  feedback: GrammarFeedback;
  requiredScript: AnswerScript | null;
  next: () => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  const titles = {
    correct: "Верно",
    missing_particle: "Пропущена частица",
    wrong_particle: "Другая частица",
    missing_desu: "Пропущено です",
    incorrect: "Ответ отличается от примера",
    revealed: "Пример ответа",
    wrong_script: "Нужно другое написание",
  };
  useEffect(() => {
    heading.current?.focus();
  }, []);

  return (
    <>
      <h2
        ref={heading}
        tabIndex={-1}
        className={
          feedback.diagnosis === "correct" ? styles.correct : styles.retry
        }
      >
        {titles[feedback.diagnosis]}
      </h2>
      {feedback.diagnosis === "wrong_script" && requiredScript && (
        <p>{scriptInstruction[requiredScript]}</p>
      )}
      {(feedback.diagnosis === "missing_particle" ||
        feedback.diagnosis === "wrong_particle") && (
        <p>
          Здесь нужна частица <span lang="ja">{feedback.particle}</span>.
        </p>
      )}
      <ul
        className={styles.grammarAnswers}
        aria-label="Допустимые ответы"
        lang="ja"
      >
        {feedback.accepted_ja.map((answer) => (
          <li key={answer}>{answer}</li>
        ))}
      </ul>
      <button className={styles.primary} type="button" onClick={next}>
        Следующее упражнение
      </button>
    </>
  );
}

export function GrammarPractice() {
  const practice = useGrammarPractice();
  const { lessons, lessonId, view, busy } = practice;
  const selected =
    lessons.state === "ready"
      ? lessons.items.find(({ id }) => id === lessonId)
      : undefined;
  const prompt =
    view.state === "exercise" ? view.prompts[view.position] : undefined;

  return (
    <div className={styles.layout}>
      <aside className={styles.sidebar} aria-labelledby="grammar-lessons">
        <h2 id="grammar-lessons">Уроки грамматики</h2>
        {lessons.state === "loading" && <p role="status">Загружаем уроки…</p>}
        {lessons.state === "ready" && (
          <ul className={styles.lessons}>
            {lessons.items.map((lesson) => (
              <li key={lesson.id}>
                <button
                  type="button"
                  className={styles.lesson}
                  aria-pressed={lesson.id === lessonId}
                  disabled={busy}
                  onClick={() => practice.chooseLesson(lesson.id)}
                >
                  <span>{lesson.title}</span>
                  <small>Заданий · {lesson.exercise_count}</small>
                </button>
              </li>
            ))}
          </ul>
        )}
      </aside>
      <main className={styles.card} aria-label="Практика грамматики">
        {lessons.state === "error" && (
          <>
            <h2 role="alert">Уроки не загрузились</h2>
            <button
              type="button"
              className={styles.secondary}
              onClick={practice.reloadLessons}
            >
              Повторить
            </button>
          </>
        )}
        {lessons.state === "ready" && !selected && (
          <>
            <h2>Нет упражнений по грамматике</h2>
            <p>Импортируйте встроенный урок или заметки с упражнениями.</p>
            <button
              type="button"
              className={styles.secondary}
              onClick={practice.reloadLessons}
            >
              Обновить список
            </button>
          </>
        )}
        {selected && (view.state === "idle" || view.state === "done") && (
          <>
            <h2>
              {view.state === "done" ? "Упражнения пройдены" : selected.title}
            </h2>
            <button
              className={styles.primary}
              type="button"
              onClick={() => void practice.start()}
            >
              {view.state === "done" ? "Начать заново" : "Начать практику"}
            </button>
          </>
        )}
        {view.state === "loading" && <p role="status">Загружаем упражнения…</p>}
        {view.state === "error" && (
          <>
            <h2 role="alert">Упражнения не загрузились</h2>
            <button
              className={styles.secondary}
              type="button"
              onClick={() => void practice.start()}
            >
              Повторить
            </button>
          </>
        )}
        {(view.state === "changed" || view.state === "empty") && (
          <>
            <h2 role="status">
              {view.state === "changed"
                ? "Материалы урока обновились"
                : "В уроке пока нет упражнений"}
            </h2>
            <button
              className={styles.secondary}
              type="button"
              onClick={practice.reloadLessons}
            >
              Обновить список
            </button>
          </>
        )}
        {prompt &&
          view.state === "exercise" &&
          (view.feedback ? (
            <GrammarResult
              feedback={view.feedback}
              requiredScript={prompt.required_script}
              next={practice.next}
            />
          ) : (
            <>
              <p className={styles.instruction}>
                {prompt.rule_title} · {view.position + 1} из{" "}
                {view.prompts.length}
              </p>
              <h2>{prompt.prompt_ru}</h2>
              <AnswerForm
                key={prompt.revision}
                busy={busy}
                error={practice.answerError}
                requiredScript={prompt.required_script}
                submit={(answer) => void practice.submit(answer)}
              />
            </>
          ))}
      </main>
    </div>
  );
}
