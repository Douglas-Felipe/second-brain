import { formatDate } from "../../domain/dates";
import type { Entry } from "../../domain/entry";

interface Props {
  entry: Entry;
  readOnly: boolean;
  onRetry: () => void;
  onEdit: () => void;
  onDelete: () => void;
}

export function EntryItem({ entry, readOnly, onRetry, onEdit, onDelete }: Props) {
  return (
    <>
      <time dateTime={entry.entry_date}>{formatDate(entry.entry_date)}</time>
      <div>
        <p className="literal">{entry.text}</p>
        <div className="actions">
          <span className={`status ${entry.status}`}>{entry.status}</span>
          {!readOnly && (
            <>
              {entry.status === "falhou" && (
                <button className="quiet" onClick={onRetry}>
                  Tentar de novo
                </button>
              )}
              <button className="quiet" onClick={onEdit}>
                Editar
              </button>
              <button className="quiet" onClick={onDelete}>
                Excluir
              </button>
            </>
          )}
        </div>
      </div>
    </>
  );
}
