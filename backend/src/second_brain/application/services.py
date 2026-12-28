from dataclasses import dataclass

from second_brain.application.access import DemoQuota, LoginService
from second_brain.application.asking.assistant import Assistant
from second_brain.application.demo import DemoDiary
from second_brain.application.entries import EntryService
from second_brain.application.metering import Meter
from second_brain.application.processing import EntryProcessor, PendingSweeper
from second_brain.application.search import DiarySearch
from second_brain.application.transfer import BackupService, DiaryTransfer


@dataclass(frozen=True)
class Services:
    """Os casos de uso prontos, para a apresentação chamar."""

    entries: EntryService
    processor: EntryProcessor
    sweeper: PendingSweeper
    search: DiarySearch
    meter: Meter
    login: LoginService
    demo_quota: DemoQuota
    demo_diary: DemoDiary
    transfer: DiaryTransfer
    backup: BackupService
    # O worker não responde perguntas e não carrega um modelo de conversa.
    assistant: Assistant | None
