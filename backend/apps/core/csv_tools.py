"""
CSV reading and writing shared by every import/export (BACKEND_PLAN.md → PRODUCTS P.9).

Files usually come from Excel ("Save as → CSV UTF-8"), so reading accepts:
  * UTF-8 with or without the BOM Excel adds;
  * comma or semicolon separators (Excel uses ";" in some regions);
  * header names in any case, with spaces or underscores ("Retail Price" = "retail_price").
Written files start with a BOM so Excel shows ₹ and other characters correctly.
"""

import csv
import io
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone

from .errors import DomainError, bad_request

TRUE_WORDS = {"true", "yes", "y", "1"}
FALSE_WORDS = {"false", "no", "n", "0"}


@dataclass
class CsvRow:
    """One data row: its line number in the file (header = line 1) and its cells."""

    line: int
    values: dict[str, str]

    def get(self, column: str) -> str:
        """The cell for `column`, trimmed ("" if the column isn't in the file)."""
        return self.values.get(column, "")


def normalise_header(name: str) -> str:
    """ "Retail Price " -> "retail_price"."""
    return "_".join((name or "").strip().lower().replace("-", " ").split())


def read_csv(upload, *, required: set[str], optional: set[str]) -> list[CsvRow]:
    """Read an uploaded CSV file into rows.

    Checks (each failure is a 400 error for the whole file):
      * size <= CSV_IMPORT_MAX_BYTES and rows <= CSV_IMPORT_MAX_ROWS (IMPORT_TOO_LARGE);
      * readable as UTF-8, has a header row, every `required` column present,
        no unknown or repeated columns (IMPORT_INVALID).
    Completely empty rows are skipped.
    """
    max_bytes = settings.CSV_IMPORT_MAX_BYTES
    max_rows = settings.CSV_IMPORT_MAX_ROWS
    raw = upload.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise bad_request(
            "IMPORT_TOO_LARGE",
            f"The file is larger than {max_bytes // (1024 * 1024)} MB.",
            {"max_bytes": max_bytes},
        )
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise bad_request(
            "IMPORT_INVALID",
            "The file is not UTF-8. In Excel use 'Save as → CSV UTF-8'.",
        ) from exc
    if not text.strip():
        raise bad_request("IMPORT_INVALID", "The file is empty.")

    first_line = text.splitlines()[0]
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    header = [normalise_header(h) for h in next(reader)]

    problems = {}
    missing = sorted(required - set(header))
    if missing:
        problems["missing_columns"] = missing
    unknown = sorted({h for h in header if h} - required - optional)
    if unknown:
        problems["unknown_columns"] = unknown
    repeated = sorted({h for h in header if h and header.count(h) > 1})
    if repeated:
        problems["repeated_columns"] = repeated
    if problems:
        problems["expected_columns"] = sorted(required) + sorted(optional)
        raise bad_request("IMPORT_INVALID", "The columns don't match the template.", problems)

    rows = []
    for line, cells in enumerate(reader, start=2):
        if not any(cell.strip() for cell in cells):
            continue
        if len(rows) >= max_rows:
            raise bad_request(
                "IMPORT_TOO_LARGE",
                f"The file has more than {max_rows} rows.",
                {"max_rows": max_rows},
            )
        values = {
            column: (cells[i].strip() if i < len(cells) else "")
            for i, column in enumerate(header)
            if column
        }
        rows.append(CsvRow(line=line, values=values))
    return rows


def parse_bool(value: str, default: bool) -> bool:
    """ "yes"/"true"/"1"/"y" -> True, "no"/"false"/"0"/"n" -> False, "" -> default."""
    word = (value or "").strip().lower()
    if not word:
        return default
    if word in TRUE_WORDS:
        return True
    if word in FALSE_WORDS:
        return False
    raise ValueError("Use yes/no (or true/false).")


def parse_decimal(value: str) -> Decimal | None:
    """ "12.50" -> Decimal("12.50"); "" -> None. Commas as thousands separators and a
    leading ₹ are accepted ("₹1,250.00")."""
    text = (value or "").strip().replace(",", "").lstrip("₹").strip()
    if not text:
        return None
    try:
        number = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("Not a number.") from exc
    if not number.is_finite():
        raise ValueError("Not a number.")
    return number


def format_bool(value: bool) -> str:
    """True -> "yes", False -> "no" (what people type in Excel)."""
    return "yes" if value else "no"


def csv_response(basename: str, header: list[str], rows: list[list]) -> HttpResponse:
    """A CSV download named e.g. "products-2025-06-01.csv", with a BOM for Excel."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow(["" if cell is None else cell for cell in row])
    response = HttpResponse(
        ("\ufeff" + buffer.getvalue()).encode("utf-8"), content_type="text/csv; charset=utf-8"
    )
    filename = f"{basename}-{timezone.localdate():%Y-%m-%d}.csv"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


# ---------------------------------------------------------------------------
# Import reports (shared by every CSV import)
# ---------------------------------------------------------------------------
class RowError(Exception):
    """A problem with one CSV row: {"column": ["message"]}."""

    def __init__(self, errors: dict):
        super().__init__(str(errors))
        self.errors = errors


def errors_from_domain(exc: DomainError) -> dict:
    """Turn a service error into {"column": [messages]} for the row report."""
    details = exc.details or {}
    fieldish = {k: v for k, v in details.items() if isinstance(v, list)}
    return fieldish or {"row": [exc.message]}


def error_row(row: CsvRow, errors: dict) -> dict:
    """Report entry for a row that failed."""
    return {
        "line": row.line,
        "action": "error",
        "code": row.get("code") or None,
        "name": row.get("name") or None,
        "notes": [],
        "errors": errors,
    }


def build_report(results: list[dict], dry_run: bool) -> dict:
    """Summary + per-row results for an import."""
    count = {a: sum(1 for r in results if r["action"] == a) for a in ("create", "update")}
    unchanged = sum(1 for r in results if r["action"] == "unchanged")
    errors = sum(1 for r in results if r["action"] == "error")
    return {
        "dry_run": dry_run,
        "valid": errors == 0,
        "summary": {"rows": len(results), **count, "unchanged": unchanged, "errors": errors},
        "rows": results,
    }
