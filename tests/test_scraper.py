"""Offline tests for the CD ELECTRIC BIKE scraper (no network access)."""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scraper  # noqa: E402

POSTING = {
    "@context": "https://schema.org",
    "@type": "JobPosting",
    "title": "Însotitor Grup Turistic",
    "datePosted": "2026-11-07T21:44:21+02:00",
    "validThrough": "2026-12-07T23:59:59+02:00",
    "hiringOrganization": {
        "@type": "Organization", "name": "CD ELECTRIC BIKE S.R.L."},
    "jobLocation": {
        "@type": "Place", "address": {
            "@type": "PostalAddress", "addressLocality": "Novaci",
            "addressRegion": "Gorj", "addressCountry": "RO"}},
}
PAGE = ("<html><head><script type=\"application/ld+json\">"
        + __import__("json").dumps(POSTING, ensure_ascii=False)
        + "</script></head><body>...</body></html>")

OLD_PAGE = PAGE.replace("2026-11-07", "2025-01-07")
OTHER_COMPANY = PAGE.replace("CD ELECTRIC BIKE S.R.L.", "ALTĂ FIRMĂ S.R.L.")
EXPIRED_PAGE = PAGE.replace("2026-12-07", "2026-11-01")


class TestHelpers(unittest.TestCase):
    def test_parse_job_posting(self):
        posting = scraper.parse_job_posting(PAGE)
        self.assertEqual(posting["title"], "Însotitor Grup Turistic")
        self.assertEqual(posting["hiringOrganization"]["name"], scraper.COMPANY)

    def test_clean_city(self):
        self.assertEqual(scraper.clean_city({"address": {
            "addressLocality": "Novaci", "addressRegion": "Gorj"}}), "Novaci")
        self.assertEqual(scraper.clean_city({"address": {
            "addressLocality": "Bucuresti"}}), "București")

    def test_parse_date(self):
        self.assertEqual(scraper.parse_date("2026-11-07T21:44:21+02:00"),
                         date(2026, 11, 7))

    def test_fresh_and_valid(self):
        posting = scraper.parse_job_posting(PAGE)
        self.assertTrue(scraper.is_valid(posting, date(2026, 11, 29)))
        self.assertFalse(scraper.is_valid(scraper.parse_job_posting(OLD_PAGE),
                                          date(2026, 11, 29)))
        self.assertFalse(scraper.is_valid(scraper.parse_job_posting(OTHER_COMPANY),
                                          date(2026, 11, 29)))

    def test_expired_is_skipped(self):
        self.assertFalse(scraper.is_valid(scraper.parse_job_posting(EXPIRED_PAGE),
                                          date(2026, 11, 29)))

    def test_build_job_has_no_personal_data(self):
        url = "https://www.9to5.ro/loc-de-munca/insotitor-grup-turistic-2/"
        job = scraper.build_job(url, scraper.parse_job_posting(PAGE))
        self.assertEqual(job["url"], url)
        self.assertEqual(job["cif"], scraper.CIF)
        self.assertEqual(job["location"], ["Novaci"])
        self.assertNotIn("jobs@9to5.ro", repr(job))
        self.assertTrue(job["date"].endswith("Z"))


if __name__ == "__main__":
    unittest.main()
