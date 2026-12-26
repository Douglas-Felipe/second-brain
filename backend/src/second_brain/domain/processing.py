from enum import Enum


class Outcome(Enum):
    DONE = "done"
    RETRY = "retry"
    FAILED = "failed"
    WAITING_BUDGET = "waiting_budget"
    STALE = "stale"
