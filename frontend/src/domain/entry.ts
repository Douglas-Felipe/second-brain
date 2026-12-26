export type Status = "pendente" | "processando" | "pronta" | "falhou";

export interface Entry {
  id: number;
  text: string;
  entry_date: string;
  status: Status;
  version: number;
}

export interface EntryPage {
  items: Entry[];
  total: number;
}

/** Datas vazias não limitam o período. */
export interface Filter {
  start: string;
  end: string;
  limit: number;
}

export const PAGE_SIZE = 50;
export const MAX_SHOWN = 200;
export const NO_FILTER: Filter = { start: "", end: "", limit: PAGE_SIZE };

export const hasPeriod = (filter: Filter) => filter.start !== "" || filter.end !== "";
export const isWaiting = (entry: Entry) =>
  entry.status === "pendente" || entry.status === "processando";
