import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type Dispatch,
  type SetStateAction,
} from "react";

import * as api from "./api";
import { Answer, type Turn } from "./Answer";
import { BudgetNotice } from "./BudgetNotice";
import { Composer } from "./Composer";
import { formatDate } from "./dates";
import { Dialog } from "./Dialog";
import { EntryList, PAGE_SIZE, type Filter } from "./EntryList";

const POLL_MS = 3000;

interface Props {
  demo: boolean;
  draft: string;
  onDraft: Dispatch<SetStateAction<string>>;
  onSessionEnd: () => void;
}

export function Diary({ demo, draft, onDraft, onSessionEnd }: Props) {
  const [page, setPage] = useState<api.EntryPage | null>(null);
  const [filter, setFilter] = useState<Filter>({ start: "", end: "", limit: PAGE_SIZE });
  const [budget, setBudget] = useState<api.Budget | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [opened, setOpened] = useState<api.Entry | null>(null);
  const [error, setError] = useState("");
  const [request, setRequest] = useState<AbortController | null>(null);
  const latestLoad = useRef(0);

  const fail = useCallback(
    (failure: unknown) => {
      if (failure instanceof api.ApiError && failure.status === 401) onSessionEnd();
      else setError(api.errorMessage(failure));
    },
    [onSessionEnd],
  );

  const refresh = useCallback(async () => {
    const load = ++latestLoad.current;
    try {
      const [entries, status] = await Promise.all([
        api.listEntries(filter.start, filter.end, filter.limit),
        api.getBudget(),
      ]);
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
  const waiting = hasBudget && page?.items.some((entry) => ["pendente", "processando"].includes(entry.status));
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void refresh();
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [waiting, refresh]);

  useEffect(() => () => request?.abort(), [request]);

  async function change(action: () => Promise<unknown>): Promise<boolean> {
    setError("");
    try {
      await action();
    } catch (failure) {
      fail(failure);
      if (failure instanceof api.ApiError && failure.status === 409) void refresh();
      return false;
    }
    await refresh();
    return true;
  }

  // O que foi escrito depois do envio continua no campo.
  const clearDraft = (sent: string) => onDraft((current) => (current === sent ? "" : current));

  async function ask(question: string) {
    const controller = new AbortController();
    const position = turns.length;
    const update = (patch: (turn: Turn) => Partial<Turn>) =>
      setTurns((all) =>
        all.map((turn, index) => (index === position ? { ...turn, ...patch(turn) } : turn)),
      );
    const discard = () => setTurns((all) => all.slice(0, position));
    setError("");
    setRequest(controller);
    setTurns((all) => [
      ...all,
      { question, text: "", sources: [], state: "writing", partial: false },
    ]);
    try {
      await api.askDiary(
        question,
        conversationId,
        (event) => {
          if (event.name === "text") update((turn) => ({ text: turn.text + event.data.delta }));
          if (event.name === "reset") update(() => ({ text: "" }));
          if (event.name === "done") {
            const { conversation_id, sources, partial } = event.data;
            setConversationId(conversation_id);
            update(() => ({ sources, partial, state: "done" }));
            clearDraft(question);
          }
          if (event.name === "error") {
            discard();
            setError(event.data.message);
          }
        },
        controller.signal,
      );
    } catch (failure) {
      if (controller.signal.aborted) {
        update(() => ({ state: "stopped" }));
      } else {
        discard();
        fail(failure);
      }
    } finally {
      setRequest(null);
    }
    void refresh();
  }

  async function open(entryId: number) {
    setError("");
    try {
      setOpened(await api.getEntry(entryId));
    } catch (failure) {
      fail(failure);
    }
  }

  return (
    <>
      <header className="row">
        <div>
          <h1>Segundo cérebro</h1>
          {demo && <p>Demonstração com um diário fictício. Pergunte algo; nada pode ser alterado.</p>}
          {budget && <BudgetNotice budget={budget} />}
        </div>
        {!demo && (
          <button
            className="quiet logout"
            onClick={async () => {
              try {
                await api.logout();
                onSessionEnd();
              } catch (failure) {
                fail(failure);
              }
            }}
          >
            Sair
          </button>
        )}
      </header>
      <main>
        <Composer
          draft={draft}
          onDraft={onDraft}
          readOnly={demo}
          asking={request !== null}
          onSave={(text, date) =>
            change(async () => {
              await api.createEntry(text, date);
              clearDraft(text);
            })
          }
          onAsk={(question) => void ask(question)}
          onStop={() => request?.abort()}
        />
        {error && (
          <div className="row">
            <p role="alert">{error}</p>
          </div>
        )}
        {turns.length > 0 && (
          <section aria-label="Conversa">
            {turns.map((turn, index) => (
              <Answer key={index} turn={turn} onOpen={(entryId) => void open(entryId)} />
            ))}
            {request === null && (
              <div className="row">
                <button
                  onClick={() => {
                    setTurns([]);
                    setConversationId(null);
                  }}
                >
                  Nova conversa
                </button>
              </div>
            )}
          </section>
        )}
        <EntryList
          page={page}
          filter={filter}
          onFilter={setFilter}
          readOnly={demo}
          onUpdate={(id, text, date, version) =>
            change(() => api.updateEntry(id, text, date, version))
          }
          onDelete={(id) => change(() => api.deleteEntry(id))}
          onRetry={(id) => void change(() => api.retryEntry(id))}
        />
      </main>
      {opened && (
        <Dialog
          title={`Anotação de ${formatDate(opened.entry_date)}`}
          onClose={() => setOpened(null)}
        >
          <p className="literal" tabIndex={0}>
            {opened.text}
          </p>
          <div className="actions">
            <button onClick={() => setOpened(null)}>Fechar</button>
          </div>
        </Dialog>
      )}
    </>
  );
}
