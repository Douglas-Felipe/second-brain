import { hasPeriod, NO_FILTER, PAGE_SIZE, type Filter } from "../../domain/entry";

interface Props {
  filter: Filter;
  onFilter: (filter: Filter) => void;
}

export function PeriodFilter({ filter, onFilter }: Props) {
  const change = (period: Partial<Filter>) =>
    onFilter({ ...filter, ...period, limit: PAGE_SIZE });
  return (
    <div className="filter">
      <label>
        De
        <input
          type="date"
          value={filter.start}
          onChange={(event) => change({ start: event.target.value })}
        />
      </label>
      <label>
        Até
        <input
          type="date"
          value={filter.end}
          onChange={(event) => change({ end: event.target.value })}
        />
      </label>
      {hasPeriod(filter) && <button onClick={() => onFilter(NO_FILTER)}>Limpar período</button>}
    </div>
  );
}
