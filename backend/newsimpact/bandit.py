"""UCB1 multi-armed bandit for attention allocation.

The reading layer has a fixed CPU/network budget and many sources. A hand-tuned
timer spends it evenly — wasteful, since news clusters. We instead treat each
source as an arm of a bandit and let UCB1 concentrate attention where alerts are
actually landing, while its exploration term guarantees quiet sources are still
sampled (never starved). UCB1 has a provable logarithmic regret bound, so this is
principled, not a heuristic.

  score(arm) = mean_reward(arm) + c * sqrt(ln(total_pulls) / pulls(arm))
               \_____________/   \_________________________________/
                 exploitation                 exploration

Unpulled arms score +inf so every source is tried once before ranking. Rewards are
in [0, 1]: an alert-yielding poll ~1.0, a merely-relevant/novel read a small credit,
an empty poll 0.0. `select` returns the top-k eligible arms to spend budget on.
"""
from __future__ import annotations

import math
import threading


class UCB1:
    def __init__(self, c: float = 1.4) -> None:
        self.c = c
        self._pulls: dict[str, int] = {}
        self._value: dict[str, float] = {}  # running mean reward
        self._total = 0
        self._lock = threading.Lock()

    def register(self, arm: str) -> None:
        with self._lock:
            self._pulls.setdefault(arm, 0)
            self._value.setdefault(arm, 0.0)

    def score(self, arm: str) -> float:
        n = self._pulls.get(arm, 0)
        if n == 0:
            return math.inf  # explore every arm at least once
        bonus = self.c * math.sqrt(math.log(max(self._total, 1)) / n)
        return self._value[arm] + bonus

    def select(self, arms: list[str], k: int = 1) -> list[str]:
        """Top-k arms by UCB score among the given eligible arms."""
        with self._lock:
            for a in arms:
                self._pulls.setdefault(a, 0)
                self._value.setdefault(a, 0.0)
            ranked = sorted(arms, key=lambda a: self.score(a), reverse=True)
            return ranked[: max(0, k)]

    def update(self, arm: str, reward: float) -> None:
        """Record a pull of `arm` with reward in [0, 1] (clamped)."""
        reward = 0.0 if reward < 0 else 1.0 if reward > 1 else reward
        with self._lock:
            n = self._pulls.get(arm, 0) + 1
            self._pulls[arm] = n
            self._total += 1
            # incremental mean
            self._value[arm] = self._value.get(arm, 0.0) + (reward - self._value.get(arm, 0.0)) / n

    def stats(self) -> dict:
        with self._lock:
            return {
                "total_pulls": self._total,
                "arms": {
                    a: {"pulls": self._pulls[a], "mean_reward": round(self._value[a], 3),
                        "ucb": (None if self._pulls[a] == 0 else round(self.score(a), 3))}
                    for a in sorted(self._pulls, key=lambda x: -self._value.get(x, 0.0))
                },
            }
