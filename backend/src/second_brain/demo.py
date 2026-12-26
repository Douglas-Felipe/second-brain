from datetime import datetime

from fastapi import Request
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from second_brain.auth import client_ip, pseudonym
from second_brain.config import Settings
from second_brain.models import DemoQuestion


def allow_question(request: Request, session: Session, settings: Settings) -> bool:
    """Conta a pergunta e diz se ela cabe nos limites diários da demonstração."""
    today = datetime.now(settings.app_timezone).replace(hour=0, minute=0, second=0, microsecond=0)
    # O dia entra no cálculo para que visitas de dias diferentes não possam ser ligadas.
    visitor = pseudonym(f"{today.date()}:{client_ip(request)}", settings)
    # Uma contagem por vez, para que perguntas simultâneas não passem do limite.
    session.execute(text("LOCK TABLE demo_questions IN EXCLUSIVE MODE"))
    total, from_visitor = session.execute(
        select(func.count(), func.count().filter(DemoQuestion.visitor_hash == visitor)).where(
            DemoQuestion.created_at >= today
        )
    ).one()
    allowed = total < settings.demo_daily_total and from_visitor < settings.demo_daily_per_visitor
    if allowed:
        session.add(DemoQuestion(visitor_hash=visitor))
    session.commit()
    return allowed
