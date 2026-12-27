"""5-Pillar multi-route Korean stock scoring and profit-maximization strategy engine."""

from typing import Any, Dict, List, Optional, Tuple


def _find_fin_row(table: Dict[str, Any], row_title: str) -> List[Dict[str, Any]]:
    for row in table.get("rows") or []:
        if row.get("title") == row_title:
            return row.get("values") or []
    return []


def _latest_actual_and_est(values: List[Dict[str, Any]]) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Return (latest_actual, prev_actual, consensus_est)."""
    actuals = [v["num"] for v in values if not v.get("is_consensus") and v.get("num") is not None]
    ests = [v["num"] for v in values if v.get("is_consensus") and v.get("num") is not None]
    latest_act = actuals[-1] if actuals else None
    prev_act = actuals[-2] if len(actuals) >= 2 else None
    next_est = ests[0] if ests else None
    return latest_act, prev_act, next_est


def _calc_growth(curr: Optional[float], prev: Optional[float]) -> Optional[float]:
    if curr is None or prev is None or prev == 0:
        return None
    if prev < 0 < curr:
        return 100.0  # 흑자전환
    return round((curr - prev) / abs(prev) * 100.0, 1)


def _consecutive_positive(vals: List[int]) -> int:
    streak = 0
    for v in reversed(vals):
        if v > 0:
            streak += 1
        else:
            break
    return streak


def analyze_stock(bundle: Dict[str, Any], tech: Dict[str, Any]) -> Dict[str, Any]:
    """Synthesize multi-route data into 5-pillar scores, catalysts, risks, and price plan."""
    quote = bundle.get("quote") or {}
    val = bundle.get("valuation") or {}
    consensus = bundle.get("consensus") or {}
    fin_a = (bundle.get("financials") or {}).get("annual") or {}
    fin_q = (bundle.get("financials") or {}).get("quarter") or {}
    inv_days = bundle.get("investor_days") or []
    news = bundle.get("news") or []
    disclosures = bundle.get("disclosures") or []
    researches = bundle.get("researches") or []
    latest_tech = tech.get("latest") or {}

    bull_factors: List[str] = []
    risk_factors: List[str] = []

    # 1. Fundamental & Valuation Pillar (25 pts)
    fund_score = 12.0
    per = val.get("per")
    cns_per = val.get("cns_per")
    sector_per = val.get("sector_per")
    pbr = val.get("pbr")
    div_yield = val.get("dividend_yield")

    rev_act, rev_prev, rev_est = _latest_actual_and_est(_find_fin_row(fin_a, "매출액"))
    op_act, op_prev, op_est = _latest_actual_and_est(_find_fin_row(fin_a, "영업이익"))
    roe_act, _, roe_est = _latest_actual_and_est(_find_fin_row(fin_a, "ROE"))
    opm_act, _, opm_est = _latest_actual_and_est(_find_fin_row(fin_a, "영업이익률"))
    debt_act, _, _ = _latest_actual_and_est(_find_fin_row(fin_a, "부채비율"))
    debt_ratio = debt_act if debt_act is not None else val.get("debt_ratio_daum")

    rev_yoy = _calc_growth(rev_est or rev_act, rev_act if rev_est else rev_prev)
    op_yoy = _calc_growth(op_est or op_act, op_act if op_est else op_prev)

    # Quarter momentum
    q_op_act, q_op_prev, _ = _latest_actual_and_est(_find_fin_row(fin_q, "영업이익"))
    q_op_qoq = _calc_growth(q_op_act, q_op_prev)

    if per is not None:
        if 0 < per <= 12:
            fund_score += 3.5
            bull_factors.append(f"PER {per:.2f}배로 이익 대비 저평가 구간입니다.")
        elif 12 < per <= 20:
            fund_score += 1.5
        elif per > 40 or per < 0:
            fund_score -= 2.5
            risk_factors.append("PER이 고평가이거나 적자 상태입니다." if per < 0 else f"PER {per:.1f}배로 밸류에이션 부담이 있습니다.")

    if per and cns_per and 0 < cns_per < per * 0.88:
        fund_score += 2.5
        bull_factors.append(f"추정 PER({cns_per:.2f}배)이 현재 PER({per:.2f}배)보다 낮아 실적 성장 기대가 큽니다.")
    if sector_per and per and 0 < per < sector_per * 0.85:
        fund_score += 1.5
        bull_factors.append(f"업종 평균 PER({sector_per:.1f}배) 대비 할인 거래되고 있습니다.")

    roe_ref = roe_est if roe_est is not None else roe_act
    if roe_ref is not None:
        if roe_ref >= 15:
            fund_score += 3.0
            bull_factors.append(f"ROE {roe_ref:.1f}%로 자본 효율성이 매우 우수합니다.")
        elif roe_ref >= 8:
            fund_score += 1.5
        elif roe_ref < 3:
            fund_score -= 2.0
            risk_factors.append(f"ROE {roe_ref:.1f}%로 수익성이 낮은 편입니다.")

    if pbr is not None:
        if 0 < pbr <= 1.2:
            fund_score += 1.5
            bull_factors.append(f"PBR {pbr:.2f}배로 자산가치 대비 안전마진이 있습니다.")
        elif pbr > 5.0:
            fund_score -= 1.0

    if op_yoy is not None:
        if op_yoy >= 20:
            fund_score += 3.0
            bull_factors.append(f"영업이익 성장률(+{op_yoy:.1f}%)이 두드러집니다.")
        elif op_yoy < -15:
            fund_score -= 2.5
            risk_factors.append(f"영업이익 역성장({op_yoy:.1f}%) 추세가 관찰됩니다.")

    if debt_ratio is not None:
        if debt_ratio <= 80:
            fund_score += 1.0
        elif debt_ratio >= 200:
            fund_score -= 2.0
            risk_factors.append(f"부채비율 {debt_ratio:.1f}%로 재무 레버리지 관리가 필요합니다.")

    if div_yield is not None and div_yield >= 3.0:
        fund_score += 1.5
        bull_factors.append(f"배당수익률 {div_yield:.2f}%로 하방 경직성과 배당 매력을 겸비했습니다.")

    fund_score = round(max(0.0, min(25.0, fund_score)), 1)

    # 2. Supply & Demand Pillar (25 pts)
    supply_score = 12.5
    recent_5 = inv_days[-5:] if len(inv_days) >= 5 else inv_days
    recent_20 = inv_days[-20:] if len(inv_days) >= 20 else inv_days
    recent_60 = inv_days[-60:] if len(inv_days) >= 60 else inv_days

    frgn_5 = sum(d.get("foreign", 0) for d in recent_5)
    inst_5 = sum(d.get("institution", 0) for d in recent_5)
    frgn_20 = sum(d.get("foreign", 0) for d in recent_20)
    inst_20 = sum(d.get("institution", 0) for d in recent_20)
    frgn_60 = sum(d.get("foreign", 0) for d in recent_60)
    inst_60 = sum(d.get("institution", 0) for d in recent_60)

    frgn_streak = _consecutive_positive([d.get("foreign", 0) for d in inv_days])
    inst_streak = _consecutive_positive([d.get("institution", 0) for d in inv_days])

    if frgn_5 > 0 and inst_5 > 0:
        supply_score += 5.5
        bull_factors.append("최근 5거래일 외국인·기관 동반 순매수(쌍끌이)가 유입되고 있습니다.")
    elif frgn_5 > 0 or inst_5 > 0:
        supply_score += 2.5
    elif frgn_5 < 0 and inst_5 < 0:
        supply_score -= 4.5
        risk_factors.append("최근 5거래일 외국인·기관 동반 순매도가 출회되고 있습니다.")

    if frgn_20 > 0 and inst_20 > 0:
        supply_score += 4.5
        bull_factors.append("최근 20거래일 중기 수급에서도 메이저(외인+기관) 매수 우위입니다.")
    elif frgn_20 + inst_20 > 0:
        supply_score += 2.0
    elif frgn_20 < 0 and inst_20 < 0:
        supply_score -= 3.5

    if frgn_streak >= 3:
        supply_score += 1.5
        bull_factors.append(f"외국인 {frgn_streak}거래일 연속 순매수 진행 중입니다.")
    if inst_streak >= 3:
        supply_score += 1.5
        bull_factors.append(f"기관 {inst_streak}거래일 연속 순매수 진행 중입니다.")

    supply_score = round(max(0.0, min(25.0, supply_score)), 1)

    # 3. Technical Trend & Momentum Pillar (25 pts)
    tech_score = 12.5
    close_price = float(quote.get("close") or latest_tech.get("close") or 0)
    alignment = latest_tech.get("alignment", "")
    rsi = latest_tech.get("rsi14")
    macd = latest_tech.get("macd")
    macd_sig = latest_tech.get("macd_signal")
    macd_hist = latest_tech.get("macd_hist")
    bb_pct = latest_tech.get("bb_pct")
    vol_ratio = latest_tech.get("vol_ratio")
    obv_trend = latest_tech.get("obv_trend", "")

    if alignment.startswith("정배열"):
        tech_score += 4.5
        bull_factors.append("이동평균선 정배열 구간으로 상승 추세가 견고합니다.")
    elif alignment.startswith("역배열"):
        tech_score -= 4.0
        risk_factors.append("이동평균선 역배열 상태로 추세 전환 확인이 필요합니다.")

    if rsi is not None:
        if 48 <= rsi <= 68:
            tech_score += 3.0
        elif rsi <= 32:
            tech_score += 2.0
            bull_factors.append(f"RSI {rsi:.1f} 과매도 영역으로 기술적 저점 반등을 노릴 수 있습니다.")
        elif rsi >= 75:
            tech_score -= 2.5
            risk_factors.append(f"RSI {rsi:.1f} 과매수 구간으로 단기 차익실현 매물 출회 가능성이 있습니다.")

    if macd is not None and macd_sig is not None:
        if macd > macd_sig and (macd_hist or 0) > 0:
            tech_score += 3.0
        elif macd < macd_sig and (macd_hist or 0) < 0:
            tech_score -= 2.5

    if obv_trend.startswith("매집"):
        tech_score += 1.5
    else:
        tech_score -= 1.0

    if vol_ratio is not None and vol_ratio >= 1.5 and (quote.get("change_rate") or 0) > 0:
        tech_score += 1.5

    tech_score = round(max(0.0, min(25.0, tech_score)), 1)

    # 4. Consensus & Upside Pillar (15 pts)
    cons_score = 7.5
    target_price = consensus.get("target_price")
    rating = consensus.get("rating")
    upside_pct = None
    if target_price and close_price > 0:
        upside_pct = round((target_price - close_price) / close_price * 100.0, 1)
        if upside_pct >= 30:
            cons_score += 4.5
            bull_factors.append(f"증권사 평균 목표가({int(target_price):,}원) 대비 +{upside_pct:.1f}% 상승여력이 있습니다.")
        elif upside_pct >= 15:
            cons_score += 3.0
            bull_factors.append(f"증권사 목표가 대비 +{upside_pct:.1f}% 상승여력이 존재합니다.")
        elif upside_pct < 0:
            cons_score -= 3.0
            risk_factors.append(f"현재가가 증권사 평균 목표가({int(target_price):,}원)를 상회하고 있습니다.")
    if rating is not None:
        if rating >= 4.0:
            cons_score += 2.0
        elif rating >= 3.5:
            cons_score += 1.0
        elif rating < 3.0:
            cons_score -= 2.0
    if len(researches) >= 3:
        cons_score += 1.0

    cons_score = round(max(0.0, min(15.0, cons_score)), 1)

    # 5. News & Disclosure Sentiment Pillar (10 pts)
    sent_score = 5.0
    pos_news = sum(1 for n in news if n.get("sentiment") == "긍정")
    neg_news = sum(1 for n in news if n.get("sentiment") == "주의")
    pos_disc = sum(1 for d in disclosures if d.get("tag") == "긍정")
    neg_disc = sum(1 for d in disclosures if d.get("tag") == "주의")

    sent_score += min(3.0, (pos_news - neg_news) * 0.7)
    sent_score += min(2.0, pos_disc * 1.0) - min(3.0, neg_disc * 1.5)
    if pos_disc > 0:
        bull_factors.append(f"최근 자사주·수주·배당 등 긍정적 공시 {pos_disc}건이 확인되었습니다.")
    if neg_disc > 0:
        risk_factors.append(f"유상증자·전환사채 등 주의가 필요한 공시 {neg_disc}건이 있어 내용을 반드시 확인하세요.")

    sent_score = round(max(0.0, min(10.0, sent_score)), 1)

    total_score = round(fund_score + supply_score + tech_score + cons_score + sent_score, 1)
    if total_score >= 82:
        grade, stance = "S", "적극 매수 유망"
        stance_color = "bull"
    elif total_score >= 70:
        grade, stance = "A", "분할 매수 유효"
        stance_color = "bull"
    elif total_score >= 56:
        grade, stance = "B", "선별적 접근 · 눌림목 매수"
        stance_color = "neutral"
    elif total_score >= 42:
        grade, stance = "C", "관망 · 추세 확인 필요"
        stance_color = "warn"
    else:
        grade, stance = "D", "리스크 관리 · 보수적 대응"
        stance_color = "bear"

    # Build actionable price strategy & risk-reward plan
    price_plan = _build_price_plan(
        close_price=close_price,
        latest_tech=latest_tech,
        supports=tech.get("support_levels") or [],
        resistances=tech.get("resistance_levels") or [],
        target_price=target_price,
        high_52w=quote.get("high_52w"),
    )

    # Deduplicate and keep top factors
    if not bull_factors:
        bull_factors.append("주요 기술적/기본적 지표에서 특이 강세 모멘텀이 아직 뚜렷하지 않습니다.")
    if not risk_factors:
        risk_factors.append("현재 데이터 기준 중대한 단기 재무·공시 경보 신호는 포착되지 않았으나 시장 전반 변동성에 유의하세요.")

    return {
        "total_score": total_score,
        "grade": grade,
        "stance": stance,
        "stance_color": stance_color,
        "pillars": [
            {"id": "fundamental", "label": "펀더멘털·밸류", "score": fund_score, "max": 25},
            {"id": "supply", "label": "외인·기관 수급", "score": supply_score, "max": 25},
            {"id": "technical", "label": "기술적 추세", "score": tech_score, "max": 25},
            {"id": "consensus", "label": "컨센서스·업사이드", "score": cons_score, "max": 15},
            {"id": "sentiment", "label": "뉴스·공시 모멘텀", "score": sent_score, "max": 10},
        ],
        "financial_highlights": {
            "rev_yoy": rev_yoy,
            "op_yoy": op_yoy,
            "q_op_qoq": q_op_qoq,
            "roe": roe_ref,
            "opm": opm_est if opm_est is not None else opm_act,
            "debt_ratio": debt_ratio,
        },
        "supply_summary": {
            "frgn_5d": frgn_5,
            "inst_5d": inst_5,
            "frgn_20d": frgn_20,
            "inst_20d": inst_20,
            "frgn_60d": frgn_60,
            "inst_60d": inst_60,
            "frgn_streak": frgn_streak,
            "inst_streak": inst_streak,
        },
        "upside_pct": upside_pct,
        "news_sentiment": {
            "positive": pos_news,
            "neutral": max(0, len(news) - pos_news - neg_news),
            "negative": neg_news,
        },
        "bull_factors": bull_factors[:6],
        "risk_factors": risk_factors[:6],
        "price_plan": price_plan,
        "strategies_by_style": _build_style_strategies(
            total_score, rsi, alignment, upside_pct, div_yield, frgn_20 + inst_20, price_plan
        ),
    }


def _build_price_plan(
    close_price: float,
    latest_tech: Dict[str, Any],
    supports: List[int],
    resistances: List[int],
    target_price: Optional[float],
    high_52w: Optional[float],
) -> Dict[str, Any]:
    if close_price <= 0:
        return {}

    atr = float(latest_tech.get("atr14") or (close_price * 0.025))
    ma20 = float(latest_tech.get("ma20") or close_price * 0.97)
    ma60 = float(latest_tech.get("ma60") or close_price * 0.93)
    bb_lower = float(latest_tech.get("bb_lower") or close_price * 0.94)

    # Entry 1: pullback to MA20 or first support or 0.5*ATR below current
    entry_1_raw = min(close_price, max(ma20, close_price - 0.5 * atr))
    if supports and supports[0] >= close_price * 0.93:
        entry_1_raw = max(entry_1_raw, float(supports[0]))
    entry_1 = int(round(entry_1_raw))

    # Entry 2: deeper pullback near MA60 / BB lower / 2nd support
    entry_2_candidates = [x for x in [ma60, bb_lower] + [float(s) for s in supports] if x < entry_1 * 0.985]
    entry_2 = int(round(max(entry_2_candidates) if entry_2_candidates else entry_1 * 0.94))

    # Breakout trigger: first resistance
    breakout = int(round(resistances[0] if resistances else close_price + 1.5 * atr))

    # Stop loss: below Entry 2 or 2*ATR below Entry 1
    stop_candidates = [entry_1 - 2.0 * atr, entry_2 * 0.965]
    stop_loss = int(round(max(close_price * 0.80, min(stop_candidates))))
    if stop_loss >= entry_1:
        stop_loss = int(round(entry_1 * 0.94))

    # Targets
    target_1_raw = max(breakout, close_price + 2.5 * atr)
    if len(resistances) >= 2:
        target_1_raw = max(target_1_raw, float(resistances[1]))
    target_1 = int(round(target_1_raw))

    target_2_candidates = [target_1 * 1.08]
    if target_price and target_price > target_1:
        target_2_candidates.append(float(target_price))
    if high_52w and high_52w > target_1:
        target_2_candidates.append(float(high_52w))
    target_2 = int(round(max(target_2_candidates)))

    risk_amt = max(1.0, entry_1 - stop_loss)
    reward_1 = max(0.0, target_1 - entry_1)
    reward_2 = max(0.0, target_2 - entry_1)

    return {
        "current": int(round(close_price)),
        "atr14": int(round(atr)),
        "entry_1": entry_1,
        "entry_2": entry_2,
        "breakout_trigger": breakout,
        "stop_loss": stop_loss,
        "stop_loss_pct": round((stop_loss - entry_1) / entry_1 * 100.0, 1),
        "target_1": target_1,
        "target_1_pct": round((target_1 - entry_1) / entry_1 * 100.0, 1),
        "target_2": target_2,
        "target_2_pct": round((target_2 - entry_1) / entry_1 * 100.0, 1),
        "risk_reward_1": round(reward_1 / risk_amt, 2),
        "risk_reward_2": round(reward_2 / risk_amt, 2),
    }


def _build_style_strategies(
    total_score: float,
    rsi: Optional[float],
    alignment: str,
    upside_pct: Optional[float],
    div_yield: Optional[float],
    net_supply_20: int,
    plan: Dict[str, Any],
) -> List[Dict[str, str]]:
    e1 = f"{plan.get('entry_1', 0):,}원"
    e2 = f"{plan.get('entry_2', 0):,}원"
    sl = f"{plan.get('stop_loss', 0):,}원"
    t1 = f"{plan.get('target_1', 0):,}원"
    t2 = f"{plan.get('target_2', 0):,}원"

    swing_fit = "적합" if (rsi is not None and 35 <= rsi <= 65) else "주의(과열/약세)"
    swing_desc = (
        f"1차 눌림목 {e1} 부근 분할 진입 후 1차 목표가 {t1} 도달 시 50% 수익 실현, "
        f"이탈 방어선 {sl} 준수 전략을 권장합니다."
    )

    trend_fit = "유리" if alignment.startswith("정배열") and net_supply_20 > 0 else "확인 필요"
    trend_desc = (
        f"20일 이동평균선 지지 및 외인·기관 수급 유입을 동반할 때 {plan.get('breakout_trigger', 0):,}원 돌파 "
        f"추격·추가 매수 후 2차 목표가 {t2}까지 추세 보유를 검토하세요."
    )

    value_fit = "매력적" if (upside_pct or 0) >= 15 or (div_yield or 0) >= 3.0 else "보통"
    value_desc = (
        f"하락 시 {e2} 지지권에서 2~3회 분할 매집해 평균 단가를 낮추고, "
        f"분기 영업이익 성장 및 목표주가 괴리 축소 시점까지 중장기 보유를 지향합니다."
    )

    return [
        {"style": "단기 스윙 (1~4주)", "fit": swing_fit, "guide": swing_desc},
        {"style": "중기 추세추종 (1~3개월)", "fit": trend_fit, "guide": trend_desc},
        {"style": "중장기 가치·분할매집 (6개월+)", "fit": value_fit, "guide": value_desc},
    ]
