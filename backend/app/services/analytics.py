"""Quantitative analytics engine: XIRR, valuation temperature, smart-money radar, DCA/rebalance planner, news sentiment."""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any

import numpy as np
from scipy.optimize import brentq

from ..catalog import NATIONAL_TEAM_ETFS, PORTFOLIO_TEMPLATES


# ----------------------------------------------------------------------
# 1. Exact XIRR calculation (inspired by xalpha)
# ----------------------------------------------------------------------
def calculate_xirr(cashflows: list[tuple[date, float]]) -> float | None:
    """Compute annualized XIRR given list of (date, cashflow) where investments are negative and terminal value positive."""
    if len(cashflows) < 2:
        return None
    has_pos = any(cf > 0 for _, cf in cashflows)
    has_neg = any(cf < 0 for _, cf in cashflows)
    if not (has_pos and has_neg):
        return None

    sorted_cf = sorted(cashflows, key=lambda x: x[0])
    d0 = sorted_cf[0][0]
    days_span = (sorted_cf[-1][0] - d0).days
    if days_span <= 0:
        return None

    years = [(d - d0).days / 365.0 for d, _ in sorted_cf]
    amounts = [cf for _, cf in sorted_cf]

    def npv(rate: float) -> float:
        return sum(a / ((1.0 + rate) ** t) for a, t in zip(amounts, years))

    try:
        # Try common bracket first, widen if needed
        for low, high in [(-0.95, 5.0), (-0.999, 20.0), (-0.9999, 100.0)]:
            f_low, f_high = npv(low), npv(high)
            if f_low * f_high <= 0:
                r = brentq(npv, low, high, maxiter=200)
                if math.isfinite(r):
                    return round(r * 100.0, 2)
    except Exception:
        return None
    return None


