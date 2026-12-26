import { useState } from "react";

import { hasPeriod, type Entry, type EntryPage, type Filter } from "../../domain/entry";
import { DeleteDialog } from "./DeleteDialog";
import { EntryEditor } from "./EntryEditor";
import { EntryItem } from "./EntryItem";
import { MoreEntries } from "./MoreEntries";
import { PeriodFilter } from "./PeriodFilter";

interface Props {
  page: EntryPage | null;
  filter: Filter;
  onFilter: (filter: Filter) => void;
  readOnly: boolean;
  onUpdate: (id: number, text: string, date: string, version: number) => Promise<boolean>;
  onDelete: (id: number) => Promise<boolean>;
  onRetry: (id: number) => void;
}

export function EntryList({ page, filter, onFilter, readOnly, onUpdate, onDelete, onRetry }: Props) {
  // A lista se atualiza sozinha; a edição parte da anotação que a pessoa abriu.
  const [editing, setEditing] = useState<Entry | null>(null);
  const [deleting, setDeleting] = useState<Entry | null>(null);

  async function save(entry: Entry, text: string, date: string) {
    if (await onUpdate(entry.id, text, date, entry.version)) setEditing(null);
  }

  async function confirmDelete(entry: Entry) {
    await onDelete(entry.id);
    setDeleting(null);
  }

  return (
    <section aria-labelledby="entries-title">
      <div className="row">
        <div>
          <h2 id="entries-title">Anotações</h2>
          <PeriodFilter filter={filter} onFilter={onFilter} />
        </div>
      </div>
      {page?.total === 0 && (
        <div className="row">
          <p>
            {hasPeriod(filter)
              ? "Nenhuma anotação neste período."
              : "Nada guardado ainda. Escreva acima o que você estudou ou fez hoje."}
          </p>
        </div>
      )}
      <ul>
        {page?.items.map((entry) => (
          <li key={entry.id} className="row">
            {editing?.id === entry.id ? (
              <EntryEditor
                entry={editing}
                onCancel={() => setEditing(null)}
                onSave={(text, date) => void save(editing, text, date)}
              />
            ) : (
              <EntryItem
                entry={entry}
                readOnly={readOnly}
                onRetry={() => onRetry(entry.id)}
                onEdit={() => setEditing(entry)}
                onDelete={() => setDeleting(entry)}
              />
            )}
          </li>
        ))}
      </ul>
      {page && <MoreEntries page={page} filter={filter} onFilter={onFilter} />}
      {deleting && (
        <DeleteDialog
          onConfirm={() => void confirmDelete(deleting)}
          onClose={() => setDeleting(null)}
        />
      )}
    </section>
  );
}
