from collections.abc import Callable
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from second_brain.application.ports import UnitOfWorkFactory
from second_brain.domain.access import TooManyAttempts, WrongPassword

MAX_FAILURES = 5
WINDOW = timedelta(minutes=15)

type Pseudonymizer = Callable[[str], str]


class LoginService:
    def __init__(
        self,
        unit_of_work: UnitOfWorkFactory,
        verify_password: Callable[[str], bool],
        pseudonym: Pseudonymizer,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._verify_password = verify_password
        self._pseudonym = pseudonym

    def log_in(self, password: str, ip: str) -> None:
        ip_hash = self._pseudonym(ip)
        with self._unit_of_work() as work:
            if work.login_attempts.lock_and_count_recent(ip_hash, WINDOW) >= MAX_FAILURES:
                raise TooManyAttempts
            # Registra antes de conferir, para que tentativas simultâneas também contem.
            work.login_attempts.add(ip_hash)
        if not self._verify_password(password):
            raise WrongPassword
        with self._unit_of_work() as work:
            work.login_attempts.clear(ip_hash)


class DemoQuota:
    """Limites diários de perguntas da demonstração pública."""

    def __init__(
        self,
        unit_of_work: UnitOfWorkFactory,
        pseudonym: Pseudonymizer,
        daily_per_visitor: int,
        daily_total: int,
        timezone: ZoneInfo,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._pseudonym = pseudonym
        self._daily_per_visitor = daily_per_visitor
        self._daily_total = daily_total
        self._timezone = timezone

    def allow(self, ip: str) -> bool:
        """Conta a pergunta e diz se ela cabe nos limites do dia."""
        today = datetime.now(self._timezone).replace(hour=0, minute=0, second=0, microsecond=0)
        # O dia entra no cálculo para que visitas de dias diferentes não possam ser ligadas.
        visitor = self._pseudonym(f"{today.date()}:{ip}")
        with self._unit_of_work() as work:
            total, from_visitor = work.demo_questions.lock_and_count(visitor, today)
            allowed = total < self._daily_total and from_visitor < self._daily_per_visitor
            if allowed:
                work.demo_questions.add(visitor)
        return allowed
