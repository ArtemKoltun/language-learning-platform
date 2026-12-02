import { StudyPage } from "../pages/study/ui/StudyPage";
import "./globals.css";

export function App() {
  return (
    <div className="shell">
      <header className="app-header">
        <span className="app-mark" lang="ja" aria-hidden="true">
          あ
        </span>
        <h1>Практика японского</h1>
      </header>
      <StudyPage />
    </div>
  );
}
