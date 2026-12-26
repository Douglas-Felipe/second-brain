import type { AnswerEvent } from "../domain/conversation";
import { ApiError, send } from "./http";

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
