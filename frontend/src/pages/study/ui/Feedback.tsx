import { useEffect, useRef } from "react";

import type { ReviewResult } from "../api/study";
import { scriptInstruction } from "./scriptInstruction";
import styles from "./study.module.css";

const dueDate = new Intl.DateTimeFormat("ru-RU", {
  dateStyle: "long",
  timeStyle: "short",
});

const verdicts = {
  correct: "Верно",
  incorrect: "Нужен повтор",
  unverified: "Ответ не проверен",
};

interface Props {
  result: ReviewResult;
  nextCard: () => void;
}

export function Feedback({ result, nextCard }: Props) {
  const heading = useRef<HTMLHeadingElement>(null);
  const alternatives = result.accepted_ja.filter(
    (answer) => answer !== result.answer_ja,
  );

  useEffect(() => {
    heading.current?.focus();
  }, []);

  return (
    <>
      <h2
        ref={heading}
        tabIndex={-1}
        className={result.verdict === "correct" ? styles.correct : styles.retry}
      >
        {verdicts[result.verdict]}
      </h2>
      {result.script_mismatch && (
        <p>{scriptInstruction[result.script_mismatch]}</p>
      )}
      {result.answer_ja && (
        <p className={styles.japanese} lang="ja">
          {result.answer_ja}
        </p>
      )}
      {result.first_recall === "remembered" && (
        <p>Вы вспомнили слово при первом показе.</p>
      )}
      <dl className={styles.details}>
        {alternatives.length > 0 && (
          <div>
            <dt>Также принимается</dt>
            <dd lang="ja">{alternatives.join("・")}</dd>
          </div>
        )}
        {result.next_due_at && (
          <div>
            <dt>Следующий повтор</dt>
            <dd>
              <time dateTime={result.next_due_at}>
                {dueDate.format(new Date(result.next_due_at))}
              </time>
            </dd>
          </div>
        )}
      </dl>
      <button className={styles.primary} type="button" onClick={nextCard}>
        Следующая карточка
      </button>
    </>
  );
}