# ----------------------------------------------------------------------
# 2. Single-ETF quantitative diagnostics & beginner 3-lamp timing score
# ----------------------------------------------------------------------
def compute_etf_metrics(
    history: list[dict[str, Any]],
    live_quote: dict[str, Any] | None = None,
    category: str = "A股宽基",
) -> dict[str, Any]:
    """Compute valuation temperature (0-100), MA bias, drawdown, volatility, volume ratio, and beginner advice."""
    if not history:
        return {
            "latest_price": live_quote["price"] if live_quote else 0.0,
            "change_pct": live_quote["change_pct"] if live_quote else 0.0,
            "temperature": 50.0,
            "temp_zone": "数据待同步",
            "ma20_bias_pct": 0.0,
            "ma60_bias_pct": 0.0,
            "ma120_bias_pct": 0.0,
            "drawdown_1y_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "volatility_60d_pct": 0.0,
            "sharpe_1y": 0.0,
            "volume_ratio_20d": 1.0,
            "timing_score": 50,
            "signal_label": "正常观察",
            "signal_tone": "neutral",
            "beginner_advice": "暂无足够历史行情数据，请稍后刷新同步。",
        }

    closes = np.array([h["close"] for h in history if h.get("close", 0) > 0], dtype=float)
    vols = np.array([h.get("volume", 0.0) for h in history if h.get("close", 0) > 0], dtype=float)
    if len(closes) == 0:
        return compute_etf_metrics([], live_quote, category)

    latest_price = (
        float(live_quote["price"])
        if live_quote and live_quote.get("price", 0) > 0
        else float(closes[-1])
    )
    change_pct = (
        float(live_quote["change_pct"])
        if live_quote
        else float(history[-1].get("change_pct", 0.0))
    )

    # Moving averages
    ma20 = float(np.mean(closes[-20:])) if len(closes) >= 20 else float(np.mean(closes))
    ma60 = float(np.mean(closes[-60:])) if len(closes) >= 60 else float(np.mean(closes))
    ma120 = float(np.mean(closes[-120:])) if len(closes) >= 120 else float(np.mean(closes))

    ma20_bias = ((latest_price - ma20) / ma20 * 100.0) if ma20 > 0 else 0.0
    ma60_bias = ((latest_price - ma60) / ma60 * 100.0) if ma60 > 0 else 0.0
    ma120_bias = ((latest_price - ma120) / ma120 * 100.0) if ma120 > 0 else 0.0

    # 1Y drawdown from high & historical max drawdown
    window_1y = closes[-250:] if len(closes) >= 250 else closes
    high_1y = float(np.max(window_1y))
    drawdown_1y = ((latest_price - high_1y) / high_1y * 100.0) if high_1y > 0 else 0.0

    cum_max = np.maximum.accumulate(window_1y)
    dd_series = (window_1y - cum_max) / np.where(cum_max > 0, cum_max, 1.0)
    max_drawdown = float(np.min(dd_series) * 100.0)

    # 60d annualized volatility & 1Y Sharpe (rf = 2.0%)
    if len(closes) >= 20:
        rets = np.diff(closes) / closes[:-1]
        recent_rets = rets[-60:] if len(rets) >= 60 else rets
        vol_60d = float(np.std(recent_rets) * math.sqrt(252) * 100.0)
        rets_1y = rets[-250:] if len(rets) >= 250 else rets
        ann_ret = float(np.mean(rets_1y) * 252)
        ann_vol = float(np.std(rets_1y) * math.sqrt(252))
        sharpe_1y = ((ann_ret - 0.02) / ann_vol) if ann_vol > 1e-6 else 0.0
    else:
        vol_60d = 0.0
        sharpe_1y = 0.0

    # 20d volume ratio (handles live intraday vs daily history)
    avg_vol_20 = float(np.mean(vols[-21:-1])) if len(vols) >= 22 else float(np.mean(vols))
    latest_vol = float(live_quote["volume"]) if live_quote and live_quote.get("volume", 0) > 0 else float(vols[-1])
    vol_ratio = (latest_vol / avg_vol_20) if avg_vol_20 > 0 else 1.0

    # Valuation / position temperature (0-100):
    # Combines historical price percentile (65%) + normalized MA120 deviation (35%)
    pct_rank = float(np.mean(closes <= latest_price) * 100.0)
    bias_score = float(np.clip(50.0 + ma120_bias * 2.2, 0.0, 100.0))
    temperature = round(float(np.clip(pct_rank * 0.65 + bias_score * 0.35, 2.0, 98.0)), 1)

    if temperature < 25:
        temp_zone = "黄金坑·极低估"
    elif temperature < 42:
        temp_zone = "便宜区·低估"
    elif temperature < 65:
        temp_zone = "合理区间"
    elif temperature < 80:
        temp_zone = "偏热区·谨慎"
    else:
        temp_zone = "过热区·防回撤"

    # Beginner timing score (higher = better buying window for long-term DCA)
    # Rewards lower temperature, healthy pullback from high, and institutional volume on dips
    timing = 100.0 - temperature
    if drawdown_1y <= -12.0:
        timing += 8.0
    elif drawdown_1y <= -6.0:
        timing += 4.0
    if vol_ratio >= 1.6 and change_pct <= 0.2:
        timing += 6.0  # dip with heavy volume absorption
    if category == "固收债基":
        # Bonds are ballast; keep timing steady unless extreme spike
        timing = float(np.clip(58.0 - (temperature - 50.0) * 0.35, 35.0, 75.0))
    timing_score = int(round(float(np.clip(timing, 5.0, 96.0))))

    if timing_score >= 72:
        signal_label = "黄金坑·可加倍定投"
        signal_tone = "opportunity"
        advice = f"当前温度 {temperature}° 处于低位，距年内高点回撤 {abs(drawdown_1y):.1f}%，适合按计划加大定投摊薄成本。"
    elif timing_score >= 56:
        signal_label = "偏低·优先配置"
        signal_tone = "good"
        advice = f"当前温度 {temperature}° 性价比不错，可保持正常或略高于基准的定投节奏。"
    elif timing_score >= 40:
        signal_label = "合理·按计划定投"
        signal_tone = "neutral"
        advice = f"当前温度 {temperature}° 位于中性区间，不追高不恐慌，按既定日期稳步定投即可。"
    elif timing_score >= 25:
        signal_label = "偏热·减少加仓"
        signal_tone = "caution"
        advice = f"当前温度 {temperature}° 偏高（高于半年线 {ma120_bias:+.1f}%），建议减半定投，切忌一次性重仓追高。"
    else:
        signal_label = "过热·准备分批止盈"
        signal_tone = "risk"
        advice = f"当前温度 {temperature}° 进入过热区，建议暂停加仓；若持仓盈利已达目标线，可分 2-3 批锁定利润。"

    return {
        "latest_price": round(latest_price, 4),
        "change_pct": round(change_pct, 2),
        "temperature": temperature,
        "temp_zone": temp_zone,
        "ma20_bias_pct": round(ma20_bias, 2),
        "ma60_bias_pct": round(ma60_bias, 2),
        "ma120_bias_pct": round(ma120_bias, 2),
        "drawdown_1y_pct": round(drawdown_1y, 2),
        "max_drawdown_pct": round(max_drawdown, 2),
        "volatility_60d_pct": round(vol_60d, 2),
        "sharpe_1y": round(sharpe_1y, 2),
        "volume_ratio_20d": round(vol_ratio, 2),
        "timing_score": timing_score,
        "signal_label": signal_label,
        "signal_tone": signal_tone,
        "beginner_advice": advice,
    }


