import { useCallback, useEffect, useState } from "react";

import { getSession, login } from "../infrastructure/diaryApi";
import { errorMessage } from "../infrastructure/http";

export type Access = "loading" | "login" | "diary" | "demo";

export function useSession() {
  const [access, setAccess] = useState<Access>("loading");
  const [error, setError] = useState("");
  const start = useCallback(() => setAccess("diary"), []);
  const end = useCallback(() => setAccess("login"), []);

  useEffect(() => {
    getSession().then(
      ({ authenticated, demo }) => setAccess(demo ? "demo" : authenticated ? "diary" : "login"),
      (failure: unknown) => setError(errorMessage(failure)),
    );
  }, []);

  return { access, error, start, end };
}

export function useLogin(onLogin: () => void) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(password: string) {
    setBusy(true);
    setError("");
    try {
      await login(password);
      onLogin();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  return { error, busy, submit };
}
