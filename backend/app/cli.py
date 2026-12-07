"""Команды для запуска по расписанию (cron) или вручную.

  python -m app.cli sync-instagram
  python -m app.cli import-csv path/to/purchases.csv
  python -m app.cli import-gsheet
"""
import argparse
from pathlib import Path

from .connectors.instagram import InstagramConnector
from .connectors.purchases import import_csv_text, import_google_sheet
from .db import SessionLocal, init_db


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync-instagram")
    p = sub.add_parser("import-csv")
    p.add_argument("path")
    sub.add_parser("import-gsheet")
    a = ap.parse_args()
    init_db()
    with SessionLocal() as db:
        if a.cmd == "sync-instagram":
            print(InstagramConnector().sync(db))
        elif a.cmd == "import-csv":
            print(import_csv_text(db, Path(a.path).read_text(encoding="utf-8-sig")))
        elif a.cmd == "import-gsheet":
            print(import_google_sheet(db))


if __name__ == "__main__":
    main()
