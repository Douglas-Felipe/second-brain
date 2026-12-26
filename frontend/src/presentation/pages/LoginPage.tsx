import { useState, type FormEvent } from "react";

import { useLogin } from "../../application/useSession";

export function LoginPage({ onLogin }: { onLogin: () => void }) {
  const [password, setPassword] = useState("");
  const { error, busy, submit } = useLogin(onLogin);

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void submit(password);
  }

  return (
    <main className="login">
      <h1>Segundo cérebro</h1>
      <form onSubmit={handleSubmit}>
        <label htmlFor="password">Senha</label>
        <input
          id="password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <button className="primary" disabled={busy}>
          Entrar
        </button>
        {error && <p role="alert">{error}</p>}
      </form>
    </main>
  );
}
