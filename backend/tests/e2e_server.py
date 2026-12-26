"""Aplicação completa com IA falsa, para os testes da interface. Uso: python e2e_server.py PORTA"""

import re
import sys
import time

import psycopg
import uvicorn
from alembic import command
from alembic.config import Config
from conftest import ADMIN_URL, REQUIRED_ENV
from fakes import FakeEmbedder, ScriptedModel, search_call
from pytest import MonkeyPatch

from second_brain.bootstrap import build_services, build_unit_of_work
from second_brain.infrastructure.queues import LocalQueue
from second_brain.presentation.http.app import create_app
from second_brain.shared.config import load_settings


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
    environment = REQUIRED_ENV | {
        "DATABASE_URL": f"{ADMIN_URL.rsplit('/', 1)[0]}/{name}",
        "LLM_MODEL": "openai:fake",
        "OPENAI_API_KEY": "teste",
        "STATIC_DIR": "../frontend/dist",
    }
    with MonkeyPatch.context() as patch:
        for variable, value in environment.items():
            patch.setenv(variable, value)
        command.upgrade(Config("alembic.ini"), "head")
        settings = load_settings()
    unit_of_work = build_unit_of_work(settings)
    slow_embedder = FakeEmbedder()
    slow_embedder.before_return = lambda: time.sleep(1)
    queue = LocalQueue(build_services(settings, unit_of_work, slow_embedder).processor.process)
    model = E2eModel(script=[], received=[], tools=[])
    app = create_app(settings, build_services(settings, unit_of_work, FakeEmbedder(), model, queue))
    uvicorn.run(app, port=port, log_level="warning")


if __name__ == "__main__":
    main()
