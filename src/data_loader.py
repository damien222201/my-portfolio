"""
data_loader.py
---------------
Generates a correlated multi-asset price history (5 tickers) using a
factor-model GBM: each asset's returns are a mix of a shared market
factor plus idiosyncratic noise, which produces realistic correlation
structure for the risk dashboard (VaR, correlation matrix, efficient
frontier, etc.)

Swap `load_prices()` for a real data source (yfinance, a CSV export,
a database query) and every downstream module keeps working —
they all just expect a DataFrame of daily Close prices, one column
per ticker.
"""
import numpy as np
import pandas as pd

TICKERS = ["AAPL", "MSFT", "GOOG", "AMZN", "META"]

# approximate annualized drift / vol per ticker, and each ticker's
# loading on a shared market factor (creates realistic correlation)
PARAMS = {
    "AAPL": {"drift": 0.24, "vol": 0.30, "beta": 0.85},
    "MSFT": {"drift": 0.22, "vol": 0.27, "beta": 0.80},
    "GOOG": {"drift": 0.18, "vol": 0.29, "beta": 0.75},
    "AMZN": {"drift": 0.20, "vol": 0.34, "beta": 0.90},
    "META": {"drift": 0.19, "vol": 0.40, "beta": 1.05},
}

START_PRICES = {"AAPL": 43, "MSFT": 85, "GOOG": 53, "AMZN": 60, "META": 180}


def load_prices(start="2022-01-01", end="2024-12-31", seed=6) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start=start, end=end)
    n = len(dates)
    dt = 1 / 252

    market_factor = rng.normal(0, 1, n)  # shared daily shock

    prices = {}
    for ticker in TICKERS:
        p = PARAMS[ticker]
        idio = rng.normal(0, 1, n)
        shock = p["beta"] * market_factor + np.sqrt(max(1 - p["beta"] ** 2, 0.05)) * idio
        daily_ret = (p["drift"] - 0.5 * p["vol"] ** 2) * dt + p["vol"] * np.sqrt(dt) * shock
        prices[ticker] = START_PRICES[ticker] * np.exp(np.cumsum(daily_ret))

    df = pd.DataFrame(prices, index=dates).round(2)
    df.index.name = "Date"
    return df


if __name__ == "__main__":
    df = load_prices()
    df.to_csv("../data/prices.csv")
    print(f"Generated {len(df)} rows x {len(TICKERS)} tickers -> data/prices.csv")
    print(df.tail())
