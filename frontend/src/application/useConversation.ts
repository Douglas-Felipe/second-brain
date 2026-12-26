import { useEffect, useState } from "react";

import { applyEvent, newTurn, type AnswerEvent, type Turn } from "../domain/conversation";
import { askDiary } from "../infrastructure/answerStream";
import type { Failure } from "./useFailure";

interface Options {
  failure: Failure;
  onAnswered: (question: string) => void;
  /** Chamado também quando a pergunta falha ou é interrompida, porque ela pode ter custado. */
  onFinished: () => void;
}

export function useConversation({ failure, onAnswered, onFinished }: Options) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [request, setRequest] = useState<AbortController | null>(null);

  useEffect(() => () => request?.abort(), [request]);

  async function ask(question: string) {
    const controller = new AbortController();
    const position = turns.length;
    const update = (change: (turn: Turn) => Turn) =>
      setTurns((all) => all.map((turn, index) => (index === position ? change(turn) : turn)));
    const discard = () => setTurns((all) => all.slice(0, position));

    function receive(event: AnswerEvent) {
      if (event.name === "error") {
        discard();
        failure.show(event.data.message);
        return;
      }
      update((turn) => applyEvent(turn, event));
      if (event.name === "done") {
        setConversationId(event.data.conversation_id);
        onAnswered(question);
      }
    }

    failure.clear();
    setRequest(controller);
    setTurns((all) => [...all, newTurn(question)]);
    try {
      await askDiary(question, conversationId, receive, controller.signal);
    } catch (error) {
      if (controller.signal.aborted) {
        update((turn) => ({ ...turn, state: "stopped" }));
      } else {
        discard();
        failure.fail(error);
      }
    } finally {
      setRequest(null);
    }
    onFinished();
  }

  function restart() {
    setTurns([]);
    setConversationId(null);
  }

  return { turns, asking: request !== null, ask, stop: () => request?.abort(), restart };
}