# ----------------------------------------------------------------------
# 3. National Team / Institutional Smart-Money Radar
# ----------------------------------------------------------------------
def compute_smart_money_radar(
    etf_quotes: dict[str, dict[str, Any]],
    etf_histories: dict[str, list[dict[str, Any]]],
    market_flow: list[dict[str, Any]],
) -> dict[str, Any]:
    """Detect institutional/national-team accumulation signals across core broad-market ETFs."""
    items: list[dict[str, Any]] = []
    surge_count = 0
    dip_buy_count = 0
    total_turnover_yi = 0.0
    total_avg_turnover_yi = 0.0

    for spec in NATIONAL_TEAM_ETFS:
        code = spec["etf_code"]
        sym = f"{spec['etf_market']}{code}"
        quote = etf_quotes.get(sym)
        hist = etf_histories.get(code, [])

        # Historical 20-day avg turnover (in 亿元) & volume
        hist_turnovers = [h.get("turnover", 0.0) / 1e8 for h in hist[-21:-1] if h.get("turnover", 0) > 0]
        avg_to_20 = float(np.mean(hist_turnovers)) if hist_turnovers else 0.0

        latest_to = quote["turnover_yi"] if quote and quote.get("turnover_yi", 0) > 0 else (
            hist[-1]["turnover"] / 1e8 if hist else 0.0
        )
        latest_pct = quote["change_pct"] if quote else (hist[-1].get("change_pct", 0.0) if hist else 0.0)
        latest_price = quote["price"] if quote else (hist[-1].get("close", 0.0) if hist else 0.0)

        vol_ratio = round(latest_to / avg_to_20, 2) if avg_to_20 > 0 else 1.0
        total_turnover_yi += latest_to
        total_avg_turnover_yi += avg_to_20

        # Count recent 5 trading days with elevated volume (>1.35x 20d avg)
        recent_surge_days = 0
        if len(hist) >= 25 and avg_to_20 > 0:
            for h in hist[-5:]:
                if (h.get("turnover", 0.0) / 1e8) >= avg_to_20 * 1.35:
                    recent_surge_days += 1

        # Classify single broad ETF signal
        if vol_ratio >= 1.8 and latest_pct <= 0.3:
            status = "疑似护盘放量吸筹"
            tone = "opportunity"
            surge_count += 1
            dip_buy_count += 1
        elif vol_ratio >= 1.5 and latest_pct > 0.3:
            status = "大资金放量推升"
            tone = "good"
            surge_count += 1
        elif recent_surge_days >= 3:
            status = "近5日持续放量承接"
            tone = "good"
            surge_count += 1
        elif vol_ratio < 0.7:
            status = "缩量观望"
            tone = "neutral"
        else:
            status = "交投平稳"
            tone = "neutral"

        metrics = compute_etf_metrics(hist, quote, "A股宽基")
        items.append(
            {
                "etf_code": code,
                "symbol": sym,
                "name": spec["name"],
                "role": spec["role"],
                "price": round(latest_price, 4),
                "change_pct": round(latest_pct, 2),
                "turnover_yi": round(latest_to, 2),
                "avg_turnover_20d_yi": round(avg_to_20, 2),
                "volume_ratio": vol_ratio,
                "recent_5d_surge_days": recent_surge_days,
                "temperature": metrics["temperature"],
                "status": status,
                "tone": tone,
            }
        )

    # Market super-large order net flow (last 5 days)
    recent_5_flow = market_flow[-5:] if market_flow else []
    super_5d_yi = round(sum(f.get("super_net_yi", 0.0) for f in recent_5_flow), 2)
    main_5d_yi = round(sum(f.get("main_net_yi", 0.0) for f in recent_5_flow), 2)
    latest_flow = market_flow[-1] if market_flow else {}

    basket_ratio = round(total_turnover_yi / total_avg_turnover_yi, 2) if total_avg_turnover_yi > 0 else 1.0
    avg_temp = round(float(np.mean([it["temperature"] for it in items])), 1) if items else 50.0

    # Composite institutional entry score (0-100)
    score = 45.0
    score += min(25.0, max(-10.0, (basket_ratio - 1.0) * 28.0))
    score += dip_buy_count * 7.0
    score += min(12.0, max(-12.0, super_5d_yi / 40.0))
    if avg_temp < 45:
        score += 10.0
    elif avg_temp > 75:
        score -= 10.0
    radar_score = int(round(float(np.clip(score, 5.0, 98.0))))

    if dip_buy_count >= 2 or (basket_ratio >= 1.7 and avg_temp < 55):
        verdict = "强信号：疑似国家队/大资金低位护盘入场"
        verdict_tone = "opportunity"
        explanation = (
            f"核心宽基 ETF 总成交额达 {total_turnover_yi:.1f} 亿元（20日均值的 {basket_ratio:.2f} 倍），"
            f"其中 {dip_buy_count} 只出现下跌放量承接特征，大盘温度 {avg_temp}°，是小白分批跟随布局的高胜率窗口。"
        )
    elif surge_count >= 2 or super_5d_yi > 80:
        verdict = "偏积极：大资金活跃承接中"
        verdict_tone = "good"
        explanation = (
            f"宽基 ETF 整体量能比 {basket_ratio:.2f}x，近 5 日全市场超大单累计净流入 {super_5d_yi:+.1f} 亿元，"
            f"机构资金态度偏积极，可坚持按定投计划执行。"
        )
    elif super_5d_yi < -150 and basket_ratio < 0.9:
        verdict = "偏谨慎：主力资金缩量流出"
        verdict_tone = "caution"
        explanation = (
            f"近 5 日超大单累计净流出 {abs(super_5d_yi):.1f} 亿元且宽基量能偏弱（{basket_ratio:.2f}x），"
            f"短期缺乏大资金护盘脉冲，切勿急躁一把梭哈，保持小额定投等待放量信号。"
        )
    else:
        verdict = "平稳期：暂无极端护盘或出逃信号"
        verdict_tone = "neutral"
        explanation = (
            f"六大核心宽基 ETF 合计成交 {total_turnover_yi:.1f} 亿元（20日均值的 {basket_ratio:.2f} 倍），"
            f"市场处于常态博弈阶段，按既定估值定投纪律推进即可。"
        )

    return {
        "radar_score": radar_score,
        "verdict": verdict,
        "verdict_tone": verdict_tone,
        "explanation": explanation,
        "basket_turnover_yi": round(total_turnover_yi, 2),
        "basket_avg_turnover_yi": round(total_avg_turnover_yi, 2),
        "basket_volume_ratio": basket_ratio,
        "avg_broad_temperature": avg_temp,
        "super_5d_net_yi": super_5d_yi,
        "main_5d_net_yi": main_5d_yi,
        "latest_flow_date": latest_flow.get("date", ""),
        "methodology_note": "注：官方汇金持仓仅在季报披露，本雷达以「6大核心宽基ETF异常放量 + 下跌承接 + 全市场超大单净流向」作为高置信度实时代理指标。",
        "broad_etfs": items,
        "market_flow_history": market_flow[-15:],
    }


