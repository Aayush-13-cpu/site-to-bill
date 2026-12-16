from datetime import date, datetime, timedelta

from odoo.tests import BaseCase, tagged

from odoo.addons.cm_base.bikram_sambat import format_bs, to_ad, to_bs

FIRST_AD, LAST_AD = date(1943, 4, 14), date(2030, 4, 13)  # BS 2000-01-01 .. last day of 2086


@tagged("post_install", "-at_install")
class TestBikramSambat(BaseCase):
    def test_known_dates(self):
        known = {
            FIRST_AD: (2000, 1, 1),
            date(2023, 4, 14): (2080, 1, 1),   # Nepali New Year 2080
            date(2024, 4, 13): (2081, 1, 1),   # Nepali New Year 2081
            date(2025, 4, 14): (2082, 1, 1),   # Nepali New Year 2082
            date(2026, 4, 14): (2083, 1, 1),   # Nepali New Year 2083
            date(2026, 11, 17): (2083, 8, 1),  # 1 Mangsir 2083
        }
        for ad, bs in known.items():
            self.assertEqual(to_bs(ad), bs, ad)
            self.assertEqual(to_ad(*bs), ad, bs)

    def test_every_day_round_trips_and_steps_by_one(self):
        day, previous = FIRST_AD, None
        while day <= LAST_AD:
            bs = to_bs(day)
            self.assertIsNotNone(bs, day)
            self.assertEqual(to_ad(*bs), day, bs)
            if previous:
                y, m, d = previous
                self.assertIn(bs, {(y, m, d + 1), (y, m + 1, 1), (y + 1, 1, 1)}, day)
                if bs[2] == 1:
                    self.assertIn(d, (29, 30, 31, 32), previous)  # real BS month lengths only
            previous, day = bs, day + timedelta(days=1)
        self.assertEqual(previous[0], 2086)

    def test_outside_range_is_never_guessed(self):
        self.assertIsNone(to_bs(FIRST_AD - timedelta(days=1)))
        self.assertIsNone(to_bs(LAST_AD + timedelta(days=1)))
        self.assertEqual(format_bs(LAST_AD + timedelta(days=1)), "n/a")
        for bad in ((2081, 13, 1), (2081, 1, 33), (2081, 0, 1), (1999, 12, 30), (2087, 1, 1)):
            with self.assertRaises(ValueError):
                to_ad(*bad)

    def test_format(self):
        self.assertEqual(format_bs(date(2026, 11, 17)), "1 Mangsir 2083")
        self.assertEqual(format_bs(datetime(2024, 4, 13, 23, 59)), "1 Baishakh 2081")
        self.assertEqual(format_bs(False), "")
