"""Divine Religions Algorithm (DRA) adapted for discrete CVRPTW-P routing.

DRA is a metaheuristic inspired by the emergence and spread of divine
religions through leaders, missionaries, and followers. Because standard DRA
operates on continuous belief vectors, candidate stop orderings are encoded
using Random-Key representation: a vector of ``n`` real values in ``[0, 1]``
whose sorted index order defines the stop visit permutation.

Implements the same ``run(problem, params, seed, weights, warm_start)``
contract as ``aco.py`` and ``ga.py`` so it can be benchmarked fairly against the
shared ``route_cost()`` objective without touching existing engine files.
"""
from __future__ import annotations

import math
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
class DRAParams:
    """Hyperparameters for the Divine Religions Algorithm."""

    population_size: int = 30
    iterations: int = 100
    num_groups: int = 3  # distinct religious groups / schools of thought
    bpd: float = 0.5  # belief profile diffusion / missionary rate
    miracle_rate: float = 0.15  # probability of divine-miracle local perturbation
    replacement_rate: float = 0.2  # probability of follower conversion / renewal

    def __post_init__(self) -> None:
        if self.population_size < 3 or self.iterations < 1:
            raise ValueError("population_size must be >= 3 and iterations >= 1")
        if not 1 <= self.num_groups <= self.population_size:
            raise ValueError("num_groups must be between 1 and population_size")
        if not 0.0 <= self.bpd <= 1.0:
            raise ValueError("bpd must be in [0, 1]")
        if not 0.0 <= self.miracle_rate <= 1.0 or not 0.0 <= self.replacement_rate <= 1.0:
            raise ValueError("miracle_rate and replacement_rate must be in [0, 1]")


DEFAULT_PARAMS = DRAParams()


def _decode_keys(keys: list[float]) -> list[int]:
    """Convert a continuous random-key vector into a stop index permutation."""
    return sorted(range(len(keys)), key=keys.__getitem__)


def _encode_order(order: list[int]) -> list[float]:
    """Encode a stop permutation into evenly spaced random keys in [0, 1)."""
    n = len(order)
    keys = [0.0] * n
    for rank, stop_idx in enumerate(order):
        keys[stop_idx] = (rank + 0.5) / n
    return keys


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _swap_two_keys(keys: list[float], rng: random.Random) -> list[float]:
    """Discrete-friendly perturbation: swap two random-key positions."""
    if len(keys) < 2:
        return list(keys)
    out = list(keys)
    i, j = rng.sample(range(len(out)), 2)
    out[i], out[j] = out[j], out[i]
    return out


