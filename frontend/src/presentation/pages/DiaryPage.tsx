import type { Dispatch, SetStateAction } from "react";

import { useConversation } from "../../application/useConversation";
import { useEntries } from "../../application/useEntries";
import { useFailure } from "../../application/useFailure";
import { useLogout } from "../../application/useLogout";
import { Composer } from "../components/Composer";
import { Conversation } from "../components/Conversation";
import { DiaryHeader } from "../components/DiaryHeader";
import { EntryDialog } from "../components/EntryDialog";
import { EntryList } from "../components/EntryList";

interface Props {
  demo: boolean;
  draft: string;
  onDraft: Dispatch<SetStateAction<string>>;
  onSessionEnd: () => void;
}

export function DiaryPage({ demo, draft, onDraft, onSessionEnd }: Props) {
  // O que foi escrito depois do envio continua no campo.
  const clearDraft = (sent: string) => onDraft((current) => (current === sent ? "" : current));
  const failure = useFailure(onSessionEnd);
  const logout = useLogout(failure, onSessionEnd);
  const entries = useEntries(failure);
  const conversation = useConversation({
    failure,
    onAnswered: clearDraft,
    onFinished: () => void entries.refresh(),
  });

  return (
    <>
      <DiaryHeader demo={demo} budget={entries.budget} onLogout={() => void logout()} />
      <main>
        <Composer
          draft={draft}
          onDraft={onDraft}
          readOnly={demo}
          asking={conversation.asking}
          onSave={(text, date) => entries.create(text, date, () => clearDraft(text))}
          onAsk={(question) => void conversation.ask(question)}
          onStop={conversation.stop}
        />
        {failure.error && (
          <div className="row">
            <p role="alert">{failure.error}</p>
          </div>
        )}
        <Conversation
          turns={conversation.turns}
          asking={conversation.asking}
          onOpen={(id) => void entries.open(id)}
          onRestart={conversation.restart}
        />
        <EntryList
          page={entries.page}
          filter={entries.filter}
          onFilter={entries.setFilter}
          readOnly={demo}
          onUpdate={entries.update}
          onDelete={entries.remove}
          onRetry={(id) => void entries.retry(id)}
        />
      </main>
      {entries.opened && <EntryDialog entry={entries.opened} onClose={entries.close} />}
    </>
  );
}
