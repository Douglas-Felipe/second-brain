import argparse
import sys
from getpass import getpass
from io import BytesIO
from pathlib import Path

from second_brain.auth import encode_password
from second_brain.config import get_settings
from second_brain.processing import process_entry, reindex, sweep
from second_brain.queue import LocalQueue
from second_brain.runtime import build_deps
from second_brain.transfer import ImportRefused, export_zip, import_zip


def _export(args: argparse.Namespace) -> None:
    path: Path = args.arquivo
    if path.exists():
        sys.exit(f"{path} já existe. Escolha outro nome.")
    content = BytesIO()
    with build_deps(get_settings()).session_factory() as session:
        total = export_zip(session, content)
    path.write_bytes(content.getvalue())
    print(f"Entradas exportadas: {total}")


def _import(args: argparse.Namespace) -> None:
    try:
        with (
            args.arquivo.open("rb") as source,
            build_deps(get_settings()).session_factory() as session,
        ):
            total = import_zip(session, source)
    except (OSError, ImportRefused) as error:
        sys.exit(str(error))
    print(f"Entradas importadas: {total}. Rode `second-brain sweep` para incluí-las na busca.")


def _sweep(args: argparse.Namespace) -> None:
    deps = build_deps(get_settings())
    queue = LocalQueue(lambda entry_id: process_entry(entry_id, deps))
    print(f"Entradas reenviadas: {sweep(deps, queue)}")
    queue.close()


def _reindex(args: argparse.Namespace) -> None:
    results = reindex(build_deps(get_settings()))
    print("Entradas refeitas:", results.total())
    for outcome, count in results.items():
        print(f"  {outcome.value}: {count}")


def _hash_password(args: argparse.Namespace) -> None:
    password = getpass("Senha (mínimo de 12 caracteres): ")
    if len(password) < 12:
        sys.exit("A senha precisa ter pelo menos 12 caracteres.")
    if getpass("Repita a senha: ") != password:
        sys.exit("As senhas são diferentes.")
    print(f"APP_PASSWORD_HASH={encode_password(password)}")


COMMANDS = {
    "export": (_export, "salva todas as entradas em um arquivo ZIP"),
    "import": (_import, "carrega um ZIP exportado em um diário vazio"),
    "hash-password": (_hash_password, "gera o valor de APP_PASSWORD_HASH"),
    "sweep": (_sweep, "processa entradas pendentes ou interrompidas"),
    "reindex": (_reindex, "refaz os vetores depois de trocar EMBEDDING_MODEL"),
}


def main() -> None:
    parser = argparse.ArgumentParser(prog="second-brain")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (_, description) in COMMANDS.items():
        command = commands.add_parser(name, help=description)
        if name in ("export", "import"):
            command.add_argument("arquivo", type=Path)
    args = parser.parse_args()
    COMMANDS[args.command][0](args)
