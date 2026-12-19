import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import swisseph as swe
from fastapi.testclient import TestClient

import main


class DateOnlyHTTPTests(unittest.TestCase):
    def setUp(self):
        api_key = patch.object(main, "API_KEY", "synthetic-test-key")
        api_key.start()
        self.addCleanup(api_key.stop)
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)
        self.headers = {"x-api-key": "synthetic-test-key"}
        self.western = "/natal_date_only"
        self.bazi = "/bazi_date_only"

    def request(self, path, year, month, day, tz_str="Asia/Shanghai", **extra):
        return self.client.post(path, headers=self.headers, json={
            "year": year, "month": month, "day": day, "tz_str": tz_str, **extra,
        })

    def assert_response(self, response, system):
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["system_id"], system)
        self.assertEqual(data["status"], "PRELIMINARY")
        self.assertEqual(data["birth_precision"], "DATE_ONLY")
        self.assertEqual(data["engine"]["status"], "preliminary")
        self.assertFalse({"birth_time", "birth_datetime", "hour", "minute"} & data.keys())
        return data

    def test_leap_day_reports_only_real_western_samples(self):
        data = self.assert_response(self.request(
            self.western, 2024, 2, 29, "Asia/Makassar", lat=-8.5, lng=115.3), "SYS-01")
        self.assertEqual(data["civil_day"], {
            "date": "2024-02-29", "timezone": "Asia/Makassar",
            "start_utc_inclusive": "2024-02-28T16:00:00+00:00",
            "end_utc_exclusive": "2024-02-29T16:00:00+00:00",
            "duration_seconds": 86400,
        })
        self.assertEqual([sample["utc"] for sample in data["samples"]], [
            "2024-02-28T16:00:00+00:00", "2024-02-29T15:59:59+00:00"])
        for sample, jd in zip(data["samples"], [
            swe.julday(2024, 2, 28, 16), swe.julday(2024, 2, 29, 16 - 1 / 3600),
        ]):
            for planet, body in [("sun", swe.SUN), ("moon", swe.MOON)]:
                reference, _ = swe.calc_ut(jd, body, swe.FLG_SWIEPH)
                self.assertAlmostEqual(sample[f"{planet}_longitude_deg"], reference[0], places=8)
        for feature in ["houses", "angles", "exact_natal_degrees", "natal_aspects",
                        "time_scoped_features"]:
            self.assertEqual(data["availability"][feature], "BLOCKED_UNKNOWN_BIRTH_TIME")
            self.assertNotIn(feature, data)
        self.assertIn("not the person's natal coordinates", data["sample_meaning"])

    def test_dst_gap_and_fold_with_unambiguous_day_bounds(self):
        for month, day, duration, start_hour, end_hour in [
            (3, 10, 23, 5, 4), (11, 3, 25, 4, 5),
        ]:
            with self.subTest(month=month):
                data = self.assert_response(self.request(
                    self.western, 2024, month, day, "America/New_York"), "SYS-01")
                civil_day = data["civil_day"]
                start = datetime.fromisoformat(civil_day["start_utc_inclusive"])
                end = datetime.fromisoformat(civil_day["end_utc_exclusive"])
                self.assertEqual((start.hour, end.hour), (start_hour, end_hour))
                self.assertEqual(end - start, timedelta(hours=duration))
                self.assertEqual(civil_day["duration_seconds"], duration * 3600)
                self.assertEqual(datetime.fromisoformat(data["samples"][1]["utc"]),
                                 end - timedelta(seconds=1))

    def test_both_endpoints_reject_invalid_skipped_clock_and_other_invalid_inputs(self):
        for path in (self.western, self.bazi):
            with self.subTest(path=path):
                for response, code in [
                    (self.request(path, 2023, 2, 29), "INVALID_CIVIL_DATE"),
                    (self.request(path, 2011, 12, 30, "Pacific/Apia"), "UNRESOLVABLE_CIVIL_DAY"),
                    (self.request(path, 2024, 2, 29, "UTC+8"), "INVALID_TIMEZONE"),
                    (self.request(path, 2024, 2, 29, hour=12, minute=0), None),
                    (self.request(path, 2024, 2, 29, birth_time=None), None),
                    (self.request(path, 2024, 2, 29, lat=10), None),
                ]:
                    self.assertEqual(response.status_code, 422, response.text)
                    if code:
                        self.assertEqual(response.json()["detail"]["code"], code)
                self.assertEqual(self.client.post(path, json={
                    "year": 2024, "month": 2, "day": 29, "tz_str": "Asia/Shanghai",
                }).status_code, 401)

    @staticmethod
    def stem_branch(pillar):
        return (pillar["stem"], pillar["branch"])

    def assert_bazi_pairs(self, data, expected):
        pairs = data["year_month_pairs"]
        self.assertEqual([(p["starting_at"], self.stem_branch(p["year"]),
                           self.stem_branch(p["month"])) for p in pairs], expected)
        self.assertEqual(pairs[0]["start_utc_inclusive"], data["civil_day"]["start_utc_inclusive"])
        self.assertEqual(pairs[-1]["end_utc_exclusive"], data["civil_day"]["end_utc_exclusive"])
        for left, right in zip(pairs, pairs[1:]):
            self.assertEqual(left["end_utc_exclusive"], right["start_utc_inclusive"])
        for feature in ("day", "hour", "luck_pillars", "day_master", "ten_gods"):
            self.assertTrue(data["availability"][feature].startswith("BLOCKED"))
            self.assertNotIn(feature, data)
            for pair in pairs:
                self.assertNotIn(feature, pair)

    def test_bazi_li_chun_alternatives_are_paired_and_match_exact_endpoint(self):
        data = self.assert_response(self.request(self.bazi, 2024, 2, 4), "SYS-04")
        self.assert_bazi_pairs(data, [
            ("civil_day_start", ("Gui", "Mao"), ("Yi", "Chou")),
            ("Li Chun", ("Jia", "Chen"), ("Bing", "Yin")),
        ])
        self.assertEqual(data["availability"]["year"], "SOLAR_TERM_ALTERNATIVES")
        self.assertEqual(data["availability"]["month"], "SOLAR_TERM_ALTERNATIVES")
        boundary = datetime.fromisoformat(data["year_month_pairs"][1]["start_utc_inclusive"])
        self.assertLess(abs(boundary - datetime.fromisoformat("2024-02-04T08:27:00+00:00")),
                        timedelta(minutes=2))
        for hour, pair in zip((7, 21), data["year_month_pairs"]):
            exact = self.request("/bazi_chart", 2024, 2, 4, name="synthetic",
                                 hour=hour, minute=0, lat=31, lng=121)
            self.assertEqual(exact.status_code, 200, exact.text)
            for feature in ("year", "month"):
                self.assertEqual(self.stem_branch(pair[feature]),
                                 self.stem_branch(exact.json()["pillars"][feature]))

    def test_bazi_normal_and_jie_only_days(self):
        data = self.assert_response(self.request(self.bazi, 2024, 2, 29), "SYS-04")
        self.assert_bazi_pairs(data, [("civil_day_start", ("Jia", "Chen"), ("Bing", "Yin"))])
        for feature in ("year", "month"):
            self.assertEqual(data["availability"][feature], "INVARIANT")
        data = self.assert_response(self.request(self.bazi, 2024, 3, 5), "SYS-04")
        self.assert_bazi_pairs(data, [
            ("civil_day_start", ("Jia", "Chen"), ("Bing", "Yin")),
            ("Jing Zhe", ("Jia", "Chen"), ("Ding", "Mao")),
        ])
        self.assertEqual(data["availability"]["year"], "INVARIANT")
        self.assertEqual(data["availability"]["month"], "SOLAR_TERM_ALTERNATIVES")


if __name__ == "__main__":
    unittest.main()
