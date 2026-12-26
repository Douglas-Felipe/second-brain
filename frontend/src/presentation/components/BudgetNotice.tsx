import type { Budget } from "../../domain/budget";

const usd = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "USD" });

export function BudgetNotice({ budget }: { budget: Budget }) {
  return (
    <div className="budget">
      <p>
        {usd.format(budget.spent_usd)} de {usd.format(budget.limit_usd)} em IA neste mês
      </p>
      {budget.exceeded ? (
        <p className="notice">
          O limite de IA deste mês acabou. Você ainda pode guardar; as anotações entram na busca
          quando houver limite.
        </p>
      ) : (
        budget.ratio >= 0.8 && (
          <p className="notice">
            Você já usou {Math.floor(budget.ratio * 100)}% do limite de IA deste mês.
          </p>
        )
      )}
      {budget.has_unknown_costs && (
        <p className="notice">
          Há chamadas com custo desconhecido. O total acima inclui uma estimativa para elas.
        </p>
      )}
    </div>
  );
}
