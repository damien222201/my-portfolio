"""
risk_metrics.py
----------------
Core portfolio risk calculations: historical VaR, rolling volatility,
correlation matrix, and per-asset risk contribution.
"""
import numpy as np
import pandas as pd


def daily_returns(prices: pd.DataFrame) -> pd.DataFrame:
    return prices.pct_change().dropna()


def portfolio_returns(returns: pd.DataFrame, weights: np.ndarray) -> pd.Series:
    return returns @ weights


def historical_var(returns: pd.Series, confidence: float = 0.95) -> float:
    """Historical (empirical) Value at Risk at the given confidence level."""
    return np.percentile(returns, (1 - confidence) * 100)


def expected_shortfall(returns: pd.Series, confidence: float = 0.95) -> float:
    """CVaR / Expected Shortfall: average loss beyond the VaR threshold."""
    var = historical_var(returns, confidence)
    tail = returns[returns <= var]
    return tail.mean() if len(tail) else var


def rolling_volatility(returns: pd.Series, window: int = 21, periods_per_year: int = 252) -> pd.Series:
    return returns.rolling(window).std() * np.sqrt(periods_per_year)


def annualized_volatility(returns: pd.Series, periods_per_year: int = 252) -> float:
    return returns.std() * np.sqrt(periods_per_year)


def annualized_return(returns: pd.Series, periods_per_year: int = 252) -> float:
    return returns.mean() * periods_per_year


def sharpe_ratio(returns: pd.Series, risk_free: float = 0.0, periods_per_year: int = 252) -> float:
    excess = returns - risk_free / periods_per_year
    return np.sqrt(periods_per_year) * excess.mean() / excess.std()


def correlation_matrix(returns: pd.DataFrame) -> pd.DataFrame:
    return returns.corr()


def covariance_matrix(returns: pd.DataFrame, periods_per_year: int = 252) -> pd.DataFrame:
    return returns.cov() * periods_per_year


def portfolio_volatility(weights: np.ndarray, cov_matrix: pd.DataFrame) -> float:
    return float(np.sqrt(weights.T @ cov_matrix.values @ weights))


def risk_contribution(weights: np.ndarray, cov_matrix: pd.DataFrame) -> pd.Series:
    """
    Percentage contribution of each asset to total portfolio volatility
    (Euler / marginal contribution decomposition).
    """
    cov = cov_matrix.values
    port_vol = portfolio_volatility(weights, cov_matrix)
    marginal_contrib = cov @ weights / port_vol
    contrib = weights * marginal_contrib
    pct_contrib = contrib / contrib.sum()
    return pd.Series(pct_contrib, index=cov_matrix.columns)


def drawdown_series(prices: pd.Series) -> pd.Series:
    running_max = prices.cummax()
    return prices / running_max - 1
