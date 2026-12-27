"""Historical strategy backtesting engine for Korean stocks."""

from typing import Any, Callable, Dict, List

import numpy as np
import pandas as pd


def _run_rule_backtest(
    df: pd.DataFrame,
    name: str,
    description: str,
    buy_fn: Callable[[pd.DataFrame, int], bool],
    sell_fn: Callable[[pd.DataFrame, int], bool],
    fee_rate: float = 0.0015,
) -> Dict[str, Any]:
    """Simulate 100% allocation long-only strategy with realistic Korean trading fee/tax."""
    if df.empty or len(df) < 30:
        return {
            "name": name,
            "description": description,
            "return_pct": 0.0,
            "win_rate_pct": 0.0,
            "mdd_pct": 0.0,
            "trades": 0,
            "equity_curve": [],
        }

    cash = 10_000_000.0
    shares = 0.0
    entry_price = 0.0
    wins = 0
    closed_trades = 0
    equity_values: List[float] = []
    dates: List[str] = []

    for i in range(len(df)):
        price = float(df["close"].iloc[i])
        dt = str(df["date"].iloc[i])
        if i >= 20:
            if shares == 0 and buy_fn(df, i):
                shares = (cash * (1.0 - fee_rate)) / price
                entry_price = price
                cash = 0.0
            elif shares > 0 and sell_fn(df, i):
                cash = shares * price * (1.0 - fee_rate)
                closed_trades += 1
                if price > entry_price:
                    wins += 1
                shares = 0.0
        eq = cash + shares * price
        equity_values.append(eq)
        dates.append(dt)

    # Mark-to-market open position
    final_eq = equity_values[-1]
    if shares > 0:
        closed_trades += 1
        if float(df["close"].iloc[-1]) > entry_price:
            wins += 1

    ret_pct = round((final_eq / 10_000_000.0 - 1.0) * 100.0, 2)
    win_rate = round((wins / closed_trades * 100.0) if closed_trades else 0.0, 1)

    eq_arr = np.array(equity_values, dtype=float)
    peaks = np.maximum.accumulate(eq_arr)
    drawdowns = (eq_arr - peaks) / np.where(peaks == 0, 1.0, peaks) * 100.0
    mdd = round(float(drawdowns.min()), 2)

    # Downsample equity curve to max ~120 points for chart speed
    step = max(1, len(dates) // 120)
    curve = [
        {"date": dates[idx], "value": round(equity_values[idx] / 10_000_000.0 * 100.0, 2)}
        for idx in range(0, len(dates), step)
    ]
    if curve and curve[-1]["date"] != dates[-1]:
        curve.append({"date": dates[-1], "value": round(equity_values[-1] / 10_000_000.0 * 100.0, 2)})

    return {
        "name": name,
        "description": description,
        "return_pct": ret_pct,
        "win_rate_pct": win_rate,
        "mdd_pct": mdd,
        "trades": closed_trades,
        "equity_curve": curve,
    }


def run_all_backtests(ohlcv: pd.DataFrame) -> Dict[str, Any]:
    """Compare 4 technical strategies against Buy & Hold over available history (up to ~1.5Y)."""
    if ohlcv is None or ohlcv.empty or len(ohlcv) < 40:
        return {
            "period_start": "",
            "period_end": "",
            "bars": 0,
            "buy_hold_pct": 0.0,
            "buy_hold_mdd_pct": 0.0,
            "strategies": [],
            "best_strategy": None,
        }

    df = ohlcv.copy().reset_index(drop=True)
    close = df["close"].astype(float)
    df["ma5"] = close.rolling(5, min_periods=1).mean()
    df["ma20"] = close.rolling(20, min_periods=1).mean()
    df["ma60"] = close.rolling(60, min_periods=1).mean()

    bb_mid = df["ma20"]
    bb_std = close.rolling(20, min_periods=1).std(ddof=0).fillna(0.0)
    df["bb_upper"] = bb_mid + 2.0 * bb_std
    df["bb_lower"] = bb_mid - 2.0 * bb_std

    delta = close.diff()
    avg_g = delta.clip(lower=0.0).ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_l = (-delta.clip(upper=0.0)).ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_g / avg_l.replace(0, np.nan)
    df["rsi14"] = (100.0 - 100.0 / (1.0 + rs)).fillna(50.0)

    # Buy & Hold benchmark (from bar 20 onwards for fair comparison)
    bh_df = df.iloc[20:].reset_index(drop=True)
    bh_close = bh_df["close"].astype(float)
    bh_norm = (bh_close / float(bh_close.iloc[0])) * 100.0
    bh_peaks = bh_norm.cummax()
    bh_mdd = round(float(((bh_norm - bh_peaks) / bh_peaks * 100.0).min()), 2)
    bh_ret = round(float(bh_norm.iloc[-1] - 100.0), 2)

    strategies = [
        _run_rule_backtest(
            df,
            "골든크로스 (MA5/20)",
            "5일선이 20일선을 상향 돌파할 때 매수, 하향 이탈 시 매도",
            lambda d, i: d["ma5"].iloc[i - 1] <= d["ma20"].iloc[i - 1] and d["ma5"].iloc[i] > d["ma20"].iloc[i],
            lambda d, i: d["ma5"].iloc[i - 1] >= d["ma20"].iloc[i - 1] and d["ma5"].iloc[i] < d["ma20"].iloc[i],
        ),
        _run_rule_backtest(
            df,
            "RSI 과매도 반등",
            "RSI(14) 35 이하 과매도 구간 진입 후 65 이상 과열 구간 청산",
            lambda d, i: d["rsi14"].iloc[i] <= 35.0,
            lambda d, i: d["rsi14"].iloc[i] >= 65.0,
        ),
        _run_rule_backtest(
            df,
            "볼린저밴드 반전",
            "볼린저밴드 하단 이탈 후 복귀 시 매수, 상단 도달 시 익절",
            lambda d, i: d["close"].iloc[i - 1] < d["bb_lower"].iloc[i - 1] and d["close"].iloc[i] >= d["bb_lower"].iloc[i],
            lambda d, i: d["close"].iloc[i] >= d["bb_upper"].iloc[i],
        ),
        _run_rule_backtest(
            df,
            "중기 추세추종 (MA20/60)",
            "주가가 20일·60일선 위에 있는 정배열 상승 추세 구간만 보유",
            lambda d, i: d["close"].iloc[i] > d["ma20"].iloc[i] > d["ma60"].iloc[i],
            lambda d, i: d["close"].iloc[i] < d["ma20"].iloc[i],
        ),
    ]

    for strat in strategies:
        strat["excess_vs_bh"] = round(strat["return_pct"] - bh_ret, 2)

    best = max(strategies, key=lambda s: s["return_pct"]) if strategies else None

    return {
        "period_start": str(bh_df["date"].iloc[0]),
        "period_end": str(bh_df["date"].iloc[-1]),
        "bars": len(bh_df),
        "buy_hold_pct": bh_ret,
        "buy_hold_mdd_pct": bh_mdd,
        "strategies": strategies,
        "best_strategy": best["name"] if best else None,
    }
