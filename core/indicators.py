"""Technical indicator calculations and support/resistance analysis for Korean stocks."""

from typing import Any, Dict, List

import numpy as np
import pandas as pd


def _safe_float(val: Any) -> float | None:
    if val is None or pd.isna(val):
        return None
    return round(float(val), 2)


def compute_indicators(ohlcv: pd.DataFrame) -> Dict[str, Any]:
    """Compute moving averages, RSI, MACD, Bollinger Bands, Stochastic, OBV, ATR, and levels."""
    if ohlcv is None or ohlcv.empty or len(ohlcv) < 5:
        return {
            "series": [],
            "latest": {},
            "signals": [],
            "support_levels": [],
            "resistance_levels": [],
            "volume_profile": [],
        }

    df = ohlcv.copy().reset_index(drop=True)
    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    volume = df["volume"].astype(float)

    # Moving averages
    for w in (5, 20, 60, 120, 200):
        df[f"ma{w}"] = close.rolling(window=w, min_periods=1).mean()

    # Bollinger Bands (20, 2)
    bb_mid = close.rolling(window=20, min_periods=1).mean()
    bb_std = close.rolling(window=20, min_periods=1).std(ddof=0).fillna(0.0)
    df["bb_mid"] = bb_mid
    df["bb_upper"] = bb_mid + 2.0 * bb_std
    df["bb_lower"] = bb_mid - 2.0 * bb_std
    band_span = (df["bb_upper"] - df["bb_lower"]).replace(0, np.nan)
    df["bb_pct"] = ((close - df["bb_lower"]) / band_span * 100.0).fillna(50.0)
    df["bb_width"] = (band_span / bb_mid.replace(0, np.nan) * 100.0).fillna(0.0)

    # Wilder RSI(14)
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["rsi14"] = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)
    # When avg_loss is 0 and avg_gain > 0, RSI is 100
    df.loc[(avg_loss == 0) & (avg_gain > 0), "rsi14"] = 100.0

    # MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    df["macd"] = ema12 - ema26
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()
    df["macd_hist"] = df["macd"] - df["macd_signal"]

    # Stochastic Slow (14, 3, 3)
    low14 = low.rolling(window=14, min_periods=1).min()
    high14 = high.rolling(window=14, min_periods=1).max()
    fast_k = ((close - low14) / (high14 - low14).replace(0, np.nan) * 100.0).fillna(50.0)
    df["stoch_k"] = fast_k.rolling(window=3, min_periods=1).mean()
    df["stoch_d"] = df["stoch_k"].rolling(window=3, min_periods=1).mean()

    # ATR(14)
    prev_close = close.shift(1).fillna(close)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    df["atr14"] = tr.rolling(window=14, min_periods=1).mean()

    # OBV & Volume Ratio
    direction = np.sign(close.diff().fillna(0.0))
    df["obv"] = (direction * volume).cumsum()
    vol_ma20 = volume.rolling(window=20, min_periods=1).mean().replace(0, np.nan)
    df["vol_ratio"] = (volume / vol_ma20).fillna(1.0)

    # Disparity from MA20 & MA60
    df["disp20"] = ((close / df["ma20"].replace(0, np.nan) - 1.0) * 100.0).fillna(0.0)
    df["disp60"] = ((close / df["ma60"].replace(0, np.nan) - 1.0) * 100.0).fillna(0.0)

    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else last

    # Determine alignment and signals
    c_val = float(last["close"])
    ma5, ma20, ma60, ma120 = float(last["ma5"]), float(last["ma20"]), float(last["ma60"]), float(last["ma120"])
    if ma5 > ma20 > ma60:
        alignment = "정배열 (강세 추세)"
    elif ma5 < ma20 < ma60:
        alignment = "역배열 (약세 추세)"
    else:
        alignment = "혼조/수렴 구간"

    signals: List[Dict[str, str]] = []
    # Golden/Dead Cross 5/20
    if prev["ma5"] <= prev["ma20"] and last["ma5"] > last["ma20"]:
        signals.append({"type": "긍정", "name": "단기 골든크로스 (5일선 > 20일선)", "detail": "단기 추세 상승 전환 시그널이 발생했습니다."})
    elif prev["ma5"] >= prev["ma20"] and last["ma5"] < last["ma20"]:
        signals.append({"type": "주의", "name": "단기 데드크로스 (5일선 < 20일선)", "detail": "단기 추세가 약세로 전환되었습니다."})

    # Golden/Dead Cross 20/60
    if len(df) >= 60:
        if prev["ma20"] <= prev["ma60"] and last["ma20"] > last["ma60"]:
            signals.append({"type": "긍정", "name": "중기 골든크로스 (20일선 > 60일선)", "detail": "중기 추세의 본격적인 상승 전환 신호입니다."})
        elif prev["ma20"] >= prev["ma60"] and last["ma20"] < last["ma60"]:
            signals.append({"type": "주의", "name": "중기 데드크로스 (20일선 < 60일선)", "detail": "중기 추세 이탈에 유의해야 합니다."})

    # Alignment status
    if alignment.startswith("정배열"):
        signals.append({"type": "긍정", "name": "이동평균선 정배열 유지", "detail": "5일 > 20일 > 60일 이동평균선이 정배열로 매수세가 우위입니다."})
    elif alignment.startswith("역배열"):
        signals.append({"type": "주의", "name": "이동평균선 역배열 구간", "detail": "반등 시 상단 이평선 저항을 확인할 필요가 있습니다."})

    # RSI signals
    rsi_val = float(last["rsi14"])
    if rsi_val <= 30:
        signals.append({"type": "긍정", "name": f"RSI 과매도 구간 ({rsi_val:.1f})", "detail": "단기 과매도 영역으로 기술적 반등 가능성이 높습니다."})
    elif rsi_val >= 72:
        signals.append({"type": "주의", "name": f"RSI 과열 구간 ({rsi_val:.1f})", "detail": "단기 과매수 구간으로 추격 매수보다 분할 익절·눌림목 대기가 유리합니다."})
    elif 50 <= rsi_val < 70:
        signals.append({"type": "긍정", "name": f"RSI 건전한 상승 탄력 ({rsi_val:.1f})", "detail": "과열 없이 매수 모멘텀이 살아있는 구간입니다."})

    # MACD signals
    if prev["macd"] <= prev["macd_signal"] and last["macd"] > last["macd_signal"]:
        signals.append({"type": "긍정", "name": "MACD 골든크로스 발생", "detail": "MACD선이 시그널선을 상향 돌파하며 상승 모멘텀이 강화되었습니다."})
    elif prev["macd"] >= prev["macd_signal"] and last["macd"] < last["macd_signal"]:
        signals.append({"type": "주의", "name": "MACD 데드크로스 발생", "detail": "모멘텀 둔화 신호가 포착되었습니다."})
    elif last["macd_hist"] > 0 and last["macd_hist"] > prev["macd_hist"]:
        signals.append({"type": "긍정", "name": "MACD 오실레이터 확장", "detail": "상승 모멘텀이 직전 거래일 대비 확대 중입니다."})

    # Bollinger & Volume breakout
    if last["vol_ratio"] >= 1.8 and c_val > float(prev["close"]):
        signals.append({"type": "긍정", "name": f"거래량 급증 상승 ({last['vol_ratio']:.1f}배)", "detail": "20일 평균 대비 거래량이 크게 늘며 주가가 상승했습니다."})
    if last["bb_pct"] >= 95:
        signals.append({"type": "주의", "name": "볼린저밴드 상단 돌파/접근", "detail": "강한 모멘텀 또는 단기 과열 신호로 추세 지속 여부를 관찰하세요."})
    elif last["bb_pct"] <= 10:
        signals.append({"type": "긍정", "name": "볼린저밴드 하단 접근", "detail": "통계적 저평가 밴드 하단에 도달해 지지 확인 시 반등 타점이 될 수 있습니다."})

    # Support & Resistance detection
    recent_120 = df.tail(min(120, len(df)))
    recent_60 = df.tail(min(60, len(df)))
    recent_20 = df.tail(min(20, len(df)))

    raw_supports = [
        float(recent_20["low"].min()),
        float(recent_60["low"].min()),
        float(recent_120["low"].min()),
        ma20 if ma20 < c_val else None,
        ma60 if ma60 < c_val else None,
        ma120 if ma120 < c_val else None,
        float(last["bb_lower"]) if float(last["bb_lower"]) < c_val else None,
    ]
    raw_resistances = [
        float(recent_20["high"].max()),
        float(recent_60["high"].max()),
        float(recent_120["high"].max()),
        ma20 if ma20 > c_val else None,
        ma60 if ma60 > c_val else None,
        ma120 if ma120 > c_val else None,
        float(last["bb_upper"]) if float(last["bb_upper"]) > c_val else None,
    ]

    support_levels = _dedupe_price_levels([x for x in raw_supports if x and x < c_val * 0.995], c_val, descending=True)[:4]
    resistance_levels = _dedupe_price_levels([x for x in raw_resistances if x and x > c_val * 1.005], c_val, descending=False)[:4]

    # Volume Profile (10 price bins over last 120 bars)
    volume_profile = _compute_volume_profile(recent_120, bins=10)

    # OBV 20-day trend
    obv_20_ago = float(df["obv"].iloc[max(0, len(df) - 21)])
    obv_trend = "매집(상승)" if float(last["obv"]) > obv_20_ago else "분산(하락)"

    # Build chart series (last 260 trading days for crisp front-end plotting)
    chart_df = df.tail(260)
    series = []
    for _, row in chart_df.iterrows():
        series.append(
            {
                "date": row["date"],
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": float(row["volume"]),
                "ma5": _safe_float(row["ma5"]),
                "ma20": _safe_float(row["ma20"]),
                "ma60": _safe_float(row["ma60"]),
                "ma120": _safe_float(row["ma120"]),
                "bb_upper": _safe_float(row["bb_upper"]),
                "bb_lower": _safe_float(row["bb_lower"]),
                "rsi14": _safe_float(row["rsi14"]),
                "macd": _safe_float(row["macd"]),
                "macd_signal": _safe_float(row["macd_signal"]),
                "macd_hist": _safe_float(row["macd_hist"]),
            }
        )

    latest = {
        "date": str(last["date"]),
        "close": c_val,
        "ma5": _safe_float(last["ma5"]),
        "ma20": _safe_float(last["ma20"]),
        "ma60": _safe_float(last["ma60"]),
        "ma120": _safe_float(last["ma120"]),
        "ma200": _safe_float(last["ma200"]),
        "alignment": alignment,
        "bb_upper": _safe_float(last["bb_upper"]),
        "bb_mid": _safe_float(last["bb_mid"]),
        "bb_lower": _safe_float(last["bb_lower"]),
        "bb_pct": _safe_float(last["bb_pct"]),
        "bb_width": _safe_float(last["bb_width"]),
        "rsi14": _safe_float(last["rsi14"]),
        "macd": _safe_float(last["macd"]),
        "macd_signal": _safe_float(last["macd_signal"]),
        "macd_hist": _safe_float(last["macd_hist"]),
        "stoch_k": _safe_float(last["stoch_k"]),
        "stoch_d": _safe_float(last["stoch_d"]),
        "atr14": _safe_float(last["atr14"]),
        "atr_pct": _safe_float((float(last["atr14"]) / c_val * 100.0) if c_val else 0.0),
        "vol_ratio": _safe_float(last["vol_ratio"]),
        "disp20": _safe_float(last["disp20"]),
        "disp60": _safe_float(last["disp60"]),
        "obv_trend": obv_trend,
        "high_20d": _safe_float(recent_20["high"].max()),
        "low_20d": _safe_float(recent_20["low"].min()),
        "high_60d": _safe_float(recent_60["high"].max()),
        "low_60d": _safe_float(recent_60["low"].min()),
    }

    return {
        "series": series,
        "latest": latest,
        "signals": signals,
        "support_levels": support_levels,
        "resistance_levels": resistance_levels,
        "volume_profile": volume_profile,
    }