# ----------------------------------------------------------------------
# 4. Smart DCA & Rebalancing Action Plan Engine
# ----------------------------------------------------------------------
def generate_dca_action_plan(
    enriched_holdings: list[dict[str, Any]],
    plan_config: dict[str, Any],
) -> dict[str, Any]:
    """Generate concrete RMB allocation for next Alipay DCA cycle based on target weights + valuation temperature."""
    budget = float(plan_config.get("dca_budget", 3000.0))
    boost_low = float(plan_config.get("valuation_boost_low", 1.4))
    cut_high = float(plan_config.get("valuation_cut_high", 0.4))
    rebalance_tol = float(plan_config.get("rebalance_threshold_pct", 5.0))
    default_stop_profit = float(plan_config.get("stop_profit_pct", 25.0))

    if not enriched_holdings:
        return {
            "budget": budget,
            "total_allocated": 0.0,
            "reserve_cash": budget,
            "items": [],
            "summary": "尚未添加持仓，请先录入你的支付宝场外 ETF。",
        }

    total_value = sum(max(0.0, float(h.get("current_amount", 0.0))) for h in enriched_holdings)
    target_sum = sum(max(0.0, float(h.get("target_weight", 0.0))) for h in enriched_holdings)

    raw_scores: list[tuple[dict[str, Any], float, str, str, float, float]] = []
    for h in enriched_holdings:
        curr_amt = max(0.0, float(h.get("current_amount", 0.0)))
        curr_weight = (curr_amt / total_value * 100.0) if total_value > 0 else 0.0
        target_w = (
            float(h.get("target_weight", 0.0)) / target_sum * 100.0
            if target_sum > 0
            else 100.0 / len(enriched_holdings)
        )
        drift = curr_weight - target_w  # positive = overweight, negative = underweight
        temp = float(h.get("metrics", {}).get("temperature", 50.0))
        profit_pct = float(h.get("profit_pct", 0.0))
        stop_profit = float(h.get("stop_profit_pct", default_stop_profit))

        # Valuation multiplier
        if temp < 30:
            val_mult = boost_low
        elif temp < 45:
            val_mult = 1.0 + (boost_low - 1.0) * 0.5
        elif temp < 68:
            val_mult = 1.0
        elif temp < 80:
            val_mult = cut_high
        else:
            val_mult = 0.0

        # Rebalance gap multiplier (buy more of underweight assets, pause heavily overweight ones)
        if drift < -rebalance_tol:
            drift_mult = 1.35
        elif drift < -1.5:
            drift_mult = 1.15
        elif drift > rebalance_tol:
            drift_mult = 0.25
        elif drift > 2.0:
            drift_mult = 0.7
        else:
            drift_mult = 1.0

        # Stop-profit / overheating brake
        if profit_pct >= stop_profit and temp >= 72:
            weight_score = 0.0
            action = "触发分批止盈"
            reason = f"累计盈利 {profit_pct:+.1f}% 已达止盈线且温度 {temp}° 偏高，建议在支付宝分批赎回 20%-30% 落袋为安（注意避开持有<7天份额）。"
        elif val_mult == 0.0:
            weight_score = 0.0
            action = "过热暂缓定投"
            reason = f"当前温度 {temp}° 进入过热区，本期暂停买入，将预算留给更便宜的资产。"
        elif drift > rebalance_tol * 1.4:
            weight_score = 0.0
            action = "超配暂缓买入"
            reason = f"当前占比 {curr_weight:.1f}% 已超目标 {target_w:.1f}%，本期暂不追加，靠增量资金自然再平衡。"
        else:
            weight_score = max(0.0, target_w * val_mult * drift_mult)
            if val_mult > 1.1 and drift < 0:
                action = "加倍定投"
                reason = f"低估（{temp}°）且欠配 {abs(drift):.1f}%，高性价比布局窗口，建议超额配置。"
            elif val_mult > 1.1:
                action = "低估多投"
                reason = f"估值温度 {temp}° 位于便宜区，按估值加权适度多买。"
            elif val_mult < 0.8 or drift > 2.0:
                action = "减量定投"
                reason = f"当前偏热（{temp}°）或略微超配，收缩本期买入额控制成本。"
            else:
                action = "正常定投"
                reason = f"温度 {temp}° 合理、仓位贴近目标，按纪律稳步定投。"

        raw_scores.append((h, weight_score, action, reason, round(curr_weight, 1), round(target_w, 1)))

    score_sum = sum(s[1] for s in raw_scores)
    # If all assets are overheated, keep budget as reserve cash (dry powder)
    investable_ratio = 1.0
    avg_temp_all = float(np.mean([h.get("metrics", {}).get("temperature", 50.0) for h in enriched_holdings]))
    if avg_temp_all >= 78:
        investable_ratio = 0.4
    elif avg_temp_all >= 70:
        investable_ratio = 0.7

    allocatable_budget = round(budget * investable_ratio, 2)
    items: list[dict[str, Any]] = []
    allocated_total = 0.0

    for h, sc, action, reason, curr_w, target_w in raw_scores:
        if score_sum > 0 and sc > 0:
            amt = round((sc / score_sum) * allocatable_budget / 10.0) * 10.0  # round to clean ¥10
        else:
            amt = 0.0
        allocated_total += amt
        items.append(
            {
                "fund_code": h["fund_code"],
                "fund_name": h["fund_name"],
                "category": h["category"],
                "current_weight_pct": curr_w,
                "target_weight_pct": target_w,
                "drift_pct": round(curr_w - target_w, 1),
                "temperature": h.get("metrics", {}).get("temperature", 50.0),
                "suggested_amount": round(amt, 2),
                "action": action,
                "reason": reason,
            }
        )

    reserve_cash = round(max(0.0, budget - allocated_total), 2)
    summary = (
        f"本期预算 ¥{budget:,.0f}：建议在支付宝执行买入 ¥{allocated_total:,.0f}"
        + (f"，保留 ¥{reserve_cash:,.0f} 现金等待低估机会。" if reserve_cash >= 10 else "，全部按低估优先原则分配完毕。")
    )
    return {
        "budget": budget,
        "total_allocated": round(allocated_total, 2),
        "reserve_cash": reserve_cash,
        "items": sorted(items, key=lambda x: x["suggested_amount"], reverse=True),
        "summary": summary,
    }


