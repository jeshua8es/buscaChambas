"""Importa fuentes desde sources_to_import.txt: anade SOLO las nuevas, ignora las repetidas.

Uso:
    python import_sources.py                    # lee sources_to_import.txt
    python import_sources.py otra_lista.txt     # lee un archivo especifico
    python import_sources.py --url https://x.com --name "X"   # una fuente suelta

Disenado para pegar periodicamente listados grandes de fuentes (muchas repetidas,
algunas nuevas). Las repetidas se ignoran; solo las nuevas se registran.
"""
import argparse
import os
import sys

from platform_discovery import import_platforms

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FILE = os.path.join(BASE_DIR, "sources_to_import.txt")


def parse_line(line: str) -> tuple[str, str] | None:
    """Convierte una linea en (nombre, url). Acepta 'Nombre | url' o solo 'url'."""
    text = line.strip()
    if not text or text.startswith("#"):
        return None
    if "|" in text:
        name, url = text.split("|", 1)
        return name.strip(), url.strip()
    # Solo URL: derivamos el nombre luego del dominio.
    return "", text


def read_entries(path: str) -> list[tuple[str, str]]:
    if not os.path.isfile(path):
        print(f"[import] no existe el archivo: {path}")
        return []
    entries = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            parsed = parse_line(line)
            if parsed:
                entries.append(parsed)
    return entries


def main() -> None:
    parser = argparse.ArgumentParser(description="Importa fuentes nuevas de sources_to_import.txt")
    parser.add_argument("file", nargs="?", default=DEFAULT_FILE, help="Archivo con las fuentes.")
    parser.add_argument("--url", help="Importar una sola URL.")
    parser.add_argument("--name", default="", help="Nombre para --url.")
    args = parser.parse_args()

    if args.url:
        entries = [(args.name, args.url)]
        source = "cli"
    else:
        entries = read_entries(args.file)
        source = os.path.basename(args.file)

    if not entries:
        print("[import] no hay fuentes que importar.")
        return

    result = import_platforms(entries, source=source)
    if result["added_list"]:
        print("[import] fuentes nuevas anadidas:")
        for name in result["added_list"]:
            print(f"   + {name}")
    else:
        print("[import] todas las fuentes ya estaban registradas (0 nuevas).")


if __name__ == "__main__":
    sys.exit(main())
