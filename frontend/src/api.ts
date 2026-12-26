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

export interface Budget {
  spent_usd: number;
  limit_usd: number;
  ratio: number;
  exceeded: boolean;
  has_unknown_costs: boolean;
}

export interface Source {
  entry_id: number;
  entry_date: string;
}

export type AnswerEvent =
  | { name: "text"; data: { delta: string } }
  | { name: "reset"; data: object }
  | {
      name: "done";
      data: { conversation_id: string; sources: Source[]; grounded: boolean; partial: boolean };
    }
  | { name: "error"; data: { code: string; message: string } };

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : "Algo falhou nesta página. Recarregue e tente de novo.";
}

async function send(path: string, options: RequestInit & { json?: unknown } = {}): Promise<Response> {
  const { json, ...init } = options;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...init,
      ...(json === undefined
        ? {}
        : { body: JSON.stringify(json), headers: { "Content-Type": "application/json" } }),
    });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError("Sem conexão com o servidor. Confira a internet e tente de novo.", 0);
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as { message?: string };
    throw new ApiError(
      body.message ?? "O servidor não conseguiu concluir. Tente de novo em instantes.",
      response.status,
    );
  }
  return response;
}

const read = async <T>(path: string): Promise<T> => (await send(path)).json() as Promise<T>;

export const getSession = () => read<{ authenticated: boolean; demo: boolean }>("/session");
export const getBudget = () => read<Budget>("/budget");
export const getEntry = (id: number) => read<Entry>(`/entries/${id}`);

export const login = (password: string) => send("/login", { method: "POST", json: { password } });
export const logout = () => send("/logout", { method: "POST" });

export function listEntries(start: string, end: string, limit: number): Promise<EntryPage> {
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

export async function askDiary(
  question: string,
  conversationId: string | null,
  onEvent: (event: AnswerEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const response = await send("/ask", {
    method: "POST",
    json: { question, conversation_id: conversationId },
    signal,
  });
  const interrupted = new ApiError("A resposta foi interrompida. Pergunte de novo.", 0);
  if (!response.body) throw interrupted;
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let finished = false;
  for (;;) {
    const { done, value } = await reader.read().catch((error: unknown) => {
      throw signal.aborted ? error : interrupted;
    });
    if (done) break;
    buffer += value;
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const [, name, data] = /^event: (\w+)\ndata: (.*)$/s.exec(block) ?? [];
      if (!name || !data) continue;
      finished ||= name === "done" || name === "error";
      onEvent({ name, data: JSON.parse(data) } as AnswerEvent);
    }
  }
  if (!finished) throw interrupted;
}
