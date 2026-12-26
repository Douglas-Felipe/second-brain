"""Aplicação completa com IA falsa, para os testes da interface. Uso: python e2e_server.py PORTA"""

import re
import sys
import time

import psycopg
import uvicorn
from alembic import command
from alembic.config import Config
from conftest import ADMIN_URL, PASSWORD_HASH
from fakes import FakeEmbedder, ScriptedModel, search_call
from pytest import MonkeyPatch

from second_brain.api import create_app
from second_brain.config import load_settings
from second_brain.db import create_db_engine, create_session_factory
from second_brain.processing import process_entry
from second_brain.queue import LocalQueue
from second_brain.runtime import build_deps


class E2eModel(ScriptedModel):
    """Busca a pergunta e cita a primeira anotação encontrada."""

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        question = next(m.content for m in reversed(messages) if m.type == "human")
        found = re.findall(r'cite="\[#(\d+)\]"', str(messages[-1].content))
        if "sem fonte" in question:
            step = "Não encontrei isso no seu diário."
        elif "falha" in question:
            step = RuntimeError()
        elif messages[-1].type == "human":
            step = search_call(question)
        else:
            step = ["Você ", "anotou ", "isso ", f"[#{found[0]}]", "."]
        self.received.clear()
        self.script = [step]
        for chunk in super()._stream(messages):
            time.sleep(0.15)
            yield chunk


def main() -> None:
    port = int(sys.argv[1])
    name = f"e2e_{port}"
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        admin.execute(f'CREATE DATABASE "{name}"')
    environment = {
        "DATABASE_URL": f"{ADMIN_URL.rsplit('/', 1)[0]}/{name}",
        "LLM_MODEL": "openai:fake",
        "OPENAI_API_KEY": "teste",
        "DEEPINFRA_API_KEY": "teste",
        "MONTHLY_AI_LIMIT_USD": "10",
        "APP_PASSWORD_HASH": PASSWORD_HASH,
        "SESSION_SECRET": "e" * 32,
        "STATIC_DIR": "../frontend/dist",
    }
    with MonkeyPatch.context() as patch:
        for variable, value in environment.items():
            patch.setenv(variable, value)
        command.upgrade(Config("alembic.ini"), "head")
        settings = load_settings()
    session_factory = create_session_factory(create_db_engine(environment["DATABASE_URL"]))
    embedder = FakeEmbedder()
    embedder.before_return = lambda: time.sleep(1)
    deps = build_deps(settings)
    deps = type(deps)(session_factory, embedder, deps.meter)
    app = create_app(
        settings,
        session_factory=session_factory,
        queue=LocalQueue(lambda entry_id: process_entry(entry_id, deps)),
        embedder=FakeEmbedder(),
        chat_model=E2eModel(script=[], received=[], tools=[]),
    )
    uvicorn.run(app, port=port, log_level="warning")


if __name__ == "__main__":
    main()
