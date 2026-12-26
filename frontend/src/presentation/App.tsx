import { useState } from "react";

import { useSession } from "../application/useSession";
import { DiaryPage } from "./pages/DiaryPage";
import { LoginPage } from "./pages/LoginPage";

export function App() {
  const session = useSession();
  // Fica aqui para sobreviver a uma sessão expirada.
  const [draft, setDraft] = useState("");

  if (session.error) {
    return (
      <main className="login">
        <h1>Segundo cérebro</h1>
        <p role="alert">{session.error}</p>
      </main>
    );
  }
  if (session.access === "loading") return null;
  if (session.access === "login") return <LoginPage onLogin={session.start} />;
  return (
    <DiaryPage
      demo={session.access === "demo"}
      draft={draft}
      onDraft={setDraft}
      onSessionEnd={session.end}
    />
  );
}
