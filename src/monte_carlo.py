"""
monte_carlo.py
---------------
Monte Carlo simulation of portfolio value paths using a multivariate
normal model calibrated to the historical mean/covariance of returns.
"""
import numpy as np
import pandas as pd


def monte_carlo_var(returns: pd.DataFrame, weights: np.ndarray, days: int = 20,
                     simulations: int = 5000, confidence: float = 0.95, seed: int = 11) -> dict:
    """
    Simulates `simulations` possible portfolio return paths over `days`
    trading days and derives VaR / expected shortfall from the simulated
    distribution of outcomes.
    """
    rng = np.random.default_rng(seed)
    mean = returns.mean().values
    cov = returns.cov().values

    simulated_daily = rng.multivariate_normal(mean, cov, size=(simulations, days))
    port_daily = simulated_daily @ weights                      # (simulations, days)
    cum_returns = np.cumprod(1 + port_daily, axis=1) - 1         # cumulative path
    horizon_returns = cum_returns[:, -1]                         # final N-day return

    var = np.percentile(horizon_returns, (1 - confidence) * 100)
    tail = horizon_returns[horizon_returns <= var]
    es = tail.mean() if len(tail) else var

    return {
        "paths": cum_returns,             # (simulations, days) — for plotting fan chart
        "horizon_returns": horizon_returns,
        "var": var,
        "expected_shortfall": es,
        "confidence": confidence,
        "days": days,
    }