def _dedupe_price_levels(levels: List[float], current_price: float, descending: bool) -> List[int]:
    sorted_vals = sorted(levels, reverse=descending)
    deduped: List[int] = []
    for val in sorted_vals:
        rounded = int(round(val))
        if rounded <= 0:
            continue
        if all(abs(rounded - existing) / max(current_price, 1.0) >= 0.015 for existing in deduped):
            deduped.append(rounded)
    return deduped


def _compute_volume_profile(df: pd.DataFrame, bins: int = 10) -> List[Dict[str, Any]]:
    if df.empty:
        return []
    p_min = float(df["low"].min())
    p_max = float(df["high"].max())
    if p_max <= p_min:
        return []
    step = (p_max - p_min) / bins
    bucket_vols = np.zeros(bins, dtype=float)
    for _, row in df.iterrows():
        typical = (float(row["high"]) + float(row["low"]) + float(row["close"])) / 3.0
        idx = min(bins - 1, max(0, int((typical - p_min) / step)))
        bucket_vols[idx] += float(row["volume"])
    total_vol = float(bucket_vols.sum()) or 1.0
    max_vol = float(bucket_vols.max()) or 1.0
    profile = []
    for i in range(bins):
        low_p = int(round(p_min + i * step))
        high_p = int(round(p_min + (i + 1) * step))
        vol = float(bucket_vols[i])
        profile.append(
            {
                "range": f"{low_p:,}~{high_p:,}",
                "mid": int(round((low_p + high_p) / 2.0)),
                "volume_pct": round(vol / total_vol * 100.0, 1),
                "bar_pct": round(vol / max_vol * 100.0, 1),
                "is_poc": vol == max_vol,
            }
        )
    return profile
