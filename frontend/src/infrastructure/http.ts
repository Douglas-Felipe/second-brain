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

export async function send(path: string, options: RequestInit & { json?: unknown } = {}): Promise<Response> {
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

export const read = async <T>(path: string): Promise<T> =>
  (await send(path)).json() as Promise<T>;
