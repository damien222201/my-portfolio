"""
dashboard.py
------------
Builds the Risk Analytics Dashboard: Value at Risk (historical + Monte
Carlo), portfolio volatility, correlation matrix, efficient frontier,
and risk contribution — rendered as a self-contained interactive HTML
file (Plotly) plus a static PNG snapshot for quick previews.

Usage:
    python dashboard.py
"""
import os
import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots

from data_loader import load_prices, TICKERS
import risk_metrics as rm
from monte_carlo import monte_carlo_var
from optimization import random_portfolios, max_sharpe_portfolio, min_volatility_portfolio

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "outputs")

TEMPLATE = "plotly_dark"
COLORWAY = ["#58a6ff", "#3fb950", "#f0883e", "#f778ba", "#a371f7", "#e3b341"]


def build_dashboard(weights: np.ndarray = None, initial_value: float = 1_234_567):
    os.makedirs(OUT_DIR, exist_ok=True)

    prices = load_prices()
    prices.to_csv(os.path.join(DATA_DIR, "prices.csv"))
    returns = rm.daily_returns(prices)

    n = len(TICKERS)
    if weights is None:
        weights = np.repeat(1 / n, n)  # equal-weight portfolio by default
    weights = np.array(weights)

    port_ret = rm.portfolio_returns(returns, weights)
    mean_returns = returns.mean() * 252
    cov_matrix = rm.covariance_matrix(returns)

    # ---- core risk numbers ----
    hist_var_95 = rm.historical_var(port_ret, 0.95)
    es_95 = rm.expected_shortfall(port_ret, 0.95)
    ann_vol = rm.annualized_volatility(port_ret)
    ann_ret = rm.annualized_return(port_ret)
    sharpe = rm.sharpe_ratio(port_ret)
    corr = rm.correlation_matrix(returns)
    contrib = rm.risk_contribution(weights, cov_matrix)

    mc = monte_carlo_var(returns, weights, days=20, simulations=5000, confidence=0.95)
    rolling_vol = rm.rolling_volatility(port_ret, window=21) * 100

    frontier = random_portfolios(mean_returns, cov_matrix, num_portfolios=3000)
    max_sharpe = max_sharpe_portfolio(mean_returns, cov_matrix)
    min_vol = min_volatility_portfolio(mean_returns, cov_matrix)

    kpis = {
        "portfolio_value": round(initial_value, 2),
        "daily_var_95_pct": round(hist_var_95 * 100, 2),
        "daily_var_95_dollar": round(hist_var_95 * initial_value, 2),
        "expected_shortfall_95_pct": round(es_95 * 100, 2),
        "annualized_return_pct": round(ann_ret * 100, 2),
        "annualized_volatility_pct": round(ann_vol * 100, 2),
        "sharpe_ratio": round(sharpe, 2),
        "max_sharpe_return_pct": round(max_sharpe["return"] * 100, 2),
        "max_sharpe_volatility_pct": round(max_sharpe["volatility"] * 100, 2),
        "max_sharpe_sharpe": round(max_sharpe["sharpe"], 2),
        "min_vol_volatility_pct": round(min_vol["volatility"] * 100, 2),
    }
    with open(os.path.join(OUT_DIR, "risk_summary.json"), "w") as f:
        json.dump(kpis, f, indent=2)

    # ============ Build the figure: 3x2 grid ============
    fig = make_subplots(
        rows=3, cols=2,
        subplot_titles=(
            f"Value at Risk (95%)", "Monte Carlo Simulation (20-day, 5,000 paths)",
            "Portfolio Volatility (21-day rolling, annualized)", "Correlation Matrix",
            "Efficient Frontier", "Risk Contribution",
        ),
        specs=[
            [{"type": "histogram"}, {"type": "scatter"}],
            [{"type": "scatter"}, {"type": "heatmap"}],
            [{"type": "scatter"}, {"type": "domain"}],
        ],
        vertical_spacing=0.10,
        horizontal_spacing=0.10,
    )

    # 1. VaR histogram
    fig.add_trace(
        go.Histogram(x=port_ret * 100, nbinsx=60, marker_color=COLORWAY[0], name="Daily Return"),
        row=1, col=1,
    )
    fig.add_vline(x=hist_var_95 * 100, line_dash="dash", line_color=COLORWAY[3],
                  annotation_text=f"VaR 95%: {hist_var_95*100:.2f}%", row=1, col=1)

    # 2. Monte Carlo fan chart (sample of paths + percentile band)
    paths = mc["paths"]
    days_axis = np.arange(1, mc["days"] + 1)
    sample_idx = np.random.default_rng(1).choice(paths.shape[0], size=min(150, paths.shape[0]), replace=False)
    for idx in sample_idx:
        fig.add_trace(
            go.Scatter(x=days_axis, y=paths[idx] * 100, mode="lines",
                       line=dict(color="rgba(88,166,255,0.08)", width=1), showlegend=False),
            row=1, col=2,
        )
    p5 = np.percentile(paths, 5, axis=0) * 100
    p50 = np.percentile(paths, 50, axis=0) * 100
    p95 = np.percentile(paths, 95, axis=0) * 100
    fig.add_trace(go.Scatter(x=days_axis, y=p50, mode="lines", line=dict(color="white", width=2), name="Median"), row=1, col=2)
    fig.add_trace(go.Scatter(x=days_axis, y=p95, mode="lines", line=dict(color=COLORWAY[1], width=1, dash="dot"), name="95th pct"), row=1, col=2)
    fig.add_trace(go.Scatter(x=days_axis, y=p5, mode="lines", line=dict(color=COLORWAY[3], width=1, dash="dot"), name="5th pct"), row=1, col=2)

    # 3. Rolling portfolio volatility
    fig.add_trace(
        go.Scatter(x=rolling_vol.index, y=rolling_vol.values, mode="lines",
                   line=dict(color=COLORWAY[0], width=1.6), name="Volatility (ann.)"),
        row=2, col=1,
    )

    # 4. Correlation matrix
    fig.add_trace(
        go.Heatmap(z=corr.values, x=corr.columns, y=corr.columns,
                   colorscale="RdBu", zmid=0, zmin=-1, zmax=1,
                   text=corr.round(2).values, texttemplate="%{text}"),
        row=2, col=2,
    )

    # 5. Efficient frontier
    fig.add_trace(
        go.Scatter(x=frontier["volatility"] * 100, y=frontier["return"] * 100, mode="markers",
                   marker=dict(size=4, color=frontier["sharpe"], colorscale="Viridis", showscale=True,
                               colorbar=dict(title="Sharpe", x=0.46, len=0.28, y=0.14)),
                   name="Simulated portfolios"),
        row=3, col=1,
    )
    fig.add_trace(
        go.Scatter(x=[max_sharpe["volatility"] * 100], y=[max_sharpe["return"] * 100], mode="markers",
                   marker=dict(size=14, color="red", symbol="star"), name="Max Sharpe"),
        row=3, col=1,
    )
    fig.add_trace(
        go.Scatter(x=[min_vol["volatility"] * 100], y=[min_vol["return"] * 100], mode="markers",
                   marker=dict(size=12, color="cyan", symbol="diamond"), name="Min Volatility"),
        row=3, col=1,
    )

    # 6. Risk contribution donut
    fig.add_trace(
        go.Pie(labels=contrib.index, values=contrib.values, hole=0.55,
               marker=dict(colors=COLORWAY), textinfo="label+percent"),
        row=3, col=2,
    )

    fig.update_layout(
        template=TEMPLATE,
        height=1150, width=1150,
        title=dict(text="RISK ANALYTICS DASHBOARD", x=0.02, font=dict(size=22)),
        showlegend=True,
        legend=dict(orientation="h", y=1.02, x=0.55),
        margin=dict(t=90, l=60, r=40, b=40),
        paper_bgcolor="#0d1117",
        plot_bgcolor="#0d1117",
    )
    fig.update_xaxes(title_text="Daily Return (%)", row=1, col=1)
    fig.update_yaxes(title_text="Frequency", row=1, col=1)
    fig.update_xaxes(title_text="Trading Days", row=1, col=2)
    fig.update_yaxes(title_text="Cumulative Return (%)", row=1, col=2)
    fig.update_xaxes(title_text="Date", row=2, col=1)
    fig.update_yaxes(title_text="Volatility (%)", row=2, col=1)
    fig.update_xaxes(title_text="Volatility (%)", row=3, col=1)
    fig.update_yaxes(title_text="Expected Return (%)", row=3, col=1)

    html_path = os.path.join(OUT_DIR, "dashboard.html")
    fig.write_html(html_path, include_plotlyjs="cdn")

    png_path = os.path.join(OUT_DIR, "dashboard.png")
    try:
        fig.write_image(png_path, scale=2)
    except Exception as e:
        print(f"(skipped static PNG export: {e})")

    print(f"Dashboard written to {html_path}")
    print(json.dumps(kpis, indent=2))
    return kpis


if __name__ == "__main__":
    build_dashboard()
