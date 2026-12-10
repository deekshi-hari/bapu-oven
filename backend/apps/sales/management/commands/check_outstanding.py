"""
python manage.py check_outstanding [--fix]

Compares every customer's cached outstanding balance with their unpaid bills
(BACKEND_PLAN.md → BILLING B.6). Without --fix it only reports; with --fix it
corrects the differences (audited as customer.outstanding_recomputed).
Exit code 1 if differences were found and not fixed (useful for a nightly check).
"""

from django.core.management.base import BaseCommand

from apps.sales.services.outstanding import recompute_outstanding


class Command(BaseCommand):
    help = "Check (and with --fix, correct) customers' outstanding balances against their bills."

    def add_arguments(self, parser):
        """--fix: correct the differences instead of only reporting them."""
        parser.add_argument("--fix", action="store_true", help="Correct the differences.")

    def handle(self, *args, fix=False, **options):
        """Report each difference; exit 1 if any remain unfixed."""
        differences = recompute_outstanding(fix=fix)
        if not differences:
            self.stdout.write(self.style.SUCCESS("All outstanding balances match the bills."))
            return
        for d in differences:
            self.stdout.write(
                f"{d['code']}: cached ₹{d['cached']} but bills say ₹{d['actual']}"
                + (" → fixed" if fix else "")
            )
        if not fix:
            self.stderr.write(f"{len(differences)} difference(s). Run with --fix to correct them.")
            raise SystemExit(1)
