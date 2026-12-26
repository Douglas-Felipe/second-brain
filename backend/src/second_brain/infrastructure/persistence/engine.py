from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

type SessionFactory = sessionmaker[Session]


def create_db_engine(url: str) -> Engine:
    return create_engine(
        make_url(url).set(drivername="postgresql+psycopg"),
        # Sem isto, os erros do banco carregam o texto do diário.
        hide_parameters=True,
        # A Neon suspende o banco parado e encerra as conexões.
        pool_pre_ping=True,
        # O pool da Neon não aceita comandos preparados.
        connect_args={"prepare_threshold": None, "connect_timeout": 15},
    )


def create_session_factory(engine: Engine) -> SessionFactory:
    return sessionmaker(engine, expire_on_commit=False)
