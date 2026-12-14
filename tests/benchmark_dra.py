"""Standalone benchmark comparing ACO, GA, and Divine Religions Algorithm (DRA).

Runs entirely in memory without modifying existing backend, frontend, or
production engine files.
"""
from __future__ import annotations

import os
import random
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from algorithms.core_models import DistanceMatrix
from algorithms.engine import abc, aco, dra, ga
from algorithms.engine.abc import ABCParams
from algorithms.engine.aco import ACOParams, nearest_neighbour_order
from algorithms.engine.constraints import evaluate_route
from algorithms.engine.dra import DRAParams
from algorithms.engine.ga import GAParams
from algorithms.engine.models.stop import Priority, Stop, TimeWindow
from algorithms.engine.models.vehicle import Vehicle
from algorithms.engine.problem import RoutingProblem
from algorithms.engine_adapter import build_problem
from algorithms.sample_data import get_sample_scenario


def make_synthetic_problem(num_stops: int, seed: int = 7) -> RoutingProblem:
    """Create a synthetic CVRPTW-P problem with `num_stops` delivery stops."""
    rng = random.Random(seed)
    depot = (9.3175, 76.6174)
    priorities = [Priority.CRITICAL, Priority.HIGH, Priority.NORMAL, Priority.LOW]
    stops: list[Stop] = []

    for i in range(1, num_stops + 1):
        lat = depot[0] + rng.uniform(-0.12, 0.12)
        lng = depot[1] + rng.uniform(-0.12, 0.12)
        prio = rng.choices(priorities, weights=[1, 2, 4, 2])[0]
        tw_start = rng.uniform(0.0, 180.0)
        tw_end = tw_start + rng.uniform(90.0, 260.0)
        weight = rng.uniform(10.0, 45.0)
        stops.append(
            Stop(
                id=i,
                name=f"Stop-{i}",
                lat=round(lat, 5),
                lng=round(lng, 5),
                weight=round(weight, 1),
                time_window=TimeWindow(start=round(tw_start, 1), end=round(tw_end, 1)),
                priority=prio,
                service_time=10.0,
            )
        )

    vehicle = Vehicle(id=1, capacity=400.0)
    return RoutingProblem.from_coordinates(depot=depot, stops=stops, vehicle=vehicle)


def run_suite(label: str, problem: RoutingProblem, iterations: int = 80, pop_size: int = 30, seed: int = 42) -> None:
    print(f"\n=== {label} ({problem.num_stops} stops) ===")
    baseline_order = nearest_neighbour_order(problem)
    baseline = evaluate_route(baseline_order, problem)
    print(
        f"{'Algorithm':<26} | {'Cost':>10} | {'Dist (km)':>9} | {'Time (m)':>8} | "
        f"{'Feasible':>8} | {'Late':>4} | {'Runtime (ms)':>12}"
    )
    print("-" * 96)
    print(
        f"{'Greedy Nearest-Neighbour':<26} | {baseline.total_cost:>10.2f} | {baseline.total_distance:>9.2f} | "
        f"{baseline.total_time:>8.1f} | {str(baseline.is_feasible):>8} | {baseline.late_stops:>4} | {'0.0':>12}"
    )

    solvers = [
        (
            "ACO",
            aco.run(
                problem,
                params=ACOParams(num_ants=pop_size, iterations=iterations),
                seed=seed,
            ),
        ),
        (
            "Genetic Algorithm (GA)",
            ga.run(
                problem,
                params=GAParams(population_size=pop_size, generations=iterations),
                seed=seed,
            ),
        ),
        (
            "Divine Religions (DRA)",
            dra.run(
                problem,
                params=DRAParams(population_size=pop_size, iterations=iterations),
                seed=seed,
            ),
        ),
        (
            "Artificial Bee (ABC)",
            abc.run(
                problem,
                params=ABCParams(colony_size=pop_size, iterations=iterations),
                seed=seed,
            ),
        ),
    ]

    for name, res in solvers:
        ev = res.evaluation
        print(
            f"{name:<26} | {res.cost:>10.2f} | {ev.total_distance:>9.2f} | "
            f"{ev.total_time:>8.1f} | {str(ev.is_feasible):>8} | {ev.late_stops:>4} | "
            f"{res.elapsed_seconds * 1000:>12.2f}"
        )


def main() -> None:
    scenario = get_sample_scenario()
    dm = DistanceMatrix(scenario["stops"])
    sample_problem, _ = build_problem(scenario["stops"], scenario["vehicle"], dm)

    run_suite("1. Chengannur Sample Scenario (Open Roads)", sample_problem, iterations=80, pop_size=30)

    closed_problem = sample_problem.with_closed_edges([(0, 1), (1, 5)])
    run_suite("2. Chengannur Sample Scenario (Closed Edges 0-1, 1-5)", closed_problem, iterations=80, pop_size=30)

    problem_25 = make_synthetic_problem(25, seed=7)
    run_suite("3. Synthetic Medium Instance", problem_25, iterations=100, pop_size=30)

    problem_50 = make_synthetic_problem(50, seed=11)
    run_suite("4. Synthetic SRS Max Instance", problem_50, iterations=100, pop_size=30)


if __name__ == "__main__":
    main()
