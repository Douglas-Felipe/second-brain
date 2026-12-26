import { useState, type KeyboardEvent } from "react";

import { today } from "../../domain/dates";

interface Props {
  draft: string;
  onDraft: (text: string) => void;
  readOnly: boolean;
  asking: boolean;
  onSave: (text: string, date: string) => Promise<boolean>;
  onAsk: (question: string) => void;
  onStop: () => void;
}

export function Composer({ draft, onDraft, readOnly, asking, onSave, onAsk, onStop }: Props) {
  // Vazia significa hoje, mesmo que a página fique aberta de um dia para o outro.
  const [date, setDate] = useState("");
  const [saving, setSaving] = useState(false);

  async function save() {
    if (readOnly || saving) return;
    setSaving(true);
    if (await onSave(draft, date || today())) setDate("");
    setSaving(false);
  }

  function shortcut(event: KeyboardEvent) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      void save();
    }
  }

  return (
    <section className="row composer" aria-label="Escrever">
      {!readOnly && (
        <input
          type="date"
          aria-label="Data da anotação"
          value={date || today()}
          onChange={(event) => setDate(event.target.value)}
        />
      )}
      <div>
        <label htmlFor="draft">
          {readOnly ? "O que você quer saber?" : "O que você fez ou quer saber?"}
        </label>
        <textarea
          id="draft"
          rows={4}
          value={draft}
          aria-keyshortcuts={readOnly ? undefined : "Control+Enter"}
          onChange={(event) => onDraft(event.target.value)}
          onKeyDown={shortcut}
        />
        <div className="actions">
          {!readOnly && (
            <button className="primary" disabled={saving} onClick={() => void save()}>
              Guardar
            </button>
          )}
          {asking ? (
            <button onClick={onStop}>Parar</button>
          ) : (
            <button onClick={() => onAsk(draft)}>Perguntar</button>
          )}
        </div>
      </div>
    </section>
  );
}
