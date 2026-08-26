"""
optimization.py
-----------------
Modern Portfolio Theory: random-weight efficient frontier generation
plus a proper mean-variance optimizer (via SciPy) for the max-Sharpe
and min-volatility portfolios.
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize


def random_portfolios(mean_returns: pd.Series, cov_matrix: pd.DataFrame,
                       num_portfolios: int = 3000, risk_free: float = 0.0, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    n = len(mean_returns)
    results = np.zeros((num_portfolios, 3))
    weights_record = []

    for i in range(num_portfolios):
        w = rng.random(n)
        w /= w.sum()
        weights_record.append(w)
        port_return = float(w @ mean_returns.values)
        port_vol = float(np.sqrt(w.T @ cov_matrix.values @ w))
        sharpe = (port_return - risk_free) / port_vol if port_vol > 0 else 0
        results[i] = [port_vol, port_return, sharpe]

    df = pd.DataFrame(results, columns=["volatility", "return", "sharpe"])
    df["weights"] = weights_record
    return df


def _neg_sharpe(weights, mean_returns, cov_matrix, risk_free):
    port_return = weights @ mean_returns
    port_vol = np.sqrt(weights.T @ cov_matrix @ weights)
    return -(port_return - risk_free) / port_vol


def _portfolio_vol(weights, cov_matrix):
    return np.sqrt(weights.T @ cov_matrix @ weights)


def max_sharpe_portfolio(mean_returns: pd.Series, cov_matrix: pd.DataFrame, risk_free: float = 0.0) -> dict:
    n = len(mean_returns)
    bounds = tuple((0, 1) for _ in range(n))
    constraints = {"type": "eq", "fun": lambda w: np.sum(w) - 1}
    init = np.repeat(1 / n, n)

    result = minimize(
        _neg_sharpe, init, args=(mean_returns.values, cov_matrix.values, risk_free),
        method="SLSQP", bounds=bounds, constraints=constraints,
    )
    w = result.x
    port_return = float(w @ mean_returns.values)
    port_vol = float(np.sqrt(w.T @ cov_matrix.values @ w))
    return {
        "weights": pd.Series(w, index=mean_returns.index),
        "return": port_return,
        "volatility": port_vol,
        "sharpe": (port_return - risk_free) / port_vol,
    }


def min_volatility_portfolio(mean_returns: pd.Series, cov_matrix: pd.DataFrame) -> dict:
    n = len(mean_returns)
    bounds = tuple((0, 1) for _ in range(n))
    constraints = {"type": "eq", "fun": lambda w: np.sum(w) - 1}
    init = np.repeat(1 / n, n)

    result = minimize(
        _portfolio_vol, init, args=(cov_matrix.values,),
        method="SLSQP", bounds=bounds, constraints=constraints,
    )
    w = result.x
    port_return = float(w @ mean_returns.values)
    port_vol = float(np.sqrt(w.T @ cov_matrix.values @ w))
    return {
        "weights": pd.Series(w, index=mean_returns.index),
        "return": port_return,
        "volatility": port_vol,
    }
