import type { Turn } from "../../domain/conversation";
import { Answer } from "./Answer";

interface Props {
  turns: Turn[];
  asking: boolean;
  onOpen: (entryId: number) => void;
  onRestart: () => void;
}

export function Conversation({ turns, asking, onOpen, onRestart }: Props) {
  if (turns.length === 0) return null;
  return (
    <section aria-label="Conversa">
      {turns.map((turn, index) => (
        <Answer key={index} turn={turn} onOpen={onOpen} />
      ))}
      {!asking && (
        <div className="row">
          <button onClick={onRestart}>Nova conversa</button>
        </div>
      )}
    </section>
  );
}
