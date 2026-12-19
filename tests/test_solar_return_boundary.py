import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import swisseph as swe
from fastapi.testclient import TestClient

import main


UTC = timezone.utc
GREENWICH = {
    "name": "Synthetic", "year": 2000, "month": 1, "day": 1, "hour": 12,
    "minute": 0, "lat": 51.48, "lng": 0.0, "tz_str": "Etc/UTC",
}


class PredictiveSolarReturnTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app)
        main.init_ephemeris()
        flags = swe.FLG_SWIEPH
        natal_lon = swe.calc_ut(swe.julday(2000, 1, 1, 12), swe.SUN, flags)[0][0]
        # Check the API's custom solver against Swiss Ephemeris's own crossing
        # routine. Each key identifies the January birthday cycle, even when
        # the physical crossing falls in late December of the previous year.
        cls.reference = {
            year: datetime(year, 1, 1, tzinfo=UTC) + timedelta(
                days=swe.solcross_ut(
                    natal_lon, swe.julday(year - 1, 12, 29, 0), flags,
                ) - swe.julday(year, 1, 1, 0)
            )
            for year in (2026, 2027)
        }

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def predictive(self, target_date, target_time, target_tz="Etc/UTC", **birth):
        payload = dict(GREENWICH, **birth, target_date=target_date,
                       target_time=target_time, target_tz=target_tz)
        response = self.client.post(
            "/predictive", json=payload, headers={"X-API-Key": main.API_KEY},
        )
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        target = datetime.fromisoformat(result["target_moment"]["utc"])
        solar_return = result["solar_return"]
        moment = datetime.fromisoformat(solar_return["moment_utc"])
        self.assertLessEqual(moment, target)
        self.assertLess(solar_return["sun_error_arcsec"], 0.01)
        self.assertIn("ascendant", solar_return)
        self.assertIn("house", solar_return["planets"]["sun"])
        return moment, target, result

    def assert_crossing(self, moment, year):
        self.assertLess(abs(moment - self.reference[year]), timedelta(seconds=1))

    def test_before_crossing_uses_previous_return(self):
        for clock in ("00:00", "01:08"):
            with self.subTest(clock=clock):
                moment, target, _ = self.predictive("2027-01-01", clock)
                self.assertLess(target, self.reference[2027])
                self.assert_crossing(moment, 2026)

    def test_after_crossing_uses_current_return(self):
        moment, target, _ = self.predictive("2027-01-01", "01:09")
        self.assertGreater(target, self.reference[2027])
        self.assert_crossing(moment, 2027)

    def test_local_year_before_utc_year_still_uses_latest_return(self):
        moment, target, result = self.predictive(
            "2026-12-31", "17:09", "America/Los_Angeles",
        )
        self.assertEqual(result["target_moment"]["local"], "2026-12-31T17:09:00-08:00")
        self.assertEqual(target.isoformat(), "2027-01-01T01:09:00+00:00")
        self.assert_crossing(moment, 2027)

    def test_local_year_after_utc_year_is_not_the_search_anchor(self):
        moment, target, _ = self.predictive(
            "2027-01-01", "01:00", "Pacific/Kiritimati",
        )
        self.assertEqual(target.isoformat(), "2026-12-31T11:00:00+00:00")
        self.assert_crossing(moment, 2026)

    def test_birth_instant_is_inclusive_with_nonzero_minute(self):
        moment, target, _ = self.predictive("2000-01-01", "12:01", minute=1)
        self.assertEqual(moment, target)

    def test_ordinary_date_preserves_forecast_and_return_chart(self):
        moment, _, result = self.predictive("2027-08-01", "12:00")
        self.assert_crossing(moment, 2027)
        self.assertEqual(result["solar_return"]["location"], {"lat": 51.48, "lng": 0.0})
        self.assertIn("moon", result["transits"]["positions"])
        self.assertIn("angles", result["progressions"])

    def test_unexpected_future_fallback_fails_closed(self):
        with patch.object(main, "find_solar_term_jd", side_effect=[2453001, 2453001]):
            with self.assertRaisesRegex(RuntimeError, "at or before the target moment"):
                main.most_recent_solar_return(2453000, 280.0)


if __name__ == "__main__":
    unittest.main()
