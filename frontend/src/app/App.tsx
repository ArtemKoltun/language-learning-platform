import { useState } from "react";

import { GrammarPractice } from "../pages/study/ui/GrammarPractice";
import { StudyPage } from "../pages/study/ui/StudyPage";
import "./globals.css";

export function App() {
  const [mode, setMode] = useState<"words" | "grammar">("words");

  return (
    <div className="shell">
      <header className="app-header">
        <span className="app-mark" lang="ja" aria-hidden="true">
          あ
        </span>
        <h1>Практика японского</h1>
      </header>
      <nav className="practice-modes" aria-label="Режим занятия">
        <button
          type="button"
          aria-pressed={mode === "words"}
          onClick={() => setMode("words")}
        >
          Слова
        </button>
        <button
          type="button"
          aria-pressed={mode === "grammar"}
          onClick={() => setMode("grammar")}
        >
          Грамматика
        </button>
      </nav>
      {mode === "words" ? <StudyPage /> : <GrammarPractice />}
    </div>
  );
}
