#!/usr/bin/env python3
"""Build a reimbursement spreadsheet from a KBC 'Alle uitgaven' CSV."""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from boekje.enrich import LookupFailed, MissingApiKeyError
from boekje.excel import write_report
from boekje.pipeline import run_pipeline


def _parse_iso_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {value!r}") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Turn a KBC outgoing-payments CSV into a reimbursement workbook."
    )
    parser.add_argument("--start", required=True, type=_parse_iso_date, help="Inclusive start date (YYYY-MM-DD)")
    parser.add_argument("--end", required=True, type=_parse_iso_date, help="Inclusive end date (YYYY-MM-DD)")
    parser.add_argument("--input", required=True, help="Path to the KBC CSV export")
    parser.add_argument("--output", required=True, help="Path to write the .xlsx report")
    parser.add_argument(
        "--skip-ai",
        action="store_true",
        help="Do not ask Claude who was paid (earlier answers are still reused)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    args = build_parser().parse_args(argv)

    try:
        result = run_pipeline(Path(args.input).read_bytes(), args.start, args.end, skip_ai=args.skip_ai)
    except (MissingApiKeyError, LookupFailed) as exc:
        print(exc, file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"Could not read the CSV: {exc}", file=sys.stderr)
        return 2

    write_report(args.output, result.rows, args.start, args.end)
    expenses = sum(1 for row in result.rows if not row.incoming)
    incoming = len(result.rows) - expenses
    print(
        f"Parsed {result.parsed} rows, kept {result.kept} in range, "
        f"dropped {result.dropped_internal} internal transfers, "
        f"wrote {expenses} expenses to {args.output}"
        + (f" ({incoming} money in shown in the app only)." if incoming else ".")
    )
    if args.skip_ai and result.leftover_codes:
        print(f"Skipped AI for {len(result.leftover_codes)} leftover merchant code(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
