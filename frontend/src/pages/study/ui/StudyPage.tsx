import { useStudySession } from "../model/useStudySession";
import { AnswerForm } from "./AnswerForm";
import { Feedback } from "./Feedback";
import styles from "./study.module.css";

const words = new Intl.PluralRules("ru");
const wordForms = {
  one: "слово",
  few: "слова",
  many: "слов",
  other: "слова",
  zero: "слов",
  two: "слова",
};

export function StudyPage() {
  const session = useStudySession();
  const { lessons, lessonId, view, busy } = session;
  const lesson =
    lessons.state === "ready"
      ? lessons.items.find(({ id }) => id === lessonId)
      : undefined;

  return (
    <div className={styles.layout}>
      <aside className={styles.sidebar} aria-labelledby="lessons-heading">
        <h2 id="lessons-heading">Уроки</h2>
        {lessons.state === "loading" && <p role="status">Загружаем уроки…</p>}
        {lessons.state === "error" && (
          <>
            <p role="alert">Не удалось загрузить уроки.</p>
            <button
              type="button"
              className={styles.secondary}
              onClick={session.retryLessons}
            >
              Повторить
            </button>
          </>
        )}
        {lessons.state === "ready" && (
          <ul className={styles.lessons}>
            {lessons.items.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  className={styles.lesson}
                  aria-pressed={item.id === lessonId}
                  disabled={busy || item.word_count === 0}
                  onClick={() => session.chooseLesson(item.id)}
                >
                  <span>{item.title}</span>
                  <small>
                    {item.word_count} {wordForms[words.select(item.word_count)]}
                  </small>
                </button>
              </li>
            ))}
          </ul>
        )}
      </aside>

      <main className={styles.card} aria-label="Занятие">
        {lessons.state === "error" && <h2>Подключение к учебной базе</h2>}
        {lessons.state === "ready" && lesson === undefined && (
          <>
            <h2>Нет уроков со словами</h2>
            <p>
              Импортируйте встроенный урок или свой словарь, чтобы начать
              занятие.
            </p>
            <button
              type="button"
              className={styles.secondary}
              onClick={session.retryLessons}
            >
              Обновить список
            </button>
          </>
        )}
        {lesson && view.state === "idle" && (
          <>
            <h2>{lesson.title}</h2>
            <button
              className={styles.primary}
              type="button"
              onClick={() => void session.nextCard()}
            >
              Начать занятие
            </button>
          </>
        )}
        {view.state === "loading" && <p role="status">Загружаем карточку…</p>}
        {view.state === "card" && (
          <>
            <p className={styles.instruction}>Переведите на японский</p>
            <h2 className={styles.prompt}>{view.card.prompt_ru}</h2>
            <AnswerForm
              key={view.card.id}
              busy={busy}
              error={session.answerError}
              requiredScript={view.card.required_script}
              submit={(submission) => void session.submitAnswer(submission)}
            />
          </>
        )}
        {view.state === "feedback" && (
          <Feedback
            result={view.result}
            nextCard={() => void session.nextCard()}
          />
        )}
        {view.state === "done" && (
          <>
            <h2>Пока всё</h2>
            <p role="status">Сейчас нет доступных карточек.</p>
            <button
              type="button"
              className={styles.secondary}
              onClick={() => void session.nextCard()}
            >
              Проверить очередь
            </button>
          </>
        )}
        {(view.state === "error" || view.state === "stale") && (
          <>
            <h2 role="alert">
              {view.state === "stale"
                ? "Карточка уже обновилась"
                : "Карточка не загрузилась"}
            </h2>
            <button
              type="button"
              className={styles.primary}
              onClick={() => void session.nextCard()}
            >
              Получить карточку
            </button>
          </>
        )}
      </main>
    </div>
  );
}
