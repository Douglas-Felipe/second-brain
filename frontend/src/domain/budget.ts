export interface Budget {
  spent_usd: number;
  limit_usd: number;
  ratio: number;
  exceeded: boolean;
  has_unknown_costs: boolean;
}
