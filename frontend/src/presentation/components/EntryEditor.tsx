import { useState } from "react";

import type { Entry } from "../../domain/entry";

interface Props {
  entry: Entry;
  onSave: (text: string, date: string) => void;
  onCancel: () => void;
}

export function EntryEditor({ entry, onSave, onCancel }: Props) {
  const [text, setText] = useState(entry.text);
  const [date, setDate] = useState(entry.entry_date);
  return (
    <>
      <input
        type="date"
        aria-label="Nova data"
        value={date}
        onChange={(event) => setDate(event.target.value)}
      />
      <div>
        <textarea
          aria-label="Texto da anotação"
          rows={6}
          autoFocus
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <div className="actions">
          <button className="primary" onClick={() => onSave(text, date || entry.entry_date)}>
            Salvar
          </button>
          <button onClick={onCancel}>Cancelar</button>
        </div>
      </div>
    </>
  );
}
