import { formatDate } from "../../domain/dates";
import type { Entry } from "../../domain/entry";
import { Dialog } from "./Dialog";

export function EntryDialog({ entry, onClose }: { entry: Entry; onClose: () => void }) {
  return (
    <Dialog title={`Anotação de ${formatDate(entry.entry_date)}`} onClose={onClose}>
      <p className="literal" tabIndex={0}>
        {entry.text}
      </p>
      <div className="actions">
        <button onClick={onClose}>Fechar</button>
      </div>
    </Dialog>
  );
}
