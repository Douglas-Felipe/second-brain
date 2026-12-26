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

/** Uma pergunta e a resposta, que chega aos poucos. */
export interface Turn {
  question: string;
  text: string;
  sources: Source[];
  state: "writing" | "done" | "stopped";
  partial: boolean;
}

export const newTurn = (question: string): Turn => ({
  question,
  text: "",
  sources: [],
  state: "writing",
  partial: false,
});

export function applyEvent(turn: Turn, event: AnswerEvent): Turn {
  switch (event.name) {
    case "text":
      return { ...turn, text: turn.text + event.data.delta };
    case "reset":
      return { ...turn, text: "" };
    case "done":
      return { ...turn, sources: event.data.sources, partial: event.data.partial, state: "done" };
    case "error":
      return turn;
  }
}