# ----------------------------------------------------------------------
# 5. Correlation matrix & risk-parity suggestion
# ----------------------------------------------------------------------
def compute_correlation_and_risk_parity(
    holdings: list[dict[str, Any]],
    etf_histories: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Compute pairwise return correlation matrix and inverse-volatility risk-parity reference weights."""
    series_map: dict[str, dict[str, float]] = {}
    labels: list[dict[str, str]] = []

    for h in holdings:
        hist = etf_histories.get(h["etf_code"], [])
        if len(hist) < 25:
            continue
        date_close = {row["date"]: row["close"] for row in hist[-180:] if row.get("close", 0) > 0}
        if len(date_close) >= 25:
            series_map[h["fund_code"]] = date_close
            labels.append({"fund_code": h["fund_code"], "name": h["fund_name"], "category": h["category"]})

    if len(labels) < 2:
        return {"labels": labels, "matrix": [], "risk_parity_weights": {}, "high_overlap_warnings": []}

    common_dates = sorted(set.intersection(*(set(m.keys()) for m in series_map.values())))
    if len(common_dates) < 20:
        return {"labels": labels, "matrix": [], "risk_parity_weights": {}, "high_overlap_warnings": []}

    ret_matrix = []
    for lb in labels:
        prices = np.array([series_map[lb["fund_code"]][d] for d in common_dates], dtype=float)
        rets = np.diff(prices) / prices[:-1]
        ret_matrix.append(rets)

    mat = np.array(ret_matrix)
    corr = np.corrcoef(mat)
    corr = np.nan_to_num(corr, nan=0.0)

    # Inverse-volatility risk parity weights
    vols = np.std(mat, axis=1)
    inv_vol = np.where(vols > 1e-6, 1.0 / vols, 0.0)
    inv_sum = float(np.sum(inv_vol))
    rp_weights = {
        labels[i]["fund_code"]: round(float(inv_vol[i] / inv_sum * 100.0), 1) if inv_sum > 0 else 0.0
        for i in range(len(labels))
    }

    warnings: list[str] = []
    n = len(labels)
    for i in range(n):
        for j in range(i + 1, n):
            c_val = float(corr[i, j])
            if c_val >= 0.85:
                warnings.append(
                    f"「{labels[i]['name']}」与「{labels[j]['name']}」近半年走势高度同频（相关性 {c_val:.2f}），分散风险效果有限。"
                )

    return {
        "labels": labels,
        "matrix": [[round(float(corr[i, j]), 2) for j in range(n)] for i in range(n)],
        "risk_parity_weights": rp_weights,
        "high_overlap_warnings": warnings[:5],
    }


# ----------------------------------------------------------------------
# 6. Financial News Bullish/Bearish Sentiment & Category Matcher
# ----------------------------------------------------------------------
BULLISH_KEYWORDS = [
    "降息", "降准", "增持", "回购", "汇金", "入市", "利好", "超预期", "大涨", "净流入",
    "分红", "高股息", "提振", "宽松", "支持", "突破", "创新高", "复苏", "扩内需", "稳增长",
    "净申购", "上调", "走强", "买盘", "刺激", "减税", "降费", "业绩预增", "盈利增长",
]

BEARISH_KEYWORDS = [
    "加息", "减持", "利空", "不及预期", "大跌", "净流出", "违约", "暴跌", "通胀反弹", "制裁",
    "关税", "限制", "监管处罚", "立案", "下滑", "亏损", "下调", "走弱", "地缘冲突", "避险升温",
    "衰退", "紧缩", "流动性收紧", "承压", "抛售", "退市", "业绩预减",
]

CATEGORY_KEYWORDS = {
    "A股宽基": ["A股", "沪深300", "上证", "深证", "创业板", "科创", "汇金", "证监会", "央行", "降准", "宽基", "国资", "中证"],
    "红利稳健": ["红利", "高股息", "分红", "央企", "国企", "电力", "煤炭", "银行", "公用事业"],
    "海外QDII": ["美联储", "纳斯达克", "纳指", "标普", "美股", "英伟达", "苹果", "微软", "港股", "恒生", "恒科", "腾讯", "阿里", "非农", "CPI"],
    "行业主题": ["芯片", "半导体", "人工智能", "AI", "算力", "医药", "创新药", "白酒", "消费", "新能源", "汽车", "机器人", "军工"],
    "黄金商品": ["黄金", "金价", "COMEX", "贵金属", "避险", "美联储", "美元", "地缘", "央行购金"],
    "固收债基": ["国债", "债市", "债券", "收益率", "利率", "LPR", "MLF", "降息", "降准", "央行", "逆回购"],
}


def classify_news_items(
    raw_items: list[dict[str, Any]],
    user_categories: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Tag financial news with bullish/bearish/neutral sentiment and matched ETF categories."""
    enriched: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items):
        text = f"{item.get('title', '')} {item.get('content', '')}"
        bull_hits = [kw for kw in BULLISH_KEYWORDS if kw in text]
        bear_hits = [kw for kw in BEARISH_KEYWORDS if kw in text]

        score = len(bull_hits) - len(bear_hits)
        if score > 0:
            sentiment = "bullish"
            sentiment_label = "利好"
        elif score < 0:
            sentiment = "bearish"
            sentiment_label = "利空"
        else:
            sentiment = "neutral"
            sentiment_label = "中性"

        matched_cats = [
            cat for cat, kws in CATEGORY_KEYWORDS.items() if any(kw in text for kw in kws)
        ]
        if not matched_cats:
            matched_cats = ["宏观综合"]

        relates_to_portfolio = bool(
            user_categories and any(c in user_categories for c in matched_cats)
        )

        enriched.append(
            {
                "id": f"news-{idx}-{abs(hash(item.get('title', ''))) % 100000}",
                "title": item.get("title", ""),
                "content": item.get("content", ""),
                "published_at": item.get("published_at", ""),
                "source": item.get("source", "财经快讯"),
                "url": item.get("url", ""),
                "sentiment": sentiment,
                "sentiment_label": sentiment_label,
                "sentiment_score": score,
                "hit_keywords": (bull_hits if score >= 0 else bear_hits)[:4],
                "categories": matched_cats[:3],
                "relates_to_portfolio": relates_to_portfolio,
            }
        )
    return enriched


