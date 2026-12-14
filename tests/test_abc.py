import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from algorithms.core_models import DistanceMatrix
from algorithms.engine import abc
from algorithms.engine.abc import ABCParams
from algorithms.engine_adapter import build_problem, optimize as adapter_optimize
from algorithms.sample_data import get_sample_scenario
from backend import database
from backend.app import app


class TestABCAlgorithm(unittest.TestCase):
    def setUp(self):
        scenario = get_sample_scenario()
        self.stops = scenario["stops"]
        self.vehicle = scenario["vehicle"]
        self.dm = DistanceMatrix(self.stops)
        self.problem, _ = build_problem(self.stops, self.vehicle, self.dm)

    def test_abc_params_validation(self):
        with self.assertRaises(ValueError):
            ABCParams(colony_size=1)
        with self.assertRaises(ValueError):
            ABCParams(iterations=0)
        with self.assertRaises(ValueError):
            ABCParams(limit=0)

    def test_abc_reproducibility_and_convergence(self):
        params = ABCParams(colony_size=15, iterations=30, limit=8)
        r1 = abc.run(self.problem, params=params, seed=42)
        r2 = abc.run(self.problem, params=params, seed=42)

        self.assertEqual(r1.order, r2.order)
        self.assertEqual(r1.cost, r2.cost)
        self.assertEqual(sorted(r1.order), list(range(self.problem.num_stops)))
        self.assertEqual(len(r1.history), 30)
        # Best-so-far history must be monotonically non-increasing
        for prev, curr in zip(r1.history, r1.history[1:]):
            self.assertLessEqual(curr, prev)
        self.assertGreater(len(r1.snapshots), 0)

    def test_abc_warm_start_and_zero_stops(self):
        n = self.problem.num_stops
        warm = list(reversed(range(n)))
        res = abc.run(
            self.problem,
            params=ABCParams(colony_size=10, iterations=10, limit=5),
            seed=7,
            warm_start=warm,
        )
        self.assertEqual(sorted(res.order), list(range(n)))

        with self.assertRaises(ValueError):
            abc.run(self.problem, warm_start=[0, 0])

        empty_problem = self.problem.__class__(
            stops=[],
            vehicle=self.problem.vehicle,
            distance_matrix=[[0.0]],
        )
        empty_res = abc.run(empty_problem)
        self.assertEqual(empty_res.order, [])
        self.assertEqual(empty_res.cost, 0.0)

    def test_abc_avoids_closed_edges(self):
        closed_problem = self.problem.with_closed_edges([(0, 1), (1, 5)])
        res = abc.run(
            closed_problem,
            params=ABCParams(colony_size=20, iterations=40, limit=10),
            seed=42,
        )
        self.assertEqual(res.evaluation.closed_edges_used, 0)

    def test_engine_adapter_abc(self):
        res = adapter_optimize(
            stops=self.stops,
            vehicle=self.vehicle,
            distance_matrix=self.dm,
            algorithm="abc",
            population_size=15,
            iterations=25,
            seed=42,
        )
        self.assertEqual(res["algorithm"], "ABC")
        self.assertEqual(res["route_ids"][0], 0)
        self.assertEqual(res["route_ids"][-1], 0)
        self.assertEqual(len(res["convergence_history"]), 25)

    def test_api_optimize_and_compare_include_abc(self):
        client = app.test_client()
        database.init_db()
        database.seed_sample_stops()

        opt_resp = client.post(
            "/api/optimize",
            json={"algorithm": "abc", "capacity": 80.0, "iterations": 20},
        )
        self.assertEqual(opt_resp.status_code, 200)
        opt_data = opt_resp.get_json()
        self.assertEqual(opt_data["algorithm"], "Artificial Bee Colony (ABC)")

        cmp_resp = client.post(
            "/api/compare",
            json={"capacity": 80.0, "iterations": 15},
        )
        self.assertEqual(cmp_resp.status_code, 200)
        cmp_data = cmp_resp.get_json()
        self.assertIn("abc", cmp_data)
        self.assertEqual(cmp_data["abc"]["algorithm"], "Artificial Bee Colony (ABC)")


if __name__ == "__main__":
    unittest.main()
