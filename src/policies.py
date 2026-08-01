"""Stopping policies.

Every policy implements `should_stop(t, signals, history, ctx) -> bool`.
  t        : current step (1-based)
  signals  : dict from MockAgent.step_signals(t)
  history  : list of previous step-signal dicts
  ctx      : {"agent": agent, "horizon": H, "gamma": gamma}

These are the rivals in the research question:
  - FixedBudget / ...          : trajectory-length heuristics (naive baselines)
  - ConfidenceThreshold        : CONFIDENCE-BASED stopping
  - TrajectoryStability        : TRAJECTORY-BASED stopping (ES-CoT-style)
  - OracleValue                : upper bound (cheats with ground truth)
  - ExplicitValueStub          : the PROJECT'S contribution — an explicit
                                 continuation-value estimate. Currently a stub;
                                 P1 replaces `estimate_value` with a trained
                                 process-value model (AgentPRM promise/progress).
"""
from __future__ import annotations


class StopPolicy:
    name = "base"

    def reset(self):
        pass

    def should_stop(self, t, signals, history, ctx) -> bool:
        raise NotImplementedError


class FixedBudget(StopPolicy):
    """Always stop at step k (a fixed compute budget)."""
    def __init__(self, k):
        self.k = k
        self.name = f"fixed@{k}"

    def should_stop(self, t, signals, history, ctx):
        return t >= self.k


class ConfidenceThreshold(StopPolicy):
    """Confidence-based stopping: stop when self-reported confidence >= tau."""
    def __init__(self, tau):
        self.tau = tau
        self.name = f"confidence>={tau:.2f}"

    def should_stop(self, t, signals, history, ctx):
        return signals["confidence"] >= self.tau


class TrajectoryStability(StopPolicy):
    """Trajectory-based stopping: stop once the answer is unchanged for `window` steps."""
    def __init__(self, window=2):
        self.window = window
        self.name = f"stable@{window}"

    def should_stop(self, t, signals, history, ctx):
        answers = [h["answer"] for h in history] + [signals["answer"]]
        if len(answers) <= self.window:
            return False
        return len(set(answers[-(self.window + 1):])) == 1


class OracleValue(StopPolicy):
    """UPPER BOUND (reference only). Stop iff no future step gives a higher
    discounted success than stopping now — using the TRUE success prob.
    A deployed policy cannot do this; it marks the best achievable frontier."""
    def __init__(self, gamma=0.98):
        self.gamma = gamma
        self.name = "oracle-value"

    def should_stop(self, t, signals, history, ctx):
        ag, H, g = ctx["agent"], ctx["horizon"], self.gamma
        now = (g ** t) * ag.true_success_prob(t)
        if t >= H:
            return True
        future = max((g ** tp) * ag.true_success_prob(tp) for tp in range(t + 1, H + 1))
        return now >= future


class ExplicitValueStub(StopPolicy):
    """The project's contribution, as a placeholder.

    Stops when the estimated expected *gain* of one more step falls to/below 0.
    Right now `estimate_value` is a crude proxy computed from OBSERVED signals
    only (no ground truth). P1 replaces it with a trained process-value model
    that predicts continuation value from AgentPRM promise/progress features.
    """
    def __init__(self, gamma=0.98, threshold=0.0):
        self.gamma = gamma
        self.threshold = threshold
        self.name = "explicit-value(stub)"

    def estimate_value(self, t, signals, history):
        # Placeholder proxy for "expected value of one more step". Uses only
        # OBSERVED info: while the answer is still changing, new information is
        # arriving, so continuing has value; once it stops changing, value ~ 0.
        # This is a stand-in — P1 replaces it with a trained process-value model
        # (AgentPRM promise/progress) that predicts continuation value directly.
        answers = [h["answer"] for h in history] + [signals["answer"]]
        still_changing = len(answers) < 2 or answers[-1] != answers[-2]
        v = 0.2 if still_changing else 0.0
        signals["value_estimate"] = v            # logged into the shared schema
        return v

    def should_stop(self, t, signals, history, ctx):
        # stop once the estimated value of continuing drops to/below threshold
        return self.estimate_value(t, signals, history) <= self.threshold
