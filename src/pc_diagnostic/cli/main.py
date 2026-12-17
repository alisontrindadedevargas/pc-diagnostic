"""Parse arguments and coordinate the terminal streams."""

import argparse
import sys
from collections.abc import Sequence
from importlib import metadata
from io import TextIOWrapper

from pc_diagnostic.services.diagnostic import run_diagnostic

from .formatter import format_report


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # argparse's default message can echo arbitrary user input.
        self.exit(2, "Argumentos inválidos. Consulte pc-diagnostic --help.\n")


def _parser(version: str) -> argparse.ArgumentParser:
    parser = _Parser(
        prog="pc-diagnostic",
        add_help=False,
        allow_abbrev=False,
        usage=argparse.SUPPRESS,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=(
            "Uso  pc-diagnostic [--skip-storage | --inventory] [--help] [--version]\n\n"
            "Consulta local de sistema, CPU, memória e armazenamento em modo\n"
            "somente leitura. Dispositivos com falhas podem bloquear a consulta."
        ),
    )
    if hasattr(parser, "color"):
        parser.color = False
    options = parser.add_argument_group("Opções")
    options.add_argument("-h", "--help", action="help", help="Exibe esta ajuda e sai.")
    options.add_argument(
        "--version",
        action="version",
        version=f"PC Diagnostic {version}",
        help="Exibe a versão instalada e sai.",
    )
    mode = options.add_mutually_exclusive_group()
    mode.add_argument(
        "--inventory",
        action="store_true",
        help="Consulta o inventário local de hardware sem medir armazenamento.",
    )
    mode.add_argument(
        "--skip-storage",
        action="store_true",
        help="Ignora o armazenamento e mantém as demais coletas.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    try:
        # Redirected Windows streams may otherwise use a legacy code page.
        for stream in (sys.stdout, sys.stderr):
            if isinstance(stream, TextIOWrapper) and not stream.isatty():
                stream.reconfigure(encoding="utf-8")
        version = metadata.version("pc-diagnostic")
        args = _parser(version).parse_args(argv)
        if args.inventory:
            from pc_diagnostic.services.inventory import run_inventory

            from .inventory import format_inventory

            print("Inventário local somente leitura.", file=sys.stderr, flush=True)
            print(format_inventory(run_inventory()))
            return 0
        notice = (
            "Coleta de armazenamento ignorada por solicitação."
            if args.skip_storage
            else "A consulta de armazenamento pode demorar ou bloquear em dispositivos "
            "com falhas. Use --skip-storage para omiti-la."
        )
        print(f"Consulta local somente leitura. {notice}", file=sys.stderr, flush=True)
        report = run_diagnostic(skip_storage=args.skip_storage)
        python_version = ".".join(map(str, sys.version_info[:3]))
        print(format_report(report, version=version, python_version=python_version))
    except metadata.PackageNotFoundError:
        print("Falha ao consultar a versão. Reinstale o pacote.", file=sys.stderr)
        return 1
    except ModuleNotFoundError as error:
        if error.name != "psutil":
            raise
        print("Falha ao carregar o psutil. Reinstale o pacote.", file=sys.stderr)
        return 1
    except OSError:
        print(
            "Falha de execução. Não foi possível concluir a consulta.", file=sys.stderr
        )
        return 1
    return 0
