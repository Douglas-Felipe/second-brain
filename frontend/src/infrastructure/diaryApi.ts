import type { Budget } from "../domain/budget";
import type { Entry, EntryPage, Filter } from "../domain/entry";
import { read, send } from "./http";

export const getSession = () => read<{ authenticated: boolean; demo: boolean }>("/session");
export const getBudget = () => read<Budget>("/budget");
export const getEntry = (id: number) => read<Entry>(`/entries/${id}`);

export const login = (password: string) => send("/login", { method: "POST", json: { password } });
export const logout = () => send("/logout", { method: "POST" });

export function listEntries({ start, end, limit }: Filter): Promise<EntryPage> {
  const query = new URLSearchParams({ limit: String(limit) });
  if (start) query.set("start", start);
  if (end) query.set("end", end);
  return read(`/entries?${query}`);
}

export const createEntry = (text: string, entry_date: string) =>
  send("/entries", { method: "POST", json: { text, entry_date } });
export const updateEntry = (id: number, text: string, entry_date: string, version: number) =>
  send(`/entries/${id}`, { method: "PUT", json: { text, entry_date, version } });
export const deleteEntry = (id: number) => send(`/entries/${id}`, { method: "DELETE" });
export const retryEntry = (id: number) => send(`/entries/${id}/retry`, { method: "POST" });
