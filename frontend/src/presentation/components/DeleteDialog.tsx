import { Dialog } from "./Dialog";

interface Props {
  onConfirm: () => void;
  onClose: () => void;
}

export function DeleteDialog({ onConfirm, onClose }: Props) {
  return (
    <Dialog title="Excluir esta anotação?" onClose={onClose}>
      <p>Ela sai do diário e da busca. Não é possível desfazer.</p>
      <div className="actions">
        <button className="danger" onClick={onConfirm}>
          Excluir anotação
        </button>
        <button onClick={onClose}>Cancelar</button>
      </div>
    </Dialog>
  );
}
