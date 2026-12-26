import { useCallback, useEffect, useRef, useState } from "react";

import type { Budget } from "../domain/budget";
import { isWaiting, NO_FILTER, type Entry, type EntryPage, type Filter } from "../domain/entry";
import * as api from "../infrastructure/diaryApi";
import { ApiError } from "../infrastructure/http";
import type { Failure } from "./useFailure";

const POLL_MS = 3000;

/** As anotações do período e o gasto do mês, sempre lidos juntos. */
export function useEntries({ clear, fail }: Failure) {
  const [page, setPage] = useState<EntryPage | null>(null);
  const [filter, setFilter] = useState<Filter>(NO_FILTER);
  const [budget, setBudget] = useState<Budget | null>(null);
  const [opened, setOpened] = useState<Entry | null>(null);
  const latestLoad = useRef(0);

  const refresh = useCallback(async () => {
    const load = ++latestLoad.current;
    try {
      const [entries, status] = await Promise.all([api.listEntries(filter), api.getBudget()]);
      // Uma resposta atrasada não pode substituir uma mais nova.
      if (load !== latestLoad.current) return;
      setPage(entries);
      setBudget(status);
    } catch (failure) {
      fail(failure);
    }
  }, [filter, fail]);

  useEffect(() => {
    // O estado só muda depois da resposta do servidor.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refresh();
  }, [refresh]);

  // Sem limite de IA nada anda, e consultar à toa manteria o banco acordado.
  const hasBudget = budget !== null && !budget.exceeded;
  const waiting = hasBudget && page?.items.some(isWaiting);
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void refresh();
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [waiting, refresh]);

  /** Devolve se a mudança foi aceita, para a tela não descartar o que não foi salvo. */
  async function change(action: () => Promise<unknown>): Promise<boolean> {
    clear();
    try {
      await action();
    } catch (failure) {
      fail(failure);
      if (failure instanceof ApiError && failure.status === 409) void refresh();
      return false;
    }
    await refresh();
    return true;
  }

  async function open(id: number) {
    clear();
    try {
      setOpened(await api.getEntry(id));
    } catch (failure) {
      fail(failure);
    }
  }

  return {
    page,
    filter,
    setFilter,
    budget,
    refresh,
    opened,
    open,
    close: () => setOpened(null),
    create: (text: string, date: string, onCreated: () => void) =>
      change(async () => {
        await api.createEntry(text, date);
        onCreated();
      }),
    update: (id: number, text: string, date: string, version: number) =>
      change(() => api.updateEntry(id, text, date, version)),
    remove: (id: number) => change(() => api.deleteEntry(id)),
    retry: (id: number) => change(() => api.retryEntry(id)),
  };
}
