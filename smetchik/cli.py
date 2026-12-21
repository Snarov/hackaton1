from __future__ import annotations

import argparse

from .pipeline import process_pdf


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="smetchik", description="Extract materials and work volumes from scanned construction PDFs.")
    parser.add_argument("input", help="input PDF")
    parser.add_argument("output", nargs="?", default="answer.json", help="output JSON (default: answer.json)")
    parser.add_argument("-o", "--output-file", dest="output_file", help="output JSON; overrides positional output")
    parser.add_argument("--engine", choices=["rapid", "paddle"], default="rapid")
    parser.add_argument("--debug-dir")
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--workers", type=int, default=2, help="parallel page processes (default: 2)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    output = args.output_file or args.output
    process_pdf(args.input, output, engine_name=args.engine, debug_dir=args.debug_dir, dpi=args.dpi, workers=args.workers)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
