"""Command line: `crmeta init-db | collect [--every MIN] | check`."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import time

from . import db
from .collector import run
from .config import Settings
from .quality import format_report, run_checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="crmeta")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db", help="create / migrate the PostgreSQL schema")
    p_collect = sub.add_parser("collect", help="run one collection pass (or loop with --every)")
    p_collect.add_argument("--every", type=float, metavar="MINUTES",
                           help="repeat forever, starting a pass every N minutes")
    sub.add_parser("check", help="print the data-quality report")
    args = parser.parse_args(argv)

    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.cmd in ("init-db", "check"):
        url = os.environ.get("DATABASE_URL")
        if not url:
            print("DATABASE_URL is not set", file=sys.stderr)
            return 2
        with db.connect(url) as conn:
            db.init_schema(conn)
            if args.cmd == "check":
                print(format_report(run_checks(conn)))
        return 0

    settings = Settings.from_env()
    if not args.every:
        stats = asyncio.run(run(settings))
        return 0 if stats.players_ok else 1

    period = args.every * 60
    while True:
        started = time.monotonic()
        try:
            asyncio.run(run(settings))
        except Exception:  # noqa: BLE001 — keep the scheduler alive, the run is logged in DB
            logging.exception("collection pass failed")
        time.sleep(max(0.0, period - (time.monotonic() - started)))


if __name__ == "__main__":
    raise SystemExit(main())
