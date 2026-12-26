import argparse
import sys
from getpass import getpass

from second_brain.auth import encode_password
from second_brain.config import get_settings
from second_brain.processing import process_entry, reindex, sweep
from second_brain.queue import LocalQueue
from second_brain.runtime import build_deps


def _sweep() -> None:
    deps = build_deps(get_settings())
    queue = LocalQueue(lambda entry_id: process_entry(entry_id, deps))
    print(f"Entradas reenviadas: {sweep(deps, queue)}")
    queue.close()


def _reindex() -> None:
    results = reindex(build_deps(get_settings()))
    print("Entradas refeitas:", results.total())
    for outcome, count in results.items():
        print(f"  {outcome.value}: {count}")


def _hash_password() -> None:
    password = getpass("Senha (mínimo de 12 caracteres): ")
    if len(password) < 12:
        sys.exit("A senha precisa ter pelo menos 12 caracteres.")
    if getpass("Repita a senha: ") != password:
        sys.exit("As senhas são diferentes.")
    print(f"APP_PASSWORD_HASH={encode_password(password)}")


COMMANDS = {
    "hash-password": (_hash_password, "gera o valor de APP_PASSWORD_HASH"),
    "sweep": (_sweep, "processa entradas pendentes ou interrompidas"),
    "reindex": (_reindex, "refaz os vetores depois de trocar EMBEDDING_MODEL"),
}


def main() -> None:
    parser = argparse.ArgumentParser(prog="second-brain")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (_, description) in COMMANDS.items():
        commands.add_parser(name, help=description)
    COMMANDS[parser.parse_args().command][0]()