# ----------------------------------------------------------------------
# 7. Alipay 15:00 cutoff / 14:30 decision window helper
# ----------------------------------------------------------------------
def get_alipay_trading_window(now: datetime | None = None) -> dict[str, Any]:
    """Compute Alipay off-market ETF daily 15:00 cutoff status and 14:30 decision window reminder."""
    dt = now or datetime.now()
    weekday = dt.weekday()  # 0=Mon .. 6=Sun
    is_weekend = weekday >= 5
    minutes_now = dt.hour * 60 + dt.minute
    cutoff_min = 15 * 60  # 15:00
    window_start = 14 * 60 + 30  # 14:30
    market_open = 9 * 60 + 30

    if is_weekend:
        return {
            "phase": "weekend",
            "title": "周末休市 · 适合复盘与制定定投计划",
            "countdown_text": "下周一 15:00 前下单按周一净值确认",
            "is_decision_window": False,
            "is_trading_hours": False,
        }
    if minutes_now < market_open:
        rem = cutoff_min - minutes_now
        return {
            "phase": "pre_market",
            "title": "盘前准备 · 09:30 开盘实时盯盘",
            "countdown_text": f"距今日支付宝 15:00 截止还有 {rem // 60} 小时 {rem % 60} 分钟",
            "is_decision_window": False,
            "is_trading_hours": False,
        }
    if window_start <= minutes_now < cutoff_min:
        rem = cutoff_min - minutes_now
        return {
            "phase": "decision_window",
            "title": "14:30 尾盘黄金决策窗口已开启",
            "countdown_text": f"距今日支付宝 15:00 净值截止仅剩 {rem} 分钟",
            "is_decision_window": True,
            "is_trading_hours": True,
        }
    if market_open <= minutes_now < window_start:
        rem_win = window_start - minutes_now
        return {
            "phase": "intraday",
            "title": "盘中交易中 · 建议 14:30 后再做加减仓决策",
            "countdown_text": f"距 14:30 尾盘决策窗口还有 {rem_win // 60} 小时 {rem_win % 60} 分钟",
            "is_decision_window": False,
            "is_trading_hours": True,
        }
    return {
        "phase": "after_hours",
        "title": "已过 15:00 截止 · 当前下单将按下一交易日净值确认",
        "countdown_text": "今晚 20:00 后支付宝将陆续更新今日官方净值",
        "is_decision_window": False,
        "is_trading_hours": False,
    }


def apply_template_weights_to_holdings(
    holdings: list[dict[str, Any]], template_key: str
) -> dict[str, float]:
    """Distribute a preset template's category weights across the user's current holdings."""
    tpl = PORTFOLIO_TEMPLATES.get(template_key)
    if not tpl or not holdings:
        return {}
    cat_weights = tpl["weights"]
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for h in holdings:
        by_cat.setdefault(h["category"], []).append(h)

    raw_alloc: dict[str, float] = {}
    for cat, group in by_cat.items():
        cw = float(cat_weights.get(cat, 10.0))
        if cw <= 0:
            cw = 5.0
        per = cw / len(group)
        for h in group:
            raw_alloc[h["fund_code"]] = per

    total = sum(raw_alloc.values())
    if total <= 0:
        eq = round(100.0 / len(holdings), 1)
        return {h["fund_code"]: eq for h in holdings}
    return {k: round(v / total * 100.0, 1) for k, v in raw_alloc.items()}
