import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";

import type { AnswerScript, Submission } from "../api/study";
import { scriptInstruction } from "./scriptInstruction";
import styles from "./study.module.css";

interface Props {
  busy: boolean;
  error: boolean;
  requiredScript?: AnswerScript | null;
  submit: (submission: Submission) => void;
}

export function AnswerForm({ busy, error, requiredScript, submit }: Props) {
  const [answer, setAnswer] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const composing = useRef(false);
  const written = answer.trim();

  useEffect(() => {
    input.current?.focus();
  }, []);

  function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (written && !busy && !composing.current)
      submit({ action: "answer", answer: written });
  }

  function checkComposition(event: KeyboardEvent<HTMLInputElement>) {
    if (
      event.key === "Enter" &&
      (composing.current ||
        event.nativeEvent.isComposing ||
        event.nativeEvent.keyCode === 229)
    ) {
      event.preventDefault();
    }
  }

  return (
    <form className={styles.form} onSubmit={send} aria-busy={busy}>
      <label className={styles.label} htmlFor="study-answer">
        Ответ на японском
      </label>
      {requiredScript && (
        <p id="answer-script">{scriptInstruction[requiredScript]}</p>
      )}
      <input
        ref={input}
        id="study-answer"
        className={styles.answerInput}
        lang="ja"
        aria-describedby={requiredScript ? "answer-script" : undefined}
        placeholder="Введите ответ"
        value={answer}
        readOnly={busy}
        maxLength={4096}
        autoComplete="off"
        autoCapitalize="none"
        spellCheck={false}
        onChange={(event) => setAnswer(event.target.value)}
        onCompositionStart={() => {
          composing.current = true;
        }}
        onCompositionEnd={() => {
          composing.current = false;
        }}
        onKeyDown={checkComposition}
      />
      {error && <p role="alert">Ответ не отправился. Попробуйте ещё раз.</p>}
      <div className={styles.actions}>
        <button
          className={styles.primary}
          type="submit"
          disabled={!written || busy}
        >
          {busy ? "Проверяем…" : "Проверить"}
        </button>
        <button
          className={styles.secondary}
          type="button"
          disabled={busy}
          onClick={() => submit({ action: "dont_know" })}
        >
          Не знаю
        </button>
      </div>
    </form>
  );
}