def run(
    problem: RoutingProblem,
    params: DRAParams = DEFAULT_PARAMS,
    seed: int | None = None,
    weights: CostWeights = DEFAULT_WEIGHTS,
    warm_start: list[int] | None = None,
) -> SolverResult:
    """Run DRA and return the best route found plus convergence history."""
    started = time.perf_counter()
    n = problem.num_stops
    if n == 0:
        evaluation = evaluate_route([], problem, weights)
        return SolverResult([], evaluation.total_cost, evaluation)

    rng = random.Random(seed)

    def eval_keys(keys: list[float]) -> tuple[list[int], float]:
        order = _decode_keys(keys)
        return order, route_cost(order, problem, weights)

    # 1. Initialize believers (belief vectors in [0, 1]^n)
    beliefs: list[list[float]] = [
        [rng.random() for _ in range(n)] for _ in range(params.population_size)
    ]
    if warm_start is not None:
        if sorted(warm_start) != list(range(n)):
            raise ValueError("warm_start must be a permutation of the problem's stop indices")
        beliefs[0] = _encode_order(warm_start)

    orders: list[list[int]] = []
    costs: list[float] = []
    for vec in beliefs:
        order, cost = eval_keys(vec)
        orders.append(order)
        costs.append(cost)

    best_idx = min(range(params.population_size), key=costs.__getitem__)
    best_keys = list(beliefs[best_idx])
    best_order = list(orders[best_idx])
    best_cost = costs[best_idx]

    # Assign believers into `num_groups` groups based on initial ranking
    ranked = sorted(range(params.population_size), key=costs.__getitem__)
    groups: list[list[int]] = [[] for _ in range(params.num_groups)]
    for pos, idx in enumerate(ranked):
        groups[pos % params.num_groups].append(idx)

    history: list[float] = []
    snapshot_at = snapshot_iterations(params.iterations)
    snapshots: list[Snapshot] = []

    for iteration in range(1, params.iterations + 1):
        progress = iteration / params.iterations
        # Cooling factor controls transition from global exploration to local guidance
        guidance_scale = 2.0 * (1.0 - 0.5 * progress)

        # Identify each group's leader (lowest-cost believer in the group)
        group_leaders = [
            min(g, key=costs.__getitem__) for g in groups if g
        ]

        for g_idx, members in enumerate(groups):
            if not members:
                continue
            leader_idx = min(members, key=costs.__getitem__)
            leader_keys = beliefs[leader_idx]

            for idx in members:
                current = beliefs[idx]

                if idx == leader_idx:
                    # Group leader learns from global best (prophet) + slight local search
                    candidate = [
                        _clamp01(
                            current[d]
                            + rng.random() * guidance_scale * (best_keys[d] - current[d])
                            + rng.gauss(0.0, 0.05 * (1.0 - progress) + 0.01)
                        )
                        for d in range(n)
                    ]
                    # Also try a direct key-swap neighbor for discrete routing refinement
                    swap_cand = _swap_two_keys(current, rng)
                    _, cand_cost = eval_keys(candidate)
                    swap_order, swap_cost = eval_keys(swap_cand)
                    if swap_cost < cand_cost:
                        candidate = swap_cand
                        cand_cost = swap_cost
                        cand_order = swap_order
                    else:
                        cand_order = _decode_keys(candidate)
                elif rng.random() < params.bpd:
                    # Missionary / Proselytism phase: follower blends leader & another group's leader
                    other_leader_idx = rng.choice(group_leaders)
                    other_keys = beliefs[other_leader_idx]
                    candidate = [
                        _clamp01(
                            current[d]
                            + rng.uniform(0.0, guidance_scale) * (leader_keys[d] - current[d])
                            + rng.uniform(-0.5, 0.5) * (other_keys[d] - current[d])
                        )
                        for d in range(n)
                    ]
                    cand_order, cand_cost = eval_keys(candidate)
                else:
                    # Follower guidance toward group leader and global best
                    w1 = rng.random() * guidance_scale
                    w2 = rng.random() * (1.0 + progress)
                    candidate = [
                        _clamp01(
                            current[d]
                            + w1 * (leader_keys[d] - current[d])
                            + w2 * (best_keys[d] - current[d])
                        )
                        for d in range(n)
                    ]
                    cand_order, cand_cost = eval_keys(candidate)

                # Miracle operator: discrete perturbation to escape local minima
                if rng.random() < params.miracle_rate:
                    if rng.random() < 0.5:
                        miracle_keys = _swap_two_keys(candidate, rng)
                    else:
                        # Sin/cosine-modulated jump toward/around global best
                        theta = rng.uniform(0.0, 2.0 * math.pi)
                        miracle_keys = [
                            _clamp01(
                                best_keys[d] + 0.25 * math.sin(theta) * (candidate[d] - best_keys[d])
                            )
                            for d in range(n)
                        ]
                    m_order, m_cost = eval_keys(miracle_keys)
                    if m_cost < cand_cost:
                        candidate, cand_order, cand_cost = miracle_keys, m_order, m_cost

                # Greedy acceptance + occasional conversion/replacement of weak believers
                if cand_cost < costs[idx]:
                    beliefs[idx] = candidate
                    orders[idx] = cand_order
                    costs[idx] = cand_cost
                elif rng.random() < params.replacement_rate * (1.0 - progress):
                    # Weak believer converts / resets near a random perturbation of best_keys
                    fresh = [
                        _clamp01(best_keys[d] + rng.gauss(0.0, 0.35))
                        for d in range(n)
                    ]
                    f_order, f_cost = eval_keys(fresh)
                    if f_cost < costs[idx]:
                        beliefs[idx] = fresh
                        orders[idx] = f_order
                        costs[idx] = f_cost

                if costs[idx] < best_cost:
                    best_cost = costs[idx]
                    best_keys = list(beliefs[idx])
                    best_order = list(orders[idx])

        # Re-partition followers periodically so stronger leaders attract followers
        if iteration % max(1, params.iterations // 5) == 0:
            ranked = sorted(range(params.population_size), key=costs.__getitem__)
            groups = [[] for _ in range(params.num_groups)]
            for pos, idx in enumerate(ranked):
                groups[pos % params.num_groups].append(idx)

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
