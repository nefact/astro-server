"""Run from the repository root: python -m unittest discover -s tests -v."""
import json
import unittest
from datetime import datetime
from pathlib import Path

from main import BAZI_BRANCHES, BAZI_STEMS, BaziRequest, bazi_chart, bazi_jie_term, JIE_TERMS

# Cached independent lunar-python 1.5.0 reference data: +/-45 minutes
# from each of the 12 Jie in 2000, 2024, 2026 and 2027 in Asia/Shanghai.
FIXTURES = json.loads(Path(__file__).with_name("bazi_jie_fixtures.json").read_text(encoding="utf-8"))
STEMS = dict(zip(BAZI_STEMS, "甲乙丙丁戊己庚辛壬癸"))
BRANCHES = dict(zip(BAZI_BRANCHES, "子丑寅卯辰巳午未申酉戌亥"))


def chart(moment, zone="Asia/Shanghai", gender="male"):
    birth = datetime.fromisoformat(moment)
    return bazi_chart(BaziRequest(name="Synthetic fixture", city="Synthetic fixture",
                                  year=birth.year, month=birth.month, day=birth.day,
                                  hour=birth.hour, minute=birth.minute, lat=31.23,
                                  lng=121.47, tz_str=zone, gender=gender))


def pillar(result, key):
    p = result["pillars"][key]
    return STEMS[p["stem"]] + BRANCHES[p["branch"]]


class BaZiJieTests(unittest.TestCase):
    def test_month_and_year_across_all_twelve_terms(self):
        for moment, year, month in FIXTURES:
            with self.subTest(moment=moment):
                result = chart(moment)
                self.assertEqual((pillar(result, "year"), pillar(result, "month")),
                                 (year, month))
                self.assertGreaterEqual(result["luck_pillars"][0]["start_age"], 0)
                self.assertLess(result["luck_pillars"][0]["start_age"], 12)

    def test_january_december_and_timezone_year_rollover(self):
        for moment, zone, expected in (
            ("2026-01-01T00:00", "Pacific/Kiritimati", "戊子"),
            ("2026-12-31T23:59", "Pacific/Honolulu", "庚子"),
        ):
            with self.subTest(moment=moment, zone=zone):
                self.assertEqual(pillar(chart(moment, zone), "month"), expected)
                result = chart(moment, zone, gender="female")
                self.assertEqual(pillar(result, "month"), expected)
                self.assertTrue(0 <= result["luck_pillars"][0]["start_age"] < 12)

    def test_supported_year_edges_and_order(self):
        for year, moment in ((1000, "1000-01-01T00:00"), (2100, "2100-12-31T23:59")):
            with self.subTest(year=year):
                terms = [bazi_jie_term(year, t)[2] for t in JIE_TERMS]
                self.assertTrue(all(28 < b - a < 33 for a, b in zip(terms, terms[1:])))
                self.assertEqual(pillar(chart(moment), "month")[1], "子")

    def test_previous_day_and_hour_convention_unchanged(self):
        result = chart("2000-01-01T23:30")
        self.assertEqual((pillar(result, "day"), pillar(result, "hour")), ("戊午", "壬子"))
