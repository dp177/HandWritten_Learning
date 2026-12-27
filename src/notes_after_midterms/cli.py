"""Command line entry point.

  python -m notes_after_midterms ingest
  python -m notes_after_midterms run --section 3.1 --writer extractive --mode hybrid
  python -m notes_after_midterms eval
  python -m notes_after_midterms serve
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import ROOT, load_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="notes_after_midterms", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_ing = sub.add_parser("ingest", help="ingest fixtures into SQLite and the vector index")
    p_ing.add_argument("--ocr", default="synthetic", choices=["synthetic", "gemini"])
    p_ing.add_argument("--noise", type=float, default=0.0, help="character corruption rate for the fixture recogniser")
    p_ing.add_argument("--reset", action="store_true", help="delete the existing database first")

    p_run = sub.add_parser("run", help="one section in, notes out")
    p_run.add_argument("--section", default="3.1")
    p_run.add_argument("--writer", default="extractive", choices=["extractive", "naive"])
    p_run.add_argument("--mode", default="hybrid", choices=["dense", "hybrid", "graph"])
    p_run.add_argument("--depth", default=None, choices=["brief", "standard", "deep"],
                       help="how deeply to write this section; the earlier notes' measured band is "
                            "reported beside it as a diagnostic, not used to set the length (D84)")
    p_run.add_argument("--json", action="store_true")

    p_eval = sub.add_parser("eval", help="run the evaluation harness on the fixtures")
    p_eval.add_argument("--out", default=None)
    p_eval.add_argument("--json", action="store_true")

    sub.add_parser("serve", help="start the HTTP service")

    args = parser.parse_args(argv)
    settings = load_settings()

    if args.command == "ingest":
        from .orchestrator import ingest_all

        if args.reset and settings.db_path.exists():
            settings.db_path.unlink()
        result = ingest_all(settings, ocr=args.ocr, noise_rate=args.noise)
        print(json.dumps(result, indent=2))
        return 0

    if args.command == "run":
        from .orchestrator import run_section

        result = run_section(settings, args.section, writer_name=args.writer, mode=args.mode,
                             depth=args.depth)
        if args.json:
            # Draft blocks are dataclasses; json needs their fields, not a repr.
            print(json.dumps(result, indent=2,
                             default=lambda o: getattr(o, "__dict__", str(o))))
        else:
            print(result["markdown"])
            print(f"\n-- {result['lines']} lines, {result['supported']}/{result['claims']} supported, "
                  f"{len(result['withheld'])} withheld, run {result['run_id']}")
        return 0

    if args.command == "eval":
        # The harness lives beside the package rather than inside it, because it
        # is development tooling and not part of what ships.
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from eval.harness import run_harness

        report = run_harness(settings, out_dir=Path(args.out) if args.out else None)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print(report["summary_text"])
        return 0

    if args.command == "serve":
        from .api import serve

        serve(settings)
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
