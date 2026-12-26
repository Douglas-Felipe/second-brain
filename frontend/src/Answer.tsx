import type { Source } from "./api";
import { formatDate } from "./dates";

export interface Turn {
  question: string;
  text: string;
  sources: Source[];
  state: "writing" | "done" | "stopped";
  grounded: boolean;
  partial: boolean;
}

interface Props {
  turn: Turn;
  onOpen: (entryId: number) => void;
}

export function Answer({ turn, onOpen }: Props) {
  const dates = new Map(turn.sources.map((source) => [source.entry_id, source.entry_date]));
  // Os números ímpares são os identificadores capturados.
  const parts = turn.text.split(/\[#(\d+)\]/);
  return (
    <article className="row turn">
      <h3>{turn.question}</h3>
      <div className="answer" aria-live="polite" aria-busy={turn.state === "writing"}>
        {turn.text === "" && turn.state === "writing" && <p>Procurando no diário…</p>}
        {turn.text !== "" && (
          <p className="literal">
            {parts.map((part, index) => {
              if (index % 2 === 0) return part;
              const date = dates.get(Number(part));
              const label = date ? formatDate(date) : "fonte";
              return (
                <button
                  key={index}
                  className="citation"
                  aria-label={`Abrir anotação de ${label}`}
                  onClick={() => onOpen(Number(part))}
                >
                  {label}
                </button>
              );
            })}
          </p>
        )}
        {turn.state === "stopped" && <p className="notice">Resposta interrompida.</p>}
        {turn.state === "done" && !turn.grounded && (
          <p className="notice">Esta resposta não cita nenhuma anotação.</p>
        )}
        {turn.partial && (
          <p className="notice">
            Resultado parcial: a busca por significado não cobriu todas as anotações.
          </p>
        )}
      </div>
    </article>
  );
}
