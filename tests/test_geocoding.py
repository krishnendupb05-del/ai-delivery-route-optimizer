import io
import json
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend import database
from backend.app import app
from backend.geocoding import _GEOCODE_CACHE, geocode_place


class TestPlaceNameGeocoding(unittest.TestCase):
    def setUp(self):
        _GEOCODE_CACHE.clear()
        self.client = app.test_client()
        database.init_db()
        database.seed_sample_stops()

    def test_geocode_gazetteer_fallback(self):
        with patch("backend.geocoding.urllib.request.urlopen", side_effect=OSError("offline")):
            lat, lng, resolved = geocode_place("Kottayam")
        self.assertAlmostEqual(lat, 9.5916, places=3)
        self.assertAlmostEqual(lng, 76.5222, places=3)
        self.assertIn("Kottayam", resolved)

    def test_geocode_nominatim_mocked(self):
        fake_payload = json.dumps([
            {"lat": "9.4981", "lon": "76.3388", "display_name": "Alappuzha, Kerala, India"}
        ]).encode("utf-8")

        class _FakeResp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        with patch("backend.geocoding.urllib.request.urlopen", return_value=_FakeResp(fake_payload)):
            lat, lng, resolved = geocode_place("Alappuzha")
        self.assertAlmostEqual(lat, 9.4981, places=4)
        self.assertAlmostEqual(lng, 76.3388, places=4)
        self.assertIn("Alappuzha", resolved)

    def test_geocode_unknown_or_empty_raises(self):
        with self.assertRaises(ValueError):
            geocode_place("   ")
        with patch("backend.geocoding.urllib.request.urlopen", side_effect=OSError("offline")):
            with self.assertRaises(ValueError):
                geocode_place("UnknownNonexistentPlaceXYZ123")

    def test_api_add_stop_by_place_name_only_and_optimize_abc(self):
        with patch("backend.geocoding.urllib.request.urlopen", side_effect=OSError("offline")):
            resp = self.client.post(
                "/api/stops",
                json={
                    "place_name": "Kottayam",
                    "demand": 20.0,
                    "priority": "HIGH",
                    "tw_start": 30.0,
                    "tw_end": 240.0,
                },
            )
            self.assertEqual(resp.status_code, 201)
            data = resp.get_json()
            self.assertTrue(data["success"])
            self.assertEqual(data["name"], "Kottayam")
            self.assertAlmostEqual(data["lat"], 9.5916, places=3)
            self.assertAlmostEqual(data["lng"], 76.5222, places=3)

            # Verify ABC optimizes cleanly with the place-name-added stop
            opt_resp = self.client.post(
                "/api/optimize",
                json={"algorithm": "abc", "capacity": 80.0, "iterations": 20},
            )
            self.assertEqual(opt_resp.status_code, 200)
            opt_data = opt_resp.get_json()
            self.assertIn(data["id"], opt_data["route_ids"])

            # Verify unknown place returns 422
            bad_resp = self.client.post(
                "/api/stops",
                json={"place_name": "UnknownPlaceXYZ999", "demand": 10.0},
            )
            self.assertEqual(bad_resp.status_code, 422)

    def test_api_geocode_endpoint(self):
        with patch("backend.geocoding.urllib.request.urlopen", side_effect=OSError("offline")):
            resp = self.client.get("/api/geocode?q=Thiruvalla")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertAlmostEqual(data["lat"], 9.3842, places=3)


if __name__ == "__main__":
    unittest.main()
