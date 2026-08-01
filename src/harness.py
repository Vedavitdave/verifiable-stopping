"""Evaluation harness: run stopping policies over many tasks and score them.

Objective (from CaRT, Eq. 1): the discounted reward is collected only at the
step where the policy terminates:

    J = gamma^stop_t * P(correct at stop_t)

We report, per policy:
  - success rate  (accuracy)         : did the sampled answer come out correct?
  - avg stop step (cost)             : how much compute/interaction was spent?
  - discounted objective J           : the CaRT-style score balancing both
  - optimal-stop gap                 : |stop_t - discounted-optimal stop|
"""
from __future__ import annotations
import numpy as np

from .task import InfoGatheringTask
from .agent import MockAgent


def run_episode(task, agent, policy, gamma=0.98, rng=None):
    rng = rng or np.random.default_rng()
    H = task.horizon
    policy.reset()
    history = []
    ctx = {"agent": agent, "horizon": H, "gamma": gamma}

    stop_t = H
    for t in range(1, H + 1):
        signals = agent.step_signals(t)
        stop = policy.should_stop(t, signals, history, ctx)
        history.append(signals)
        if stop:
            stop_t = t
            break

    p = task.success_prob(stop_t)
    success = bool(rng.random() < p)
    discounted = (gamma ** stop_t) * p
    opt = task.optimal_stop(gamma)
    return {
        "policy": policy.name,
        "stop_t": stop_t,
        "p": p,
        "success": success,
        "discounted": discounted,
        "opt_stop": opt,
        "opt_gap": abs(stop_t - opt),
        "log": history,
    }


def evaluate(policy, n_episodes=400, gamma=0.98, seed=0, task_kwargs=None):
    task_kwargs = task_kwargs or {}
    master = np.random.default_rng(seed)
    rows = []
    for _ in range(n_episodes):
        # each episode is a fresh task instance drawn from the same distribution
        t_rng = np.random.default_rng(master.integers(1 << 31))
        a_rng = np.random.default_rng(master.integers(1 << 31))
        e_rng = np.random.default_rng(master.integers(1 << 31))
        task = InfoGatheringTask(rng=t_rng, **task_kwargs)
        agent = MockAgent(task, rng=a_rng)
        rows.append(run_episode(task, agent, policy, gamma=gamma, rng=e_rng))
    return {
        "policy": policy.name,
        "success_rate": float(np.mean([r["success"] for r in rows])),
        "avg_steps": float(np.mean([r["stop_t"] for r in rows])),
        "discounted": float(np.mean([r["discounted"] for r in rows])),
        "opt_gap": float(np.mean([r["opt_gap"] for r in rows])),
        "n": n_episodes,
    }
