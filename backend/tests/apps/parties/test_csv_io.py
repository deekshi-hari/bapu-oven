"""apps/parties/csv_io.py: wholesale customers CSV export, template and import."""

from decimal import Decimal as D

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.audit import actions
from apps.audit.models import AuditLog
from apps.core.errors import DomainError
from apps.parties import csv_io
from apps.parties.models import Customer

pytestmark = pytest.mark.django_db


def csv_file(text):
    return SimpleUploadedFile("customers.csv", text.encode("utf-8"))


def body(response):
    return response.content.decode("utf-8").lstrip("\ufeff")


def test_export_leaves_out_the_walk_in_customer(hotel, walk_in):
    lines = body(csv_io.export_customers(Customer.objects.all())).splitlines()
    assert lines == [
        "code,name,contact_person,phone,alt_phone,address,latitude,longitude,credit_limit",
        'C0001,Hotel Sagar,Ramesh,9845012345,,"12 MG Road, Bengaluru",12.975526,77.606934,5000.00',
    ]


def test_template_rows_import_cleanly(owner_user):
    text = body(csv_io.import_template())
    lines = text.splitlines()
    assert lines[0] == ",".join([*csv_io.COLUMNS, "map_link"]) and len(lines) == 3
    report = csv_io.import_customers(owner_user, csv_file(text), dry_run=False)
    assert report["valid"] and report["summary"]["create"] == 2
    stall = Customer.objects.get(name="Sri Krishna Tea Stall")  # the row with a map_link
    assert (stall.latitude, stall.longitude) == (D("12.308603"), D("76.653155"))


def test_dry_run_then_apply(owner_user):
    text = (
        "name,phone,address,latitude,longitude,map_link,credit_limit\n"
        'Hotel Sagar,+91 98450 12345,"12 MG Road, Bengaluru",12.9755264,77.6069344,,5000\n'
        'Tea Stall,9900011122,Bus stand,,,"12.308603, 76.653155",\n'
    )
    report = csv_io.import_customers(owner_user, csv_file(text))
    assert (
        report["summary"]["create"] == 2 and not Customer.objects.filter(is_walk_in=False).exists()
    )
    csv_io.import_customers(owner_user, csv_file(text), dry_run=False)
    hotel = Customer.objects.get(name="Hotel Sagar")
    assert (hotel.code, hotel.phone, hotel.credit_limit) == ("C0001", "9845012345", D("5000"))
    assert (hotel.address, hotel.latitude, hotel.longitude) == (
        "12 MG Road, Bengaluru",
        D("12.975526"),
        D("77.606934"),
    )
    stall = Customer.objects.get(name="Tea Stall")
    assert (stall.credit_limit, stall.latitude, stall.longitude) == (
        0,
        D("12.308603"),
        D("76.653155"),
    )
    assert AuditLog.objects.get(action=actions.IMPORT_CUSTOMERS).metadata["create"] == 2


def test_numbers_win_over_the_map_link(owner_user):
    text = (
        "name,phone,address,latitude,longitude,map_link\n"
        "Hotel Sagar,9845012345,MG Road,12.975526,77.606934,https://maps.app.goo.gl/x\n"
    )
    assert csv_io.import_customers(owner_user, csv_file(text))["valid"]


def test_update_moves_the_location_and_blank_cells_keep_it(owner_user, hotel):
    text = (
        "code,name,latitude,longitude,map_link\n"
        'C0001,,,,"https://www.google.com/maps/@12.976,77.607,17z"\n'
    )
    report = csv_io.import_customers(owner_user, csv_file(text), dry_run=False)
    assert report["rows"][0]["action"] == "update"
    hotel.refresh_from_db()
    assert (hotel.latitude, hotel.longitude) == (D("12.976"), D("77.607"))
    report = csv_io.import_customers(
        owner_user, csv_file("code,name,phone,latitude,longitude\nC0001,,,,\n"), dry_run=False
    )
    hotel.refresh_from_db()
    assert report["rows"][0]["action"] == "unchanged" and hotel.latitude == D("12.976")


def test_credit_limit_change_is_audited_with_the_import_reason(owner_user, hotel):
    report = csv_io.import_customers(
        owner_user, csv_file("code,name,credit_limit\nC0001,,7000\n"), dry_run=False
    )
    assert report["rows"][0]["action"] == "update"
    entry = AuditLog.objects.get(action=actions.CUSTOMER_CREDIT_CHANGED)
    assert entry.metadata == {"reason": "CSV import"}


def test_export_then_import_changes_nothing(owner_user, hotel):
    exported = body(csv_io.export_customers(Customer.objects.all()))
    report = csv_io.import_customers(owner_user, csv_file(exported), dry_run=False)
    assert report["summary"]["unchanged"] == 1


@pytest.mark.parametrize(
    "row,column",
    [
        ("C0000,Walk-in,,,,,,", "code"),  # the walk-in customer can't be imported over
        ("C0099,Ghost,,,,,,", "code"),
        (",New Hotel,123,MG Road,12.9,77.6,,", "phone"),
        (",New Hotel,,MG Road,12.9,77.6,,", "phone"),
        (",New Hotel,9000000000,MG Road,12.9,77.6,,lots", "credit_limit"),
        (",New Hotel,9000000000,,12.9,77.6,,", "address"),
        (",New Hotel,9000000000,MG Road,,,,", "location"),
        (",New Hotel,9000000000,MG Road,12.9,,,", "location"),
        (",New Hotel,9000000000,MG Road,0,0,,", "location"),
        (",New Hotel,9000000000,MG Road,,,https://maps.app.goo.gl/x,", "map_link"),
        ("C0001,,,,,,https://maps.app.goo.gl/x,", "map_link"),
    ],
)
def test_row_errors(owner_user, walk_in, hotel, row, column):
    header = "code,name,phone,address,latitude,longitude,map_link,credit_limit\n"
    report = csv_io.import_customers(owner_user, csv_file(header + row + "\n"))
    assert not report["valid"] and column in report["rows"][0]["errors"]


def test_any_error_means_nothing_is_saved(owner_user):
    text = (
        "name,phone,address,latitude,longitude\n"
        "Good Hotel,9000000000,MG Road,12.9,77.6\nBad Hotel,12,MG Road,12.9,77.6\n"
    )
    with pytest.raises(DomainError) as exc:
        csv_io.import_customers(owner_user, csv_file(text), dry_run=False)
    assert exc.value.code == "IMPORT_INVALID"
    assert not Customer.objects.filter(is_walk_in=False).exists()
