"""Artificial Bee Colony (ABC) algorithm adapted for discrete CVRPTW-P routing.

Models candidate stop permutations as food sources explored across three phases:
  1. Employed bees: local neighborhood search guided by a partner food source.
  2. Onlooker bees: fitness-proportionate selection and refinement of strong routes.
  3. Scout bees: abandonment and random regeneration of stagnant food sources.

Implements the same ``run(problem, params, seed, weights, warm_start)``
contract as ``aco.py``, ``ga.py``, and ``dra.py`` over the shared
``route_cost()`` objective.
"""
from __future__ import annotations

import random
import time
from dataclasses import dataclass

from algorithms.engine.constraints import (
    DEFAULT_WEIGHTS,
    CostWeights,
    evaluate_route,
    route_cost,
)
from algorithms.engine.problem import RoutingProblem
from algorithms.engine.result import Snapshot, SolverResult, snapshot_iterations


@dataclass(frozen=True)
class ABCParams:
    """Hyperparameters for the Artificial Bee Colony solver."""

    colony_size: int = 30  # number of food sources (employed == onlooker bees)
    iterations: int = 80
    limit: int = 15  # stagnation limit before a scout bee replaces a source

    def __post_init__(self) -> None:
        if self.colony_size < 2 or self.iterations < 1:
            raise ValueError("colony_size must be >= 2 and iterations >= 1")
        if self.limit < 1:
            raise ValueError("limit must be >= 1")


DEFAULT_PARAMS = ABCParams()


def _explore_neighbor(
    current: list[int],
    partner: list[int],
    rng: random.Random,
) -> list[int]:
    """Produce a neighboring stop permutation using discrete ABC operators."""
    n = len(current)
    if n < 2:
        return list(current)

    candidate = list(current)
    move = rng.random()

    if move < 0.40:
        # Partner-guided move: pull a random stop toward its position in partner.
        target_pos = rng.randrange(n)
        stop = partner[target_pos]
        curr_pos = candidate.index(stop)
        if curr_pos == target_pos:
            i, j = rng.sample(range(n), 2)
            candidate[i], candidate[j] = candidate[j], candidate[i]
        else:
            step = rng.randint(1, abs(target_pos - curr_pos))
            new_pos = curr_pos + step if target_pos > curr_pos else curr_pos - step
            candidate.pop(curr_pos)
            candidate.insert(new_pos, stop)
    elif move < 0.75:
        # 2-opt style segment reversal.
        i, j = sorted(rng.sample(range(n), 2))
        candidate[i : j + 1] = reversed(candidate[i : j + 1])
    else:
        # Single-stop insertion.
        i, j = rng.sample(range(n), 2)
        stop = candidate.pop(i)
        candidate.insert(j, stop)

    return candidate


def _fitness(cost: float) -> float:
    """Convert non-negative route cost into positive nectar fitness."""
    return 1.0 / (1.0 + max(0.0, cost))


def run(
    problem: RoutingProblem,
    params: ABCParams = DEFAULT_PARAMS,
    seed: int | None = None,
    weights: CostWeights = DEFAULT_WEIGHTS,
    warm_start: list[int] | None = None,
) -> SolverResult:
    """Run ABC and return the best route found plus convergence history."""
    started = time.perf_counter()
    n = problem.num_stops
    if n == 0:
        evaluation = evaluate_route([], problem, weights)
        return SolverResult([], evaluation.total_cost, evaluation)

    rng = random.Random(seed)

    def cost_of(order: list[int]) -> float:
        return route_cost(order, problem, weights)

    # 1. Initialize food sources (permutations of 0..n-1).
    sources: list[list[int]] = []
    for _ in range(params.colony_size):
        order = list(range(n))
        rng.shuffle(order)
        sources.append(order)

    if warm_start is not None:
        if sorted(warm_start) != list(range(n)):
            raise ValueError(
                "warm_start must be a permutation of the problem's stop indices"
            )
        sources[0] = list(warm_start)

    costs = [cost_of(s) for s in sources]
    trials = [0] * params.colony_size

    best_idx = min(range(params.colony_size), key=costs.__getitem__)
    best_order = list(sources[best_idx])
    best_cost = costs[best_idx]

    history: list[float] = []
    snapshot_at = snapshot_iterations(params.iterations)
    snapshots: list[Snapshot] = []

    def try_improve(source_idx: int) -> None:
        nonlocal best_order, best_cost
        partner_idx = rng.randrange(params.colony_size - 1)
        if partner_idx >= source_idx:
            partner_idx += 1

        candidate = _explore_neighbor(sources[source_idx], sources[partner_idx], rng)
        cand_cost = cost_of(candidate)
        if cand_cost < costs[source_idx]:
            sources[source_idx] = candidate
            costs[source_idx] = cand_cost
            trials[source_idx] = 0
            if cand_cost < best_cost:
                best_cost = cand_cost
                best_order = list(candidate)
        else:
            trials[source_idx] += 1

    for iteration in range(1, params.iterations + 1):
        # Employed bee phase
        for idx in range(params.colony_size):
            try_improve(idx)

        # Onlooker bee phase (fitness-proportionate selection)
        fit_weights = [_fitness(c) for c in costs]
        chosen_indices = rng.choices(
            range(params.colony_size), weights=fit_weights, k=params.colony_size
        )
        for idx in chosen_indices:
            try_improve(idx)

        # Scout bee phase: abandon the most stagnant source if past limit
        if n >= 2:
            scout_idx = max(range(params.colony_size), key=trials.__getitem__)
            if trials[scout_idx] >= params.limit:
                fresh = list(range(n))
                rng.shuffle(fresh)
                fresh_cost = cost_of(fresh)
                sources[scout_idx] = fresh
                costs[scout_idx] = fresh_cost
                trials[scout_idx] = 0
                if fresh_cost < best_cost:
                    best_cost = fresh_cost
                    best_order = list(fresh)

        history.append(best_cost)
        if iteration in snapshot_at:
            snapshots.append(Snapshot(iteration, list(best_order), best_cost))

    evaluation = evaluate_route(best_order, problem, weights)
    return SolverResult(
        order=best_order,
        cost=best_cost,
        evaluation=evaluation,
        history=history,
        iterations=params.iterations,
        elapsed_seconds=time.perf_counter() - started,
        snapshots=snapshots,
    )
