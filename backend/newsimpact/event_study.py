"""Event-study engine (market model) — the 'genuine' core.

Implements DESIGN-DETAILS.md §4 with real prices from yfinance:
  R_i = alpha + beta * R_m + eps   (estimated by OLS over the estimation window)
  AR_i,t  = R_i,t - (alpha + beta * R_m,t)
  CAR[a,b] = sum AR over the event window
  t(CAR)  = CAR / (sigma_AR * sqrt(L))  ; p-value from Student-t (df = n_estim - 2)

No deep-learning deps — runs on the lightweight requirements.txt.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Optional

import numpy as np
import pandas as pd
import statsmodels.api as sm
import yfinance as yf
from scipy import stats


@dataclass
class EventStudyResult:
    ticker: str
    event_date: str
    market: str
    alpha: float
    beta: float
    sigma_ar_pct: float        # daily abnormal-return std, in %
    ar_0_pct: float            # abnormal return on the event day
    car_0_3_pct: float         # cumulative abnormal return [0, +3]
    car_m1_1_pct: float        # cumulative abnormal return [-1, +1] (literature-standard)
    realized_0_3_pct: float    # raw cumulative return over [0, +3]
    t_car: float               # t-stat for CAR[0, +3]
    p_value: float             # two-sided p for CAR[0, +3]
    n_estim: int
    direction: str             # 'down' | 'up' (sign of CAR[0,+3])

    def as_dict(self) -> dict:
        return asdict(self)


def _download_closes(tickers: list[str], start, end) -> pd.DataFrame:
    raw = yf.download(
        tickers, start=start, end=end, progress=False, auto_adjust=True
    )
    closes = raw["Close"]
    if isinstance(closes, pd.Series):  # single ticker
        closes = closes.to_frame(tickers[0])
    return closes.dropna(how="all")


def compute_car(
    rets: pd.DataFrame,
    ticker: str,
    market: str,
    event_date: str,
    est_start: int = -130,
    est_end: int = -11,
    event_end: int = 3,
) -> Optional[float]:
    """CAR[0, event_end] in % from a PRE-LOADED returns frame (for batch/cross-event use).

    Lets the cross-event study download each series once and reuse it across many events,
    instead of re-downloading per (ticker, event).
    """
    if ticker not in rets or market not in rets:
        return None
    ev = pd.Timestamp(event_date)
    idx = rets.index
    after = np.where(idx >= ev)[0]
    if len(after) == 0:
        return None
    t0 = int(after[0])
    est_lo, est_hi = t0 + est_start, t0 + est_end
    if est_lo < 0 or t0 + event_end >= len(rets):
        return None
    est = rets.iloc[est_lo : est_hi + 1]
    X = sm.add_constant(est[market])
    fit = sm.OLS(est[ticker], X).fit()
    alpha = float(fit.params.get("const", 0.0))
    beta = float(fit.params[market])

    def ar(pos: int) -> float:
        return float(rets[ticker].iloc[pos]) - (alpha + beta * float(rets[market].iloc[pos]))

    return round(sum(ar(t0 + k) for k in range(0, event_end + 1)) * 100, 4)


def run_event_study(
    ticker: str,
    event_date: str,
    market: str = "SPY",
    est_start: int = -130,
    est_end: int = -11,
    event_end: int = 3,
) -> Optional[EventStudyResult]:
    """Run a single-event market-model study. Returns None if data is insufficient."""
    ev = pd.Timestamp(event_date)
    # generous calendar buffer so we have enough *trading* days
    start = (ev - pd.Timedelta(days=abs(est_start) * 2 + 60)).date()
    end = (ev + pd.Timedelta(days=event_end * 2 + 15)).date()

    closes = _download_closes([ticker, market], start, end)
    if ticker not in closes or market not in closes:
        return None

    rets = closes[[ticker, market]].pct_change().dropna()
    idx = rets.index
    after = np.where(idx >= ev)[0]
    if len(after) == 0:
        return None
    t0 = int(after[0])  # first trading day on/after the event

    est_lo, est_hi = t0 + est_start, t0 + est_end
    if est_lo < 0 or t0 + event_end >= len(rets):
        return None

    est = rets.iloc[est_lo : est_hi + 1]
    X = sm.add_constant(est[market])
    fit = sm.OLS(est[ticker], X).fit()
    alpha = float(fit.params.get("const", 0.0))
    beta = float(fit.params[market])
    sigma_ar = float(np.sqrt(fit.mse_resid))

    def ar(pos: int) -> float:
        r_i = float(rets[ticker].iloc[pos])
        r_m = float(rets[market].iloc[pos])
        return r_i - (alpha + beta * r_m)

    ar_0 = ar(t0)
    car_0_3 = sum(ar(t0 + k) for k in range(0, event_end + 1))
    car_m1_1 = sum(ar(t0 + k) for k in range(-1, 2))
    realized_0_3 = float((1 + rets[ticker].iloc[t0 : t0 + event_end + 1]).prod() - 1)

    L = event_end + 1
    t_car = car_0_3 / (sigma_ar * np.sqrt(L)) if sigma_ar > 0 else 0.0
    n_estim = len(est)
    p_value = float(2 * (1 - stats.t.cdf(abs(t_car), df=max(n_estim - 2, 1))))

    return EventStudyResult(
        ticker=ticker,
        event_date=str(ev.date()),
        market=market,
        alpha=alpha,
        beta=beta,
        sigma_ar_pct=round(sigma_ar * 100, 4),
        ar_0_pct=round(ar_0 * 100, 4),
        car_0_3_pct=round(car_0_3 * 100, 4),
        car_m1_1_pct=round(car_m1_1 * 100, 4),
        realized_0_3_pct=round(realized_0_3 * 100, 4),
        t_car=round(float(t_car), 4),
        p_value=round(p_value, 5),
        n_estim=n_estim,
        direction="down" if car_0_3 < 0 else "up",
    )
