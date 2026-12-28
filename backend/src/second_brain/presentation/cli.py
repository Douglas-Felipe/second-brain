import argparse
import sys
from collections.abc import Callable
from contextlib import AbstractContextManager
from getpass import getpass
from io import BytesIO
from pathlib import Path

from second_brain.application.archive import ImportRefused
from second_brain.application.services import Services

MIN_PASSWORD_CHARS = 12

type OpenServices = Callable[[], AbstractContextManager[Services]]


def _export(open_services: OpenServices, path: Path) -> None:
    if path.exists():
        sys.exit(f"{path} já existe. Escolha outro nome.")
    content = BytesIO()
    with open_services() as services:
        total = services.transfer.export_to(content)
    path.write_bytes(content.getvalue())
    print(f"Entradas exportadas: {total}")


def _import(open_services: OpenServices, path: Path) -> None:
    try:
        with path.open("rb") as source, open_services() as services:
            total = services.transfer.import_from(source)
    except (OSError, ImportRefused) as error:
        sys.exit(str(error))
    print(f"Entradas importadas: {total}. Rode `second-brain sweep` para incluí-las na busca.")


def _seed_demo(open_services: OpenServices, path: Path) -> None:
    try:
        content = path.read_text(encoding="utf-8")
        with open_services() as services:
            total = services.demo_diary.load(content)
            services.sweeper.sweep()
    except (OSError, ImportRefused) as error:
        sys.exit(str(error))
    print(f"Anotações carregadas na demonstração: {total}")


def _sweep(open_services: OpenServices) -> None:
    with open_services() as services:
        print(f"Entradas reenviadas: {services.sweeper.sweep()}")


def _reindex(open_services: OpenServices) -> None:
    with open_services() as services:
        results = services.processor.reindex()
    print("Entradas refeitas:", results.total())
    for outcome, count in results.items():
        print(f"  {outcome.value}: {count}")


def _hash_password(encode_password: Callable[[str], str]) -> None:
    password = getpass(f"Senha (mínimo de {MIN_PASSWORD_CHARS} caracteres): ")
    if len(password) < MIN_PASSWORD_CHARS:
        sys.exit(f"A senha precisa ter pelo menos {MIN_PASSWORD_CHARS} caracteres.")
    if getpass("Repita a senha: ") != password:
        sys.exit("As senhas são diferentes.")
    print(f"APP_PASSWORD_HASH={encode_password(password)}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="second-brain")
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="salva todas as entradas em um arquivo ZIP")
    export.add_argument("arquivo", type=Path)
    restore = commands.add_parser("import", help="carrega um ZIP exportado em um diário vazio")
    restore.add_argument("arquivo", type=Path)
    seed = commands.add_parser("seed-demo", help="troca as anotações da demonstração")
    seed.add_argument("arquivo", type=Path)
    commands.add_parser("hash-password", help="gera o valor de APP_PASSWORD_HASH")
    commands.add_parser("sweep", help="processa entradas pendentes ou interrompidas")
    commands.add_parser("reindex", help="refaz os vetores depois de trocar EMBEDDING_MODEL")
    return parser


def run(open_services: OpenServices, encode_password: Callable[[str], str]) -> None:
    args = _parser().parse_args()
    match args.command:
        case "export":
            _export(open_services, args.arquivo)
        case "import":
            _import(open_services, args.arquivo)
        case "seed-demo":
            _seed_demo(open_services, args.arquivo)
        case "sweep":
            _sweep(open_services)
        case "reindex":
            _reindex(open_services)
        case "hash-password":
            _hash_password(encode_password)
