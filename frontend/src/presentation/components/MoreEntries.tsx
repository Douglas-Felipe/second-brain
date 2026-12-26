import { MAX_SHOWN, PAGE_SIZE, type EntryPage, type Filter } from "../../domain/entry";

interface Props {
  page: EntryPage;
  filter: Filter;
  onFilter: (filter: Filter) => void;
}

export function MoreEntries({ page, filter, onFilter }: Props) {
  if (page.total <= page.items.length) return null;
  return (
    <div className="row">
      {filter.limit < MAX_SHOWN ? (
        <button onClick={() => onFilter({ ...filter, limit: filter.limit + PAGE_SIZE })}>
          Mostrar mais ({page.items.length} de {page.total})
        </button>
      ) : (
        <p>
          Mostrando as {page.items.length} mais recentes de {page.total}. Escolha um período para
          ver as outras.
        </p>
      )}
    </div>
  );
}
