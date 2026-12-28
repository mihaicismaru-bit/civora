"""Offline regression for date-only MFE records on PARTENER.EU."""
from datetime import date
import unittest

from site_nou import build_site, state


class AvailabilityTest(unittest.TestCase):
    row = dict(nr_apel="1289", program="Program Regional Centru",
               denumire_apel="Clustere inovative", stare_apel="IN_EDITARE",
               start_date="2026-12-28", end_date="2027-03-01")

    def test_unconfirmed(self):
        for status in ("IN_EDITARE", None, "UNKNOWN"):
            self.assertEqual(state(dict(self.row, stare_apel=status), date(2027, 1, 2)), "check")

    def test_date_only(self):
        row = dict(self.row, stare_apel="VALIDAT")
        for day, expected in [("2026-12-27", "soon"), ("2026-12-28", "check"),
                              ("2026-12-29", "open"), ("2027-03-01", "check"),
                              ("2027-03-02", None)]:
            self.assertEqual(state(row, date.fromisoformat(day)), expected)

    def test_public_views(self):
        pages = build_site([self.row], date(2026, 12, 28))
        home = pages["index.html"]
        self.assertIn("Deschise acum (0)", home)
        self.assertIn("De verificat (1)", home)
        self.assertIn('data-s="check"', home)
        self.assertIn('id="check"', pages["calendar-apeluri/index.html"])
        detail = pages["apel/regional-centru-1289/index.html"]
        self.assertIn("Verifică disponibilitatea", detail)
        self.assertNotIn("Deschis. Termen", detail)


if __name__ == "__main__":
    unittest.main()
