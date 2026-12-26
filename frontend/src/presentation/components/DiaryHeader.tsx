import type { Budget } from "../../domain/budget";
import { BudgetNotice } from "./BudgetNotice";

interface Props {
  demo: boolean;
  budget: Budget | null;
  onLogout: () => void;
}

export function DiaryHeader({ demo, budget, onLogout }: Props) {
  return (
    <header className="row">
      <div>
        <h1>Segundo cérebro</h1>
        {demo && <p>Demonstração com um diário fictício. Pergunte algo; nada pode ser alterado.</p>}
        {budget && <BudgetNotice budget={budget} />}
      </div>
      {!demo && (
        <button className="quiet logout" onClick={onLogout}>
          Sair
        </button>
      )}
    </header>
  );
}
