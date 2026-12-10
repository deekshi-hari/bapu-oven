"""apps/core/csv_tools.py: reading Excel-made CSV files and writing downloads."""

from decimal import Decimal as D

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core.csv_tools import (
    RowError,
    build_report,
    csv_response,
    error_row,
    parse_bool,
    parse_decimal,
    read_csv,
)
from apps.core.errors import DomainError


def upload(text: str, encoding="utf-8") -> SimpleUploadedFile:
    return SimpleUploadedFile("file.csv", text.encode(encoding), content_type="text/csv")


REQUIRED = frozenset({"name"})
OPTIONAL = frozenset({"price", "unit"})


def read(text, **kw):
    return read_csv(upload(text, **kw), required=set(REQUIRED), optional=set(OPTIONAL))


def test_reads_rows_with_line_numbers_and_trimmed_cells():
    rows = read("name,price\n Egg Puff , 15\n\nTea Cake,360\n")
    assert [(r.line, r.values) for r in rows] == [
        (2, {"name": "Egg Puff", "price": "15"}),
        (4, {"name": "Tea Cake", "price": "360"}),
    ]


def test_excel_bom_semicolons_and_header_spelling():
    rows = read("\ufeffName;Price\nEgg Puff;15\n")
    assert rows[0].values == {"name": "Egg Puff", "price": "15"}


def test_short_rows_are_padded():
    assert read("name,price,unit\nEgg Puff\n")[0].values == {
        "name": "Egg Puff",
        "price": "",
        "unit": "",
    }


@pytest.mark.parametrize(
    "text,key",
    [
        ("price\n15\n", "missing_columns"),
        ("name,colour\nx,red\n", "unknown_columns"),
        ("name,name\nx,y\n", "repeated_columns"),
    ],
)
def test_wrong_columns(text, key):
    with pytest.raises(DomainError) as exc:
        read(text)
    assert exc.value.code == "IMPORT_INVALID" and key in exc.value.details


def test_empty_file_and_wrong_encoding():
    for text, kw in (("", {}), ("name\nCafé\n", {"encoding": "latin-1"})):
        with pytest.raises(DomainError) as exc:
            read(text, **kw)
        assert exc.value.code == "IMPORT_INVALID"


def test_size_and_row_limits(settings):
    settings.CSV_IMPORT_MAX_ROWS = 2
    with pytest.raises(DomainError) as exc:
        read("name\na\nb\nc\n")
    assert exc.value.code == "IMPORT_TOO_LARGE"
    settings.CSV_IMPORT_MAX_BYTES = 10
    with pytest.raises(DomainError) as exc:
        read("name\nsomething long\n")
    assert exc.value.code == "IMPORT_TOO_LARGE"


@pytest.mark.parametrize(
    "text,default,expected",
    [("yes", False, True), ("Y", False, True), ("0", True, False), ("", True, True)],
)
def test_parse_bool(text, default, expected):
    assert parse_bool(text, default) is expected


def test_parse_bool_rejects_other_words():
    with pytest.raises(ValueError):
        parse_bool("maybe", True)


@pytest.mark.parametrize(
    "text,expected", [("12.50", D("12.50")), ("₹1,250.00", D("1250.00")), ("", None)]
)
def test_parse_decimal(text, expected):
    assert parse_decimal(text) == expected


@pytest.mark.parametrize("text", ["abc", "NaN"])
def test_parse_decimal_rejects_non_numbers(text):
    with pytest.raises(ValueError):
        parse_decimal(text)


def test_csv_response_is_an_excel_friendly_download():
    response = csv_response("products", ["name", "price"], [["Egg Puff", D("15.00")], ["X", None]])
    assert response["Content-Type"] == "text/csv; charset=utf-8"
    assert 'filename="products-' in response["Content-Disposition"]
    assert response.content.decode("utf-8") == "\ufeffname,price\r\nEgg Puff,15.00\r\nX,\r\n"


def test_build_report_counts_actions():
    ok = {"line": 2, "action": "create", "code": "P0001", "name": "A", "notes": []}
    row = read("name\nB\n")[0]
    bad = error_row(row, RowError({"name": ["x"]}).errors)
    report = build_report([ok, bad], dry_run=True)
    assert report["valid"] is False
    assert report["summary"] == {"rows": 2, "create": 1, "update": 0, "unchanged": 0, "errors": 1}
