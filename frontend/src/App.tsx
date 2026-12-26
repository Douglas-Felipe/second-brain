import { useCallback, useEffect, useState } from "react";

import { errorMessage, getSession } from "./api";
import { Diary } from "./Diary";
import { Login } from "./Login";

export function App() {
  const [access, setAccess] = useState<"loading" | "login" | "diary" | "demo">("loading");
  const [error, setError] = useState("");
  // Fica aqui para sobreviver a uma sessão expirada.
  const [draft, setDraft] = useState("");
  const endSession = useCallback(() => setAccess("login"), []);

  useEffect(() => {
    getSession().then(
      ({ authenticated, demo }) => setAccess(demo ? "demo" : authenticated ? "diary" : "login"),
      (failure: unknown) => setError(errorMessage(failure)),
    );
  }, []);

  if (error) {
    return (
      <main className="login">
        <h1>Segundo cérebro</h1>
        <p role="alert">{error}</p>
      </main>
    );
  }
  if (access === "loading") return null;
  if (access === "login") return <Login onLogin={() => setAccess("diary")} />;
  return (
    <Diary
      demo={access === "demo"}
      draft={draft}
      onDraft={setDraft}
      onSessionEnd={endSession}
    />
  );
}
