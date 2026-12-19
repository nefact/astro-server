"""Install requirements-test.txt and run: python -m unittest discover -s tests -v."""
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import main


BIRTH = dict(name="Synthetic fixture", year=2000, month=1, day=1,
             hour=12, minute=0, lat=31.23, lng=121.47, tz_str="Asia/Shanghai")
NY = dict(year=2026, lat=40.71, lng=-74.01, tz_str="America/New_York")
FOLD_UTC = ["2026-11-01T05:30:00+00:00", "2026-11-01T06:30:00+00:00"]


class OptionalInputTests(unittest.TestCase):
    def setUp(self):
        key = patch.object(main, "API_KEY", "")
        key.start()
        self.addCleanup(key.stop)
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)

    def test_gender_is_required_only_for_dependent_outputs(self):
        cases = (
            ("/bazi_chart", "luck_pillars", "pillars"),
            ("/ziwei_chart", "decade_periods", "palaces"),
            ("/feng_shui", "kua", "nine_star_ki"),
        )
        for route, key, independent in cases:
            computed = []
            for gender in ("male", "female"):
                with self.subTest(route=route, gender=gender):
                    res = self.client.post(route, json=BIRTH | {"gender": gender})
                    self.assertEqual(res.status_code, 200, res.text)
                    data = res.json()
                    self.assertTrue(data[key])
                    self.assertEqual(data[key + "_status"], "COMPLETE")
                    computed.append(data)
            self.assertNotEqual(computed[0][key], computed[1][key], route)
            for payload in (BIRTH, BIRTH | {"gender": None}):
                with self.subTest(route=route, omitted="gender" not in payload):
                    res = self.client.post(route, json=payload)
                    self.assertEqual(res.status_code, 200, res.text)
                    data = res.json()
                    self.assertIsNone(data[key])
                    self.assertEqual(data[key + "_status"], "BLOCKED")
                    self.assertEqual(data[key + "_reason_code"], "MISSING_GENDER")
                    self.assertEqual(data[independent], computed[0][independent])
            invalid = self.client.post(route, json=BIRTH | {"gender": "unknown"})
            self.assertEqual(invalid.status_code, 422, invalid.text)

    def test_civil_time_gap_and_fold(self):
        routes = ("/natal_chart_coords", "/human_design", "/gene_keys",
                  "/astrocartography", "/vedic_chart", "/bazi_chart", "/ziwei_chart",
                  "/vedic_d7", "/feng_shui", "/iching_birth", "/qimen", "/predictive")
        for route in routes:
            for m, d, h, code, candidates in (
                (3, 8, 2, "NONEXISTENT_LOCAL_TIME", []),
                (11, 1, 1, "AMBIGUOUS_LOCAL_TIME", FOLD_UTC),
            ):
                with self.subTest(route=route, code=code):
                    res = self.client.post(
                        route, json=BIRTH | NY | dict(month=m, day=d, hour=h, minute=30)
                    )
                    self.assertEqual(res.status_code, 422, res.text)
                    detail = res.json()["detail"]
                    self.assertEqual(detail["field"], "question_time" if route == "/qimen" else "birth_time")
                    self.assertEqual(detail["code"], code)
                    self.assertEqual(detail["utc_candidates"], candidates)

    def test_chart_svg_rejects_invalid_local_time_before_rendering(self):
        if main.KerykeionChartSVG is None:
            self.skipTest("SVG drawing is unavailable in this install")
        for m, d, h, code, candidates in (
            (3, 8, 2, "NONEXISTENT_LOCAL_TIME", []),
            (11, 1, 1, "AMBIGUOUS_LOCAL_TIME", FOLD_UTC),
        ):
            with self.subTest(code=code):
                res = self.client.get(
                    "/chart.svg", params=BIRTH | NY | dict(month=m, day=d, hour=h, minute=30)
                )
                self.assertEqual(res.status_code, 422, res.text)
                detail = res.json()["detail"]
                self.assertEqual((detail["field"], detail["code"]), ("birth_time", code))
                self.assertEqual(detail["utc_candidates"], candidates)

    def test_predictive_checks_requested_target_time(self):
        for date, time, code, candidates in (
            ("2026-03-08", "02:30", "NONEXISTENT_LOCAL_TIME", []),
            ("2026-11-01", "01:30", "AMBIGUOUS_LOCAL_TIME", FOLD_UTC),
            ("2026-11-01", "03:30", None, None),
        ):
            with self.subTest(date=date, time=time):
                res = self.client.post("/predictive", json=BIRTH | dict(
                    target_tz="America/New_York", target_date=date, target_time=time
                ))
                self.assertEqual(res.status_code, 422 if code else 200, res.text)
                if code:
                    detail = res.json()["detail"]
                    self.assertEqual((detail["field"], detail["code"]), ("target_time", code))
                    self.assertEqual(detail["utc_candidates"], candidates)

    def test_noon_is_not_substituted_for_unknown_birth_time(self):
        for route in ("/bazi_chart", "/natal_chart_coords", "/predictive"):
            with self.subTest(route=route):
                data = {key: value for key, value in BIRTH.items() if key not in ("hour", "minute")}
                res = self.client.post(route, json=data)
                self.assertEqual(res.status_code, 422, res.text)
