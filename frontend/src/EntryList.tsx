import { useState } from "react";

import { type Entry, type EntryPage } from "./api";
import { Dialog } from "./Dialog";
import { formatDate } from "./dates";

export const PAGE_SIZE = 50;
const MAX_SHOWN = 200;

export interface Filter {
  start: string;
  end: string;
  limit: number;
}

interface Props {
  page: EntryPage | null;
  filter: Filter;
  onFilter: (filter: Filter) => void;
  readOnly: boolean;
  onUpdate: (id: number, text: string, date: string, version: number) => Promise<boolean>;
  onDelete: (id: number) => Promise<boolean>;
  onRetry: (id: number) => void;
}

function Editor({ entry, onSave, onCancel }: {
  entry: Entry;
  onSave: (text: string, date: string, version: number) => void;
  onCancel: () => void;
}) {
  const [text, setText] = useState(entry.text);
  const [date, setDate] = useState(entry.entry_date);
  // A lista se atualiza sozinha; vale a versão que a pessoa abriu.
  const [version] = useState(entry.version);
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
          <button className="primary" onClick={() => onSave(text, date || entry.entry_date, version)}>
            Salvar
          </button>
          <button onClick={onCancel}>Cancelar</button>
        </div>
      </div>
    </>
  );
}

export function EntryList({ page, filter, onFilter, readOnly, onUpdate, onDelete, onRetry }: Props) {
  const [editing, setEditing] = useState<number | null>(null);
  const [deleting, setDeleting] = useState<Entry | null>(null);
  const filtered = filter.start !== "" || filter.end !== "";

  return (
    <section aria-labelledby="entries-title">
      <div className="row list-header">
        <div>
          <h2 id="entries-title">Anotações</h2>
          <div className="filter">
            <label>
              De
              <input
                type="date"
                value={filter.start}
                onChange={(event) =>
                  onFilter({ ...filter, start: event.target.value, limit: PAGE_SIZE })
                }
              />
            </label>
            <label>
              Até
              <input
                type="date"
                value={filter.end}
                onChange={(event) =>
                  onFilter({ ...filter, end: event.target.value, limit: PAGE_SIZE })
                }
              />
            </label>
            {filtered && (
              <button onClick={() => onFilter({ start: "", end: "", limit: PAGE_SIZE })}>
                Limpar período
              </button>
            )}
          </div>
        </div>
      </div>
      {page?.total === 0 && (
        <div className="row">
          <p>
            {filtered
              ? "Nenhuma anotação neste período."
              : "Nada guardado ainda. Escreva acima o que você estudou ou fez hoje."}
          </p>
        </div>
      )}
      <ul>
        {page?.items.map((entry) => (
          <li key={entry.id} className="row">
            {editing === entry.id ? (
              <Editor
                entry={entry}
                onCancel={() => setEditing(null)}
                onSave={async (text, date, version) => {
                  if (await onUpdate(entry.id, text, date, version)) setEditing(null);
                }}
              />
            ) : (
              <>
                <time dateTime={entry.entry_date}>{formatDate(entry.entry_date)}</time>
                <div>
                  <p className="literal">{entry.text}</p>
                  <div className="actions">
                    <span className={`status ${entry.status}`}>{entry.status}</span>
                    {!readOnly && (
                      <>
                        {entry.status === "falhou" && (
                          <button className="quiet" onClick={() => onRetry(entry.id)}>
                            Tentar de novo
                          </button>
                        )}
                        <button className="quiet" onClick={() => setEditing(entry.id)}>
                          Editar
                        </button>
                        <button className="quiet" onClick={() => setDeleting(entry)}>
                          Excluir
                        </button>
                      </>
                    )}
                  </div>
                </div>
              </>
            )}
          </li>
        ))}
      </ul>
      {page && page.total > page.items.length && (
        <div className="row">
          {filter.limit < MAX_SHOWN ? (
            <button onClick={() => onFilter({ ...filter, limit: filter.limit + PAGE_SIZE })}>
              Mostrar mais ({page.items.length} de {page.total})
            </button>
          ) : (
            <p>
              Mostrando as {page.items.length} mais recentes de {page.total}. Escolha um período
              para ver as outras.
            </p>
          )}
        </div>
      )}
      {deleting && (
        <Dialog title="Excluir esta anotação?" onClose={() => setDeleting(null)}>
          <p>Ela sai do diário e da busca. Não é possível desfazer.</p>
          <div className="actions">
            <button
              className="danger"
              onClick={async () => {
                await onDelete(deleting.id);
                setDeleting(null);
              }}
            >
              Excluir anotação
            </button>
            <button onClick={() => setDeleting(null)}>Cancelar</button>
          </div>
        </Dialog>
      )}
    </section>
  );
}
