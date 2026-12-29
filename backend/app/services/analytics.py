"""Quantitative analytics engine V2: exact XIRR, 3Y asset-aware position/temperature with audit trail,
guardrailed beginner DCA/rebalance planner with exact budget rounding, smart-money radar, and news sentiment."""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any

import numpy as np
from scipy.optimize import brentq

from ..catalog import HIGH_VOLATILITY_CATEGORIES, MARKET_SECTOR_ETFS, NATIONAL_TEAM_ETFS, PORTFOLIO_TEMPLATES


def intraday_trading_progress(now: datetime | None = None) -> float:
    """Return fraction of A-share 240-minute trading session elapsed (0.08..1.0) for accurate intraday volume projection."""
    dt = now or datetime.now()
    if dt.weekday() >= 5:
        return 1.0
    mins = dt.hour * 60 + dt.minute
    if mins < 9 * 60 + 30:
        return 1.0  # pre-market shows previous full-day session
    if mins <= 11 * 60 + 30:
        elapsed = mins - (9 * 60 + 30)
        return max(0.08, min(0.5, elapsed / 240.0))
    if mins < 13 * 60:
        return 0.5  # midday break = 120 / 240 min
    if mins < 15 * 60:
        elapsed = 120 + (mins - 13 * 60)
        return max(0.5, min(1.0, elapsed / 240.0))
    return 1.0


# ----------------------------------------------------------------------
# 1. Exact XIRR calculation (inspired by xalpha)
# ----------------------------------------------------------------------
def calculate_xirr(cashflows: list[tuple[date, float]]) -> float | None:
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
        for low, high in [(-0.95, 5.0), (-0.999, 20.0), (-0.9999, 100.0)]:
            if npv(low) * npv(high) <= 0:
                r = brentq(npv, low, high, maxiter=200)
                if math.isfinite(r):
                    return round(r * 100.0, 2)
    except Exception:
        return None
    return None


def _basis_label_for_category(category: str) -> str:
    if category == "黄金商品":
        return "近3年价格位置（黄金无PE，看历史价格水位与半年线偏离）"
    if category == "固收债基":
        return "近3年净值位置（债基看利率周期与压舱石稳健度）"
    if category == "行业主题":
        return "近3年价格与均线位置（高波动行业，严控单赛道仓位）"
    return "近3年价格分位与120日均线偏离（综合水位参考）"


# ----------------------------------------------------------------------
# 2. Single-ETF 3-Year Quantitative Diagnostics & Audit Trail
# ----------------------------------------------------------------------
def compute_etf_metrics(
    history: list[dict[str, Any]],
    live_quote: dict[str, Any] | None = None,
    category: str = "A股宽基",
    mapping_status: str = "confirmed",
) -> dict[str, Any]:
    """Compute 3-year asset-aware water-level temperature (or None if unmapped/missing — NEVER fakes 50°)."""
    basis_label = _basis_label_for_category(category)

    if mapping_status == "unmapped":
        return {
            "data_ready": False,
            "latest_price": 0.0,
            "change_pct": 0.0,
            "temperature": None,
            "temp_zone": "待确认关联",
            "ma20_bias_pct": 0.0,
            "ma60_bias_pct": 0.0,
            "ma120_bias_pct": 0.0,
            "drawdown_1y_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "volatility_60d_pct": 0.0,
            "sharpe_1y": 0.0,
            "volume_ratio_20d": 1.0,
            "timing_score": None,
            "signal_label": "需先确认关联ETF",
            "signal_tone": "caution",
            "beginner_advice": "系统尚未自动匹配到该基金对应的场内 ETF，为避免错误指导，已暂停自动建议。请在「持仓与定投」点编辑手动绑定对应 ETF 代码。",
            "audit": {
                "basis_label": "尚未绑定关联场内 ETF",
                "history_start": "",
                "history_end": "",
                "history_days": 0,
                "min_price": 0.0,
                "max_price": 0.0,
                "price_percentile": None,
                "quote_source": "unmapped",
            },
        }

    valid_rows = [h for h in history if h.get("close", 0) > 0]
    if len(valid_rows) < 20:
        return {
            "data_ready": False,
            "latest_price": live_quote["price"] if live_quote else 0.0,
            "change_pct": live_quote["change_pct"] if live_quote else 0.0,
            "temperature": None,
            "temp_zone": "历史数据待同步",
            "ma20_bias_pct": 0.0,
            "ma60_bias_pct": 0.0,
            "ma120_bias_pct": 0.0,
            "drawdown_1y_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "volatility_60d_pct": 0.0,
            "sharpe_1y": 0.0,
            "volume_ratio_20d": 1.0,
            "timing_score": None,
            "signal_label": "数据同步中",
            "signal_tone": "neutral",
            "beginner_advice": "暂无足够历史行情样本（至少需 20 个交易日），请点击右上角「同步行情」后重试。",
            "audit": {
                "basis_label": basis_label,
                "history_start": valid_rows[0]["date"] if valid_rows else "",
                "history_end": valid_rows[-1]["date"] if valid_rows else "",
                "history_days": len(valid_rows),
                "min_price": 0.0,
                "max_price": 0.0,
                "price_percentile": None,
                "quote_source": live_quote["source"] if live_quote else "unavailable",
            },
        }

    closes = np.array([h["close"] for h in valid_rows], dtype=float)
    vols = np.array([h.get("volume", 0.0) for h in valid_rows], dtype=float)
    hist_start = valid_rows[0]["date"]
    hist_end = valid_rows[-1]["date"]

    latest_price = (
        float(live_quote["price"])
        if live_quote and live_quote.get("price", 0) > 0
        else float(closes[-1])
    )
    change_pct = (
        float(live_quote["change_pct"])
        if live_quote
        else float(valid_rows[-1].get("change_pct", 0.0))
    )

    ma20 = float(np.mean(closes[-20:]))
    ma60 = float(np.mean(closes[-60:])) if len(closes) >= 60 else float(np.mean(closes))
    ma120 = float(np.mean(closes[-120:])) if len(closes) >= 120 else float(np.mean(closes))

    ma20_bias = ((latest_price - ma20) / ma20 * 100.0) if ma20 > 0 else 0.0
    ma60_bias = ((latest_price - ma60) / ma60 * 100.0) if ma60 > 0 else 0.0
    ma120_bias = ((latest_price - ma120) / ma120 * 100.0) if ma120 > 0 else 0.0

    # 1-year drawdown & max drawdown
    window_1y = closes[-250:] if len(closes) >= 250 else closes
    high_1y = float(np.max(window_1y))
    drawdown_1y = ((latest_price - high_1y) / high_1y * 100.0) if high_1y > 0 else 0.0

    cum_max = np.maximum.accumulate(window_1y)
    dd_series = (window_1y - cum_max) / np.where(cum_max > 0, cum_max, 1.0)
    max_drawdown = float(np.min(dd_series) * 100.0)

    rets = np.diff(closes) / closes[:-1]
    recent_rets = rets[-60:] if len(rets) >= 60 else rets
    vol_60d = float(np.std(recent_rets) * math.sqrt(252) * 100.0)
    rets_1y = rets[-250:] if len(rets) >= 250 else rets
    ann_ret = float(np.mean(rets_1y) * 252)
    ann_vol = float(np.std(rets_1y) * math.sqrt(252))
    sharpe_1y = ((ann_ret - 0.02) / ann_vol) if ann_vol > 1e-6 else 0.0

    avg_vol_20 = float(np.mean(vols[-21:-1])) if len(vols) >= 22 else float(np.mean(vols))
    progress = intraday_trading_progress() if live_quote else 1.0
    if live_quote and live_quote.get("volume", 0) > 0:
        projected_vol = float(live_quote["volume"]) / progress
    else:
        projected_vol = float(vols[-1])
    vol_ratio = (projected_vol / avg_vol_20) if avg_vol_20 > 0 else 1.0

    # Asset-aware 3-year water-level temperature (0-100)
    pct_rank = float(np.mean(closes <= latest_price) * 100.0)
    bias_score = float(np.clip(50.0 + ma120_bias * 2.0, 0.0, 100.0))

    if category == "黄金商品":
        # Gold has no PE; rely primarily on 3Y price percentile + mild MA120 anchor
        temperature = round(float(np.clip(pct_rank * 0.75 + bias_score * 0.25, 2.0, 98.0)), 1)
    elif category == "固收债基":
        # Bond ETFs trend gently upward; dampen percentile extremes so bonds stay steady ballast
        temperature = round(float(np.clip(50.0 + (pct_rank - 50.0) * 0.55 + ma120_bias * 3.0, 15.0, 85.0)), 1)
    else:
        temperature = round(float(np.clip(pct_rank * 0.65 + bias_score * 0.35, 2.0, 98.0)), 1)

    if temperature < 25:
        temp_zone = "历史低位区"
    elif temperature < 42:
        temp_zone = "偏低区间"
    elif temperature < 65:
        temp_zone = "中性合理区"
    elif temperature < 80:
        temp_zone = "偏热警示区"
    else:
        temp_zone = "历史高位区"

    is_high_vol = category in HIGH_VOLATILITY_CATEGORIES
    timing = 100.0 - temperature
    if drawdown_1y <= -12.0:
        timing += 6.0 if not is_high_vol else 3.0
    elif drawdown_1y <= -6.0:
        timing += 3.0
    if vol_ratio >= 1.6 and change_pct <= 0.2 and category == "A股宽基":
        timing += 6.0
    if category == "固收债基":
        timing = float(np.clip(60.0 - (temperature - 50.0) * 0.3, 40.0, 72.0))
    timing_score = int(round(float(np.clip(timing, 5.0, 95.0))))

    if is_high_vol and timing_score >= 65:
        signal_label = "低位·小额分批关注"
        signal_tone = "good"
        advice = (
            f"近 {len(valid_rows)} 个交易日水温 {temperature}° 偏低，但属于高波动行业基金，"
            "切忌盲目加倍重仓，建议严控单行业占比 ≤15%，小额分批定投。"
        )
    elif timing_score >= 72:
        signal_label = "低位窗口·可适度多投"
        signal_tone = "opportunity"
        advice = f"近 {len(valid_rows)} 个交易日水温 {temperature}° 处于低位，距年内高点回撤 {abs(drawdown_1y):.1f}%，可按计划适度提高定投额。"
    elif timing_score >= 56:
        signal_label = "偏低·优先定投"
        signal_tone = "good"
        advice = f"水温 {temperature}° 性价比不错，可保持正常或略高于基准的定投节奏。"
    elif timing_score >= 40:
        signal_label = "中性·按纪律定投"
        signal_tone = "neutral"
        advice = f"水温 {temperature}° 位于中性区间，不追高不恐慌，按既定日期稳步定投即可。"
    elif timing_score >= 25:
        signal_label = "偏热·减少加仓"
        signal_tone = "caution"
        advice = f"水温 {temperature}° 偏高（高于半年线 {ma120_bias:+.1f}%），建议减半定投，切忌一次性追高。"
    else:
        signal_label = "高位·防回撤/分批止盈"
        signal_tone = "risk"
        advice = f"水温 {temperature}° 处于近3年高位区，建议暂停加仓；盈利若达止盈线可分 2-3 批落袋。"

    return {
        "data_ready": True,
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
        "audit": {
            "basis_label": basis_label,
            "history_start": hist_start,
            "history_end": hist_end,
            "history_days": len(valid_rows),
            "min_price": round(float(np.min(closes)), 4),
            "max_price": round(float(np.max(closes)), 4),
            "price_percentile": round(pct_rank, 1),
            "quote_source": live_quote["source"] if live_quote else "history_close",
        },
    }


# ----------------------------------------------------------------------
# 3. National Team / Institutional Smart-Money Radar
# ----------------------------------------------------------------------
def compute_smart_money_radar(
    etf_quotes: dict[str, dict[str, Any]],
    etf_histories: dict[str, list[dict[str, Any]]],
    market_flow: list[dict[str, Any]],
    now: datetime | None = None,
) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    surge_count = 0
    dip_buy_count = 0
    total_turnover_yi = 0.0
    total_projected_yi = 0.0
    total_avg_turnover_yi = 0.0
    progress = intraday_trading_progress(now)
    is_intraday_projected = progress < 0.99

    for spec in NATIONAL_TEAM_ETFS:
        code = spec["etf_code"]
        sym = f"{spec['etf_market']}{code}"
        quote = etf_quotes.get(sym)
        hist = etf_histories.get(code, [])

        hist_turnovers = [h.get("turnover", 0.0) / 1e8 for h in hist[-21:-1] if h.get("turnover", 0) > 0]
        avg_to_20 = float(np.mean(hist_turnovers)) if hist_turnovers else 0.0

        using_live = bool(quote and quote.get("turnover_yi", 0) > 0)
        latest_to = quote["turnover_yi"] if using_live else (hist[-1]["turnover"] / 1e8 if hist else 0.0)
        projected_to = (latest_to / progress) if (using_live and is_intraday_projected) else latest_to
        latest_pct = quote["change_pct"] if quote else (hist[-1].get("change_pct", 0.0) if hist else 0.0)
        latest_price = quote["price"] if quote else (hist[-1].get("close", 0.0) if hist else 0.0)

        vol_ratio = round(projected_to / avg_to_20, 2) if avg_to_20 > 0 else 1.0
        total_turnover_yi += latest_to
        total_projected_yi += projected_to
        total_avg_turnover_yi += avg_to_20

        recent_surge_days = 0
        if len(hist) >= 25 and avg_to_20 > 0:
            for h in hist[-5:]:
                if (h.get("turnover", 0.0) / 1e8) >= avg_to_20 * 1.35:
                    recent_surge_days += 1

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
                "projected_turnover_yi": round(projected_to, 2),
                "avg_turnover_20d_yi": round(avg_to_20, 2),
                "volume_ratio": vol_ratio,
                "recent_5d_surge_days": recent_surge_days,
                "temperature": metrics["temperature"],
                "status": status,
                "tone": tone,
            }
        )

    recent_5_flow = market_flow[-5:] if market_flow else []
    super_5d_yi = round(sum(f.get("super_net_yi", 0.0) for f in recent_5_flow), 2)
    main_5d_yi = round(sum(f.get("main_net_yi", 0.0) for f in recent_5_flow), 2)
    latest_flow = market_flow[-1] if market_flow else {}

    basket_ratio = round(total_projected_yi / total_avg_turnover_yi, 2) if total_avg_turnover_yi > 0 else 1.0
    valid_temps = [it["temperature"] for it in items if it["temperature"] is not None]
    avg_temp = round(float(np.mean(valid_temps)), 1) if valid_temps else None

    score = 45.0
    score += min(25.0, max(-10.0, (basket_ratio - 1.0) * 28.0))
    score += dip_buy_count * 7.0
    score += min(12.0, max(-12.0, super_5d_yi / 40.0))
    if avg_temp is not None:
        if avg_temp < 45:
            score += 10.0
        elif avg_temp > 75:
            score -= 10.0
    radar_score = int(round(float(np.clip(score, 5.0, 98.0))))

    vol_note = (
        f"当前已成交 {total_turnover_yi:.1f} 亿（按交易进度 {progress*100:.0f}% 折算全天预估 {total_projected_yi:.1f} 亿，为20日均额的 {basket_ratio:.2f} 倍）"
        if is_intraday_projected
        else f"全天合计成交 {total_turnover_yi:.1f} 亿元（为20日均额的 {basket_ratio:.2f} 倍）"
    )

    if dip_buy_count >= 2 or (basket_ratio >= 1.7 and (avg_temp is None or avg_temp < 55)):
        verdict = "强信号：疑似国家队/大资金低位护盘入场"
        verdict_tone = "opportunity"
        explanation = f"核心宽基 ETF {vol_note}，其中 {dip_buy_count} 只出现下跌放量承接特征，是分批布局宽基的高胜率窗口。"
    elif surge_count >= 2 or super_5d_yi > 80:
        verdict = "偏积极：大资金活跃承接中"
        verdict_tone = "good"
        explanation = f"核心宽基 {vol_note}，近 5 日全市场超大单累计净流入 {super_5d_yi:+.1f} 亿元，大资金承接积极。"
    elif super_5d_yi < -150 and basket_ratio < 0.85:
        verdict = "偏谨慎：主力资金缩量流出"
        verdict_tone = "caution"
        explanation = f"核心宽基 {vol_note}，且近 5 日超大单净流出 {abs(super_5d_yi):.1f} 亿元，短期缺乏护盘脉冲，坚持小额定投勿急躁重仓。"
    else:
        verdict = "平稳期：暂无极端护盘或出逃信号"
        verdict_tone = "neutral"
        explanation = f"六大核心宽基 ETF {vol_note}，市场处于常态博弈阶段，按既定定投纪律推进即可。"

    return {
        "radar_score": radar_score,
        "verdict": verdict,
        "verdict_tone": verdict_tone,
        "explanation": explanation,
        "basket_turnover_yi": round(total_turnover_yi, 2),
        "basket_projected_turnover_yi": round(total_projected_yi, 2),
        "basket_avg_turnover_yi": round(total_avg_turnover_yi, 2),
        "basket_volume_ratio": basket_ratio,
        "intraday_progress_pct": round(progress * 100.0, 1),
        "is_intraday_projected": is_intraday_projected,
        "avg_broad_temperature": avg_temp,
        "super_5d_net_yi": super_5d_yi,
        "main_5d_net_yi": main_5d_yi,
        "latest_flow_date": latest_flow.get("date", ""),
        "methodology_note": "注：盘中放量倍数已按当前已交易分钟占全天 240 分钟进度折算全天预估量能，消除早午盘误判缩量偏差。",
        "broad_etfs": items,
        "market_flow_history": market_flow[-15:],
    }


# ----------------------------------------------------------------------
# 4. Guardrailed Beginner DCA & Rebalancing Action Plan (Exact Budget Cap)
# ----------------------------------------------------------------------
TECH_GROWTH_KEYWORDS = (
    "科技", "芯片", "半导体", "纳斯达克", "纳指", "恒生科技", "人工智能", "机器人",
    "算力", "AI", "通信", "游戏", "传媒", "软件", "创业板", "科创", "新能源", "光伏", "军工",
)
DEFENSIVE_CATEGORIES = {"固收债基", "黄金商品", "红利稳健"}
DEFENSIVE_BALLAST_CANDIDATES = [
    {"fund_code": "019524", "fund_name": "鹏扬中债30年期国债ETF联接A", "category": "固收债基", "role": "纯债压舱·股市暴跌时对冲"},
    {"fund_code": "000216", "fund_name": "华安黄金易ETF联接A", "category": "黄金商品", "role": "避险抗通胀·与A股低相关"},
    {"fund_code": "007466", "fund_name": "华泰柏瑞红利低波ETF联接A", "category": "红利稳健", "role": "高股息稳健·熊市抗跌收息"},
]


def _is_tech_or_high_vol(h: dict[str, Any]) -> bool:
    if h.get("category") in HIGH_VOLATILITY_CATEGORIES:
        return True
    text = f"{h.get('fund_name', '')} {h.get('index_name', '')} {h.get('etf_name', '')}"
    return any(kw in text for kw in TECH_GROWTH_KEYWORDS)


def compute_portfolio_diagnosis(
    enriched_holdings: list[dict[str, Any]],
    category_breakdown: list[dict[str, Any]],
    stress_test: dict[str, Any],
    correlation: dict[str, Any],
    plan_config: dict[str, Any],
    unmapped_count: int = 0,
    avg_temp: float | None = None,
    weighted_dd: float = 0.0,
) -> dict[str, Any]:
    """Strict, honest portfolio health diagnosis that catches tech concentration, missing ballast, and overlap traps."""
    total_amt = sum(max(0.0, float(h.get("current_amount", 0.0))) for h in enriched_holdings)
    if total_amt <= 0:
        return {
            "health_score": 50,
            "health_grade": "待录入持仓",
            "health_tone": "neutral",
            "tech_high_vol_weight_pct": 0.0,
            "defensive_weight_pct": 0.0,
            "is_missing_defensive": True,
            "is_tech_heavy": False,
            "red_flags": [],
            "missing_ballast_options": DEFENSIVE_BALLAST_CANDIDATES,
        }

    tech_amt = sum(float(h.get("current_amount", 0.0)) for h in enriched_holdings if _is_tech_or_high_vol(h))
    def_amt = sum(float(h.get("current_amount", 0.0)) for h in enriched_holdings if h.get("category") in DEFENSIVE_CATEGORIES)
    tech_pct = round(tech_amt / total_amt * 100.0, 1)
    def_pct = round(def_amt / total_amt * 100.0, 1)

    max_sector_w = float(plan_config.get("max_sector_weight_pct", 15.0))
    over_sector_funds = [
        h for h in enriched_holdings
        if h.get("category") in HIGH_VOLATILITY_CATEGORIES and float(h.get("weight_pct", 0.0)) > max_sector_w
    ]
    overlap_warnings = list(correlation.get("high_overlap_warnings", []))

    score = 100
    red_flags: list[dict[str, str]] = []

    if def_pct < 5.0:
        score -= 22
        red_flags.append({
            "title": f"严重缺少防守压舱资产（债基/黄金/红利合计仅 {def_pct:.1f}%）",
            "detail": "你的组合几乎没有抗跌缓冲垫，遇到科技或大盘大跌时只能硬扛。建议至少配置 20%～30% 债基、黄金或红利低波。",
            "tone": "risk",
        })
    elif def_pct < 15.0:
        score -= 12
        red_flags.append({
            "title": f"防守压舱比例偏薄（合计 {def_pct:.1f}%）",
            "detail": "稳健资产比例偏低，建议逐步把国债、黄金或红利低波补到 20% 以上。",
            "tone": "caution",
        })

    if tech_pct >= 70.0:
        score -= 20
        red_flags.append({
            "title": f"科技与高波动赛道过度集中（合计 {tech_pct:.1f}%）",
            "detail": "虽然买了多只不同基金，但底层都偏向科技/成长风格，行情转弱时容易「一起大跌」。",
            "tone": "risk",
        })
    elif tech_pct >= 50.0:
        score -= 12
        red_flags.append({
            "title": f"高波动科技成长占比偏高（合计 {tech_pct:.1f}%）",
            "detail": "进攻性很强但波动剧烈，建议新资金优先分散到宽基或稳健压舱资产。",
            "tone": "caution",
        })

    if over_sector_funds:
        score -= min(14, len(over_sector_funds) * 6)
        names = "、".join(f"{h['fund_name']}({h['weight_pct']}%)" for h in over_sector_funds[:3])
        red_flags.append({
            "title": f"{len(over_sector_funds)} 只单一行业基金超出 {max_sector_w:.0f}% 安全上限",
            "detail": f"超配标的：{names}。单赛道占比太高容易被单一行业周期套牢。",
            "tone": "caution",
        })

    if overlap_warnings:
        score -= min(16, len(overlap_warnings) * 8)
        red_flags.append({
            "title": f"发现 {len(overlap_warnings)} 组高度重复持仓（同涨同跌）",
            "detail": overlap_warnings[0],
            "tone": "caution",
        })

    if not stress_test.get("fits_tolerance", True):
        score -= 12
        red_flags.append({
            "title": "极端大跌压力测试不达标",
            "detail": stress_test.get("verdict", "预计最大回撤超出你的承受线。"),
            "tone": "risk",
        })

    if abs(weighted_dd) >= 30.0:
        score -= 8

    if unmapped_count > 0:
        score -= min(15, unmapped_count * 10)
        red_flags.append({
            "title": f"有 {unmapped_count} 只基金尚未确认关联场内 ETF",
            "detail": "为防止算错温度和估算涨跌，已暂停这几只基金的自动买卖建议。",
            "tone": "caution",
        })

    if avg_temp is not None and avg_temp >= 75.0:
        score -= 8
        red_flags.append({
            "title": f"组合整体水温偏热（{avg_temp}°）",
            "detail": "持仓整体位于近 3 年较高位置，近期切忌大额追高，重点看止盈清单。",
            "tone": "caution",
        })

    score = max(15, min(98, int(round(score))))
    if score >= 80:
        grade, tone = "稳健优秀", "opportunity"
    elif score >= 65:
        grade, tone = "基本可控", "good"
    elif score >= 45:
        grade, tone = "风险偏高·建议分散", "caution"
    else:
        grade, tone = "高危失衡·急需调仓", "risk"

    owned_codes = {h["fund_code"] for h in enriched_holdings}
    missing_options = [c for c in DEFENSIVE_BALLAST_CANDIDATES if c["fund_code"] not in owned_codes]

    return {
        "health_score": score,
        "health_grade": grade,
        "health_tone": tone,
        "tech_high_vol_weight_pct": tech_pct,
        "defensive_weight_pct": def_pct,
        "is_missing_defensive": def_pct < 15.0,
        "is_tech_heavy": tech_pct >= 50.0,
        "red_flags": red_flags,
        "missing_ballast_options": missing_options,
    }


def generate_dca_action_plan(
    enriched_holdings: list[dict[str, Any]],
    plan_config: dict[str, Any],
    diagnosis: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate exact RMB allocation guaranteed NEVER to exceed budget, with unmapped safety, sector cap, and defensive-gap guardrails."""
    budget = float(plan_config.get("dca_budget", 3000.0))
    boost_low = float(plan_config.get("valuation_boost_low", 1.4))
    cut_high = float(plan_config.get("valuation_cut_high", 0.4))
    rebalance_tol = float(plan_config.get("rebalance_threshold_pct", 5.0))
    default_stop_profit = float(plan_config.get("stop_profit_pct", 25.0))
    max_sector_weight = float(plan_config.get("max_sector_weight_pct", 15.0))

    if not enriched_holdings:
        return {
            "budget": budget,
            "total_allocated": 0.0,
            "reserve_cash": budget,
            "defensive_gap_cash": 0.0,
            "items": [],
            "summary": "尚未添加持仓，请先录入你的支付宝场外 ETF。",
        }

    total_value = sum(max(0.0, float(h.get("current_amount", 0.0))) for h in enriched_holdings)
    target_sum = sum(max(0.0, float(h.get("target_weight", 0.0))) for h in enriched_holdings)

    raw_rows: list[dict[str, Any]] = []
    ready_temps: list[float] = []

    for h in enriched_holdings:
        curr_amt = max(0.0, float(h.get("current_amount", 0.0)))
        curr_weight = (curr_amt / total_value * 100.0) if total_value > 0 else 0.0
        target_w = (
            float(h.get("target_weight", 0.0)) / target_sum * 100.0
            if target_sum > 0
            else 100.0 / len(enriched_holdings)
        )
        drift = curr_weight - target_w
        metrics = h.get("metrics", {})
        data_ready = bool(metrics.get("data_ready", True))
        temp = metrics.get("temperature")
        mapping_status = h.get("mapping_status", "confirmed")
        profit_pct = float(h.get("profit_pct", 0.0))
        stop_profit = float(h.get("stop_profit_pct", default_stop_profit))
        is_high_vol = h.get("category") in HIGH_VOLATILITY_CATEGORIES

        if mapping_status == "unmapped" or not data_ready or temp is None:
            raw_rows.append(
                {
                    "h": h,
                    "score": 0.0,
                    "action": "待确认暂不建议",
                    "reason": "该基金尚未绑定对应场内 ETF 或缺少历史行情，已暂停自动建议以防误导；请先点击编辑确认关联。",
                    "curr_w": round(curr_weight, 1),
                    "target_w": round(target_w, 1),
                    "temp": None,
                }
            )
            continue

        ready_temps.append(float(temp))

        is_bond = h.get("category") == "固收债基"

        # Fixed-income bond ballast track: rebalance strictly by drift, NEVER halted as an equity bubble
        if is_bond:
            if drift > rebalance_tol * 1.4:
                raw_rows.append(
                    {
                        "h": h,
                        "score": 0.0,
                        "action": "压舱石超配暂缓",
                        "reason": f"固收债基当前占比 {curr_weight:.1f}% 已超目标 {target_w:.1f}%，本期暂不追加，预算留给权益资产。",
                        "curr_w": round(curr_weight, 1),
                        "target_w": round(target_w, 1),
                        "temp": float(temp),
                    }
                )
            else:
                drift_mult = 1.25 if drift < -2.0 else (0.75 if drift > 2.0 else 1.0)
                raw_rows.append(
                    {
                        "h": h,
                        "score": max(0.0, target_w * drift_mult),
                        "action": "稳健压舱定投",
                        "reason": f"固收债基作为组合防跌压舱石（不按股票估值停投），按目标占比 {target_w:.1f}% 稳步配置。",
                        "curr_w": round(curr_weight, 1),
                        "target_w": round(target_w, 1),
                        "temp": float(temp),
                    }
                )
            continue

        # High-volatility sector guardrail: cap single sector weight and disallow aggressive 1.4x doubling
        if is_high_vol and curr_weight >= max_sector_weight:
            raw_rows.append(
                {
                    "h": h,
                    "score": 0.0,
                    "action": "单行业触顶暂缓",
                    "reason": f"属于高波动行业基金，当前占比 {curr_weight:.1f}% 已达新手安全护栏（≤{max_sector_weight:.0f}%），本期暂停加仓控风险。",
                    "curr_w": round(curr_weight, 1),
                    "target_w": round(target_w, 1),
                    "temp": float(temp),
                }
            )
            continue

        # Valuation multiplier
        if temp < 30:
            val_mult = min(1.15, boost_low) if is_high_vol else boost_low
        elif temp < 45:
            val_mult = 1.0 + (min(1.15, boost_low) - 1.0) * 0.5 if is_high_vol else 1.0 + (boost_low - 1.0) * 0.5
        elif temp < 68:
            val_mult = 1.0
        elif temp < 80:
            val_mult = cut_high
        else:
            val_mult = 0.0

        # Rebalance drift multiplier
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

        if profit_pct >= stop_profit and temp >= 72:
            weight_score = 0.0
            action = "触发分批止盈"
            reason = f"累计盈利 {profit_pct:+.1f}% 已达止盈线且3年水温 {temp}° 偏高，建议分批赎回 20%-30%（注意避开持有<7天份额）。"
        elif val_mult == 0.0:
            weight_score = 0.0
            action = "高位暂缓定投"
            reason = f"当前3年水温 {temp}° 进入高位区，本期暂停买入，把预算留给更便宜的资产。"
        elif drift > rebalance_tol * 1.4:
            weight_score = 0.0
            action = "超配暂缓买入"
            reason = f"当前占比 {curr_weight:.1f}% 已超目标 {target_w:.1f}%，本期暂不追加，靠增量资金自然再平衡。"
        else:
            weight_score = max(0.0, target_w * val_mult * drift_mult)
            if is_high_vol and temp < 45:
                action = "小额分批定投"
                reason = f"水温 {temp}° 偏低，但高波动行业严控单仓（≤{max_sector_weight:.0f}%），建议温和分批布局。"
            elif val_mult > 1.1 and drift < 0:
                action = "低位适度多投"
                reason = f"近3年低位（{temp}°）且欠配 {abs(drift):.1f}%，高性价比布局窗口，适度增加本期定投。"
            elif val_mult > 1.1:
                action = "低位优先定投"
                reason = f"3年水温 {temp}° 位于偏低区，按权重适度多配。"
            elif val_mult < 0.8 or drift > 2.0:
                action = "减量定投"
                reason = f"当前偏热（{temp}°）或略微超配，收缩本期买入额控制成本。"
            else:
                action = "正常定投"
                reason = f"水温 {temp}° 处于中性区间、仓位贴近目标，按纪律稳步定投。"

        raw_rows.append(
            {
                "h": h,
                "score": weight_score,
                "action": action,
                "reason": reason,
                "curr_w": round(curr_weight, 1),
                "target_w": round(target_w, 1),
                "temp": float(temp),
            }
        )

    score_sum = sum(r["score"] for r in raw_rows)
    avg_temp_all = float(np.mean(ready_temps)) if ready_temps else 50.0
    investable_ratio = 0.4 if avg_temp_all >= 78 else (0.7 if avg_temp_all >= 70 else 1.0)
    # V4 defensive-gap guardrail: if portfolio is heavy in tech/high-vol and lacks defensive ballast,
    # reserve 60% of new budget to buy defensive ballast instead of pouring everything into existing tech funds!
    defensive_gap_triggered = bool(
        diagnosis and diagnosis.get("is_missing_defensive") and diagnosis.get("is_tech_heavy")
    )
    if defensive_gap_triggered:
        investable_ratio = min(investable_ratio, 0.4)
    # Cap allocatable budget in clean ¥10 units so total NEVER exceeds budget
    max_units = int(math.floor((budget * investable_ratio) / 10.0))

    # Compute per-item hard cap in ¥10 units (enforces POST-investment single-sector weight cap!)
    # If x is added to high-vol sector with current amount c, and total added is T <= max_units*10,
    # worst-case post-investment weight when only this sector receives funds is (c + x) / (total_value + x) <= cap_ratio
    # => x <= (cap_ratio * total_value - c) / (1 - cap_ratio), and also bounded against full post_total.
    cap_ratio = max(0.05, min(0.95, max_sector_weight / 100.0))
    cap_units_list: list[int | None] = []
    for r in raw_rows:
        h = r["h"]
        if r["score"] <= 0:
            cap_units_list.append(0)
            continue
        if h.get("category") in HIGH_VOLATILITY_CATEGORIES:
            curr_amt = max(0.0, float(h.get("current_amount", 0.0)))
            # Check strict post-investment cap even if remaining budget stays as reserve cash
            max_add_strict = (cap_ratio * total_value - curr_amt) / max(1e-6, 1.0 - cap_ratio)
            cap_u = max(0, int(math.floor(max_add_strict / 10.0)))
            cap_units_list.append(cap_u)
        else:
            cap_units_list.append(None)

    # Iterative water-filling largest-remainder allocation in ¥10 steps
    alloc_units: list[int] = [0] * len(raw_rows)
    remaining_units = max_units
    active = {i for i, r in enumerate(raw_rows) if r["score"] > 0 and (cap_units_list[i] is None or cap_units_list[i] > 0)}

    while remaining_units > 0 and active:
        active_score_sum = sum(raw_rows[i]["score"] for i in active)
        if active_score_sum <= 0:
            break
        exact = {i: (raw_rows[i]["score"] / active_score_sum) * remaining_units for i in active}
        capped_this_round = False
        for i in list(active):
            cap_u = cap_units_list[i]
            if cap_u is not None and alloc_units[i] + exact[i] >= cap_u:
                add_u = max(0, cap_u - alloc_units[i])
                alloc_units[i] += add_u
                remaining_units -= add_u
                active.remove(i)
                capped_this_round = True
        if capped_this_round:
            continue

        # No active item hits its cap: allocate floors + largest remainder and finish
        floors = {i: int(math.floor(exact[i])) for i in active}
        for i, fl in floors.items():
            alloc_units[i] += fl
            remaining_units -= fl
        order = sorted(
            active,
            key=lambda i: (exact[i] - floors[i], raw_rows[i]["score"]),
            reverse=True,
        )
        for i in order:
            if remaining_units <= 0:
                break
            cap_u = cap_units_list[i]
            if cap_u is None or alloc_units[i] < cap_u:
                alloc_units[i] += 1
                remaining_units -= 1
        break

    items: list[dict[str, Any]] = []
    allocated_total = 0.0
    for idx, r in enumerate(raw_rows):
        amt = float(alloc_units[idx] * 10)
        allocated_total += amt
        h = r["h"]
        action = r["action"]
        reason = r["reason"]
        cap_u = cap_units_list[idx]
        if cap_u is not None and r["score"] > 0 and alloc_units[idx] == cap_u:
            if amt == 0:
                action = "单行业触顶暂缓"
                reason = f"投后占比将超新手安全护栏（≤{max_sector_weight:.0f}%），本期暂缓加仓，余额留给稳健资产或保留现金。"
            else:
                reason = f"受单行业投后仓位护栏（≤{max_sector_weight:.0f}%）限制，本期上限买入 ¥{amt:,.0f}，避免重仓单一赛道。"
        items.append(
            {
                "fund_code": h["fund_code"],
                "fund_name": h["fund_name"],
                "category": h["category"],
                "mapping_status": h.get("mapping_status", "confirmed"),
                "current_weight_pct": r["curr_w"],
                "target_weight_pct": r["target_w"],
                "drift_pct": round(r["curr_w"] - r["target_w"], 1),
                "temperature": r["temp"],
                "suggested_amount": round(amt, 2),
                "action": action,
                "reason": reason,
            }
        )

    reserve_cash = round(max(0.0, budget - allocated_total), 2)
    defensive_gap_cash = reserve_cash if defensive_gap_triggered else 0.0
    if defensive_gap_triggered and defensive_gap_cash >= 10:
        summary = (
            f"本期预算 ¥{budget:,.0f}：因科技占比偏高且缺少防守资产，现有持仓仅分配 ¥{allocated_total:,.0f}，"
            f"专门留出 ¥{defensive_gap_cash:,.0f} 建议补配国债/黄金/红利低波压舱。"
        )
    else:
        summary = (
            f"本期预算 ¥{budget:,.0f}：建议在支付宝执行买入 ¥{allocated_total:,.0f}"
            + (f"，保留 ¥{reserve_cash:,.0f} 现金等待低位机会。" if reserve_cash >= 10 else "，全部按低位优先与风控护栏分配完毕。")
        )
    return {
        "budget": budget,
        "total_allocated": round(allocated_total, 2),
        "reserve_cash": reserve_cash,
        "defensive_gap_cash": defensive_gap_cash,
        "items": sorted(items, key=lambda x: x["suggested_amount"], reverse=True),
        "summary": summary,
    }


# ----------------------------------------------------------------------
# 4B. Sell / Take-Profit Action Plan & Portfolio Crash Stress Test (V3)
# ----------------------------------------------------------------------
def generate_sell_action_plan(
    enriched_holdings: list[dict[str, Any]],
    plan_config: dict[str, Any],
) -> dict[str, Any]:
    """Generate actionable staged take-profit / risk-reduction checklist with 7-day redemption fee guardrails."""
    default_stop = float(plan_config.get("stop_profit_pct", 25.0))
    trailing_dd = float(plan_config.get("trailing_stop_pct", 8.0))
    max_sector_w = float(plan_config.get("max_sector_weight_pct", 15.0))

    sell_items: list[dict[str, Any]] = []
    for h in enriched_holdings:
        if h.get("mapping_status") == "unmapped" or h.get("category") == "固收债基":
            continue
        curr_amt = float(h.get("current_amount", 0.0))
        if curr_amt < 100:
            continue
        profit_pct = float(h.get("profit_pct", 0.0))
        stop_line = float(h.get("stop_profit_pct", default_stop))
        temp = h.get("metrics", {}).get("temperature")
        dd_1y = float(h.get("metrics", {}).get("drawdown_1y_pct", 0.0))
        weight_pct = float(h.get("weight_pct", 0.0))
        is_high_vol = h.get("category") in HIGH_VOLATILITY_CATEGORIES
        fee_risk = bool(h.get("has_7d_fee_risk", False))

        sell_pct = 0
        trigger = ""
        advice = ""

        if profit_pct >= stop_line * 1.4 and temp is not None and temp >= 75:
            sell_pct = 40
            trigger = "达二档强止盈"
            advice = f"累计盈利 {profit_pct:+.1f}% 远超止盈线且3年水温 {temp}° 偏高，建议分批赎回 40% 锁定大额复利。"
        elif profit_pct >= stop_line and temp is not None and temp >= 68:
            sell_pct = 25
            trigger = "达目标止盈线"
            advice = f"盈利 {profit_pct:+.1f}% 已达止盈线（{stop_line:.0f}%）且水温 {temp}° 偏高，建议先卖出 25% 落袋为安。"
        elif profit_pct >= max(12.0, stop_line * 0.6) and abs(dd_1y) >= trailing_dd and temp is not None and temp >= 65:
            sell_pct = 20
            trigger = "触发移动回撤止盈"
            advice = f"已有可观浮盈（{profit_pct:+.1f}%）且较年内高点回撤 {abs(dd_1y):.1f}%（超 {trailing_dd:.0f}% 阈值），建议减仓 20% 保护利润。"
        elif is_high_vol and weight_pct > max_sector_w + 2.0 and profit_pct > 3.0:
            sell_pct = 25
            trigger = "单行业超配减仓"
            advice = (
                f"高波动行业占比 {weight_pct:.1f}% 已超护栏（{max_sector_w:.0f}%），但因近 7 天有买入，建议先等持有满 7 天后再分批减仓 25%，避开 1.5% 惩罚性赎回费。"
                if fee_risk
                else f"高波动行业占比 {weight_pct:.1f}% 超出护栏（{max_sector_w:.0f}%），趁盈利减仓 25% 回归均衡。"
            )

        if sell_pct > 0:
            est_amt = round(curr_amt * (sell_pct / 100.0) / 10.0) * 10.0
            sell_items.append(
                {
                    "fund_code": h["fund_code"],
                    "fund_name": h["fund_name"],
                    "category": h["category"],
                    "profit_pct": profit_pct,
                    "temperature": temp,
                    "trigger": trigger,
                    "suggest_sell_pct": sell_pct,
                    "suggest_sell_amount": round(est_amt, 2),
                    "has_7d_fee_risk": fee_risk,
                    "fee_warning": "近7天有买入：请仅赎回持有满7天的旧份额，避开1.5%惩罚费！" if fee_risk else "无近7天买入记录，可按计划安全分批赎回",
                    "advice": advice,
                }
            )

    summary = (
        f"当前有 {len(sell_items)} 只持仓触发止盈/风控减仓信号，建议在 14:30 后分批落袋。"
        if sell_items
        else "当前暂无持仓触发止盈或风控卖出条件，安心持有、严守复利纪律即可。"
    )
    return {"items": sell_items, "summary": summary}


def compute_stress_test(
    enriched_holdings: list[dict[str, Any]],
    risk_tolerance_pct: float = 20.0,
) -> dict[str, Any]:
    """Estimate portfolio drawdown under -15% correction and -25% bear crash based on asset-class betas."""
    betas = {
        "A股宽基": 1.0,
        "行业主题": 1.35,
        "海外QDII": 0.85,
        "红利稳健": 0.65,
        "黄金商品": -0.15,
        "固收债基": -0.08,
        "混合/待确认": 1.0,
    }
    total_amt = sum(max(0.0, float(h.get("current_amount", 0.0))) for h in enriched_holdings)
    if total_amt <= 0:
        return {"scenarios": [], "fits_tolerance": True, "verdict": "暂无持仓可测算。"}

    weighted_beta = sum(
        float(h.get("current_amount", 0.0)) * betas.get(h.get("category", "A股宽基"), 1.0)
        for h in enriched_holdings
    ) / total_amt

    s15_pct = round(-15.0 * weighted_beta, 1)
    s25_pct = round(-25.0 * weighted_beta, 1)
    s15_amt = round(total_amt * s15_pct / 100.0, 2)
    s25_amt = round(total_amt * s25_pct / 100.0, 2)
    fits = abs(s25_pct) <= risk_tolerance_pct

    verdict = (
        f"你的组合波动约是大盘的 {weighted_beta:.2f} 倍（比大盘{'大' if weighted_beta >= 1 else '小'} {abs(weighted_beta - 1) * 100:.0f}%）："
        + (
            f"即使大盘暴跌 25%，预计约亏 {s25_pct}%（{s25_amt:+,.0f} 元），仍在你的承受线（-{risk_tolerance_pct:.0f}%）内，抗跌性过关。"
            if fits
            else f"如果大盘暴跌 25%，预计约亏 {s25_pct}%（{s25_amt:+,.0f} 元），已超出你的 -{risk_tolerance_pct:.0f}% 承受线，需要补配红利/黄金/国债来降波动。"
        )
    )
    return {
        "weighted_beta": round(weighted_beta, 2),
        "risk_tolerance_pct": risk_tolerance_pct,
        "fits_tolerance": fits,
        "verdict": verdict,
        "scenarios": [
            {"label": "中度回调（大盘 -15%）", "est_pct": s15_pct, "est_amount": s15_amt},
            {"label": "极端熊市（大盘 -25%）", "est_pct": s25_pct, "est_amount": s25_amt},
        ],
    }


def build_unified_today_plan(
    action_plan: dict[str, Any],
    sell_plan: dict[str, Any],
    diagnosis: dict[str, Any],
    trading_window: dict[str, Any],
) -> dict[str, Any]:
    """Combine sells, sold-proceeds routing, defensive ballast gap, and regular buys into ONE beginner checklist."""
    sell_items = sell_plan.get("items", [])
    buy_items = [it for it in action_plan.get("items", []) if float(it.get("suggested_amount", 0.0)) > 0]
    defensive_gap_cash = float(action_plan.get("defensive_gap_cash", 0.0))
    reserve_cash = float(action_plan.get("reserve_cash", 0.0))

    ready_sells = [s for s in sell_items if not s.get("has_7d_fee_risk")]
    wait_7d_sells = [s for s in sell_items if s.get("has_7d_fee_risk")]
    sell_proceeds_total = round(sum(float(s.get("suggest_sell_amount", 0.0)) for s in ready_sells), 2)

    steps: list[dict[str, Any]] = []
    if ready_sells:
        sell_desc = "、".join(
            f"{s['fund_name']}（{s['fund_code']}）约 ¥{s['suggest_sell_amount']:,.0f}" for s in ready_sells
        )
        steps.append({
            "kind": "sell",
            "badge": "第 1 步 · 先落袋减仓",
            "title": f"分批卖出 {len(ready_sells)} 只达标/超配基金，预计回笼 ¥{sell_proceeds_total:,.0f}",
            "detail": f"建议在 14:30–14:55 打开支付宝赎回：{sell_desc}。",
            "tone": "risk",
        })
    if wait_7d_sells:
        wait_desc = "、".join(f"{s['fund_name']}（{s['fund_code']}）" for s in wait_7d_sells)
        steps.append({
            "kind": "wait_7d",
            "badge": "费率避坑",
            "title": f"{len(wait_7d_sells)} 只超配基金未满 7 天，今天先不卖",
            "detail": f"{wait_desc} 存在近 7 天新买份额，现在卖会被收 1.5% 惩罚性手续费，等满 7 天后再分批减仓。",
            "tone": "caution",
        })

    if sell_proceeds_total > 0:
        if diagnosis.get("is_missing_defensive"):
            to_def = round(sell_proceeds_total * 0.6 / 10.0) * 10.0
            to_cash = round(sell_proceeds_total - to_def, 2)
            opts = " / ".join(
                f"{o['fund_name']}({o['fund_code']})" for o in diagnosis.get("missing_ballast_options", [])[:2]
            )
            steps.append({
                "kind": "proceeds",
                "badge": "回笼资金去向",
                "title": f"卖出的 ¥{sell_proceeds_total:,.0f} 别闲着，也别追高",
                "detail": f"你的组合缺少防守资产：建议资金到账后将 60%（约 ¥{to_def:,.0f}）分批转入压舱基金（如 {opts or '国债/黄金/红利'}），剩余 ¥{to_cash:,.0f} 放余额宝作低位弹药库。",
                "tone": "opportunity",
            })
        else:
            steps.append({
                "kind": "proceeds",
                "badge": "回笼资金去向",
                "title": f"卖出的 ¥{sell_proceeds_total:,.0f} 存入余额宝作低位弹药库",
                "detail": "切勿当天追涨买回；等后续持仓或观察池出现 3 年水温 <35° 的低位机会时，分 3 个月慢慢买回。",
                "tone": "good",
            })

    if defensive_gap_cash >= 10:
        opts = "、".join(
            f"{o['fund_name']}({o['fund_code']})" for o in diagnosis.get("missing_ballast_options", [])[:3]
        )
        steps.append({
            "kind": "defensive_fill",
            "badge": "补齐防守短板",
            "title": f"本期预算优先留出 ¥{defensive_gap_cash:,.0f} 补配压舱资产",
            "detail": f"当前科技占比 {diagnosis['tech_high_vol_weight_pct']}% 且防守资产仅 {diagnosis['defensive_weight_pct']}%，建议在支付宝新增 1 只稳健压舱基金（参考：{opts or '国债/黄金/红利'}）。",
            "tone": "opportunity",
        })

    if buy_items:
        buy_desc = "、".join(
            f"{b['fund_name']}（{b['fund_code']}）¥{b['suggested_amount']:,.0f}" for b in buy_items[:4]
        )
        steps.append({
            "kind": "buy",
            "badge": "本期定投买入",
            "title": f"现有持仓按低位优先共买 ¥{action_plan.get('total_allocated', 0):,.0f}",
            "detail": f"支付宝下单明细：{buy_desc}" + (f"；另留 ¥{reserve_cash:,.0f} 现金待低位。" if reserve_cash >= 10 and defensive_gap_cash == 0 else "。"),
            "tone": "good",
        })

    if not steps:
        steps.append({
            "kind": "hold",
            "badge": "今日无需折腾",
            "title": "安心持有，管住手就是最好的操作",
            "detail": "当前没有触发止盈，也没有急需补仓的低位缺口，等下一次定投日再来查看即可。",
            "tone": "neutral",
        })

    timing_hint = (
        "现在正处于 14:30–15:00 尾盘决策窗，确认无误可直接去支付宝执行。"
        if trading_window.get("is_decision_window")
        else (
            "建议等到交易日 14:30–14:55 再去支付宝统一下单，既能看清当天涨跌又不误 15:00 截止。"
            if trading_window.get("phase") != "after_hours"
            else "今日已过 15:00 截止，可先记下清单，明早或明天 14:30 后再执行。"
        )
    )

    return {
        "headline": f"今天只需关注这 {len(steps)} 件事（{diagnosis.get('health_grade', '组合体检')} · {diagnosis.get('health_score', 0)}分）",
        "timing_hint": timing_hint,
        "sell_proceeds_total": sell_proceeds_total,
        "defensive_fill_amount": defensive_gap_cash,
        "steps": steps,
    }


# ----------------------------------------------------------------------
# 4C. Full-Market 18-Sector ETF Smart-Money Hotboard & Macro ERP Thermometer
# ----------------------------------------------------------------------
def compute_market_sector_hotboard(
    quotes: dict[str, dict[str, Any]],
    histories: dict[str, list[dict[str, Any]]],
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Build full-market 18-sector ETF momentum, intraday-projected volume surge, and 3Y water-level board."""
    progress = intraday_trading_progress(now)
    is_intraday = progress < 0.99
    rows: list[dict[str, Any]] = []

    for spec in MARKET_SECTOR_ETFS:
        code = spec["etf_code"]
        sym = f"{spec['etf_market']}{code}"
        q = quotes.get(sym)
        hist = histories.get(code, [])
        closes = [h["close"] for h in hist if h.get("close", 0) > 0]
        hist_tos = [h.get("turnover", 0.0) / 1e8 for h in hist[-21:-1] if h.get("turnover", 0) > 0]
        avg_to_20 = float(np.mean(hist_tos)) if hist_tos else 0.0

        using_live = bool(q and q.get("turnover_yi", 0) > 0)
        live_to = q["turnover_yi"] if using_live else (hist[-1]["turnover"] / 1e8 if hist else 0.0)
        proj_to = (live_to / progress) if (using_live and is_intraday) else live_to
        vol_ratio = round(proj_to / avg_to_20, 2) if avg_to_20 > 0 else 1.0

        price = q["price"] if q and q.get("price", 0) > 0 else (closes[-1] if closes else 0.0)
        chg_1d = q["change_pct"] if q else (hist[-1].get("change_pct", 0.0) if hist else 0.0)
        ret_5d = round(((price - closes[-6]) / closes[-6]) * 100.0, 2) if len(closes) >= 6 and price > 0 else 0.0
        ret_20d = round(((price - closes[-21]) / closes[-21]) * 100.0, 2) if len(closes) >= 21 and price > 0 else 0.0

        cat = "黄金商品" if "黄金" in spec["sector"] else ("红利稳健" if "红利" in spec["sector"] else "行业主题")
        m = compute_etf_metrics(hist, q, cat)
        temp = m["temperature"]

        if vol_ratio >= 1.5 and chg_1d > 0:
            tag, tone = "资金放量主攻", "opportunity"
        elif vol_ratio >= 1.5 and chg_1d <= 0:
            tag, tone = "放量低吸异动", "good"
        elif temp is not None and temp < 32:
            tag, tone = "3年低位蹲坑", "opportunity"
        elif ret_20d >= 8.0 and (temp is not None and temp >= 75):
            tag, tone = "连涨偏热防追高", "risk"
        elif ret_5d >= 3.0:
            tag, tone = "短线强势主线", "good"
        else:
            tag, tone = "常态轮动", "neutral"

        rows.append(
            {
                "etf_code": code,
                "symbol": sym,
                "name": spec["name"],
                "sector": spec["sector"],
                "alipay_code": spec["alipay_code"],
                "alipay_name": spec["alipay_name"],
                "price": round(price, 4),
                "change_1d_pct": round(chg_1d, 2),
                "return_5d_pct": ret_5d,
                "return_20d_pct": ret_20d,
                "turnover_yi": round(live_to, 2),
                "projected_turnover_yi": round(proj_to, 2),
                "volume_ratio": vol_ratio,
                "temperature": temp,
                "tag": tag,
                "tone": tone,
            }
        )
    return rows


def compute_erp_thermometer(raw_erp: dict[str, Any]) -> dict[str, Any]:
    """Compute Equity Risk Premium (1/PE - 10Y Bond Yield) to gauge macro stock vs bond attractiveness."""
    pe = float(raw_erp.get("csi300_pe", 0.0))
    div_y = float(raw_erp.get("csi300_div_yield_pct", 0.0))
    bond_y = float(raw_erp.get("bond_10y_yield_pct", 1.80))
    if pe <= 0:
        return {
            "available": False,
            "erp_pct": None,
            "zone": "宏观估值待同步",
            "tone": "neutral",
            "advice": "暂未获取到最新沪深300市盈率，稍后刷新重试。",
            **raw_erp,
        }

    earnings_yield = (1.0 / pe) * 100.0
    erp = round(earnings_yield - bond_y, 2)
    div_spread = round(div_y - bond_y, 2)

    if erp >= 5.5:
        zone, tone = "股票非常划算·黄金布局区", "opportunity"
        advice = f"买沪深300的盈利回报（{earnings_yield:.2f}%）比存 10 年国债（{bond_y:.2f}%）高出 {erp:.2f}%，股票中长期性价比极高，适合坚持分批定投。"
    elif erp >= 4.2:
        zone, tone = "股票较划算·适合稳步买", "good"
        advice = f"股票比国债多赚 {erp:.2f}%（且沪深300股息率 {div_y:.2f}% 比国债高 {div_spread:+.2f}%），股市整体处于舒适布局区间。"
    elif erp >= 2.8:
        zone, tone = "股债均衡·按计划配置", "neutral"
        advice = f"股票比国债多赚 {erp:.2f}%，股市不贵也不极端便宜，保持股债黄金均衡配置即可。"
    else:
        zone, tone = "股票偏贵·重视防守止盈", "risk"
        advice = f"股票相比国债的超额回报降至 {erp:.2f}%，切忌追高，重点做好分批止盈与国债防守。"

    return {
        "available": True,
        "earnings_yield_pct": round(earnings_yield, 2),
        "erp_pct": erp,
        "dividend_spread_pct": div_spread,
        "zone": zone,
        "tone": tone,
        "advice": advice,
        **raw_erp,
    }


# ----------------------------------------------------------------------
# 5. Correlation matrix & risk-parity suggestion
# ----------------------------------------------------------------------
def compute_correlation_and_risk_parity(
    holdings: list[dict[str, Any]],
    etf_histories: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    series_map: dict[str, dict[str, float]] = {}
    labels: list[dict[str, str]] = []

    for h in holdings:
        if h.get("mapping_status") == "unmapped" or not h.get("etf_code"):
            continue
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
    corr = np.nan_to_num(np.corrcoef(mat), nan=0.0)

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
# 6. Financial News Sentiment & Category Matcher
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
    "行业主题": ["芯片", "半导体", "人工智能", "AI", "算力", "医药", "创新药", "白酒", "消费", "新能源", "汽车", "机器人", "军工", "有色"],
    "黄金商品": ["黄金", "金价", "COMEX", "贵金属", "避险", "美联储", "美元", "地缘", "央行购金"],
    "固收债基": ["国债", "债市", "债券", "收益率", "利率", "LPR", "MLF", "降息", "降准", "央行", "逆回购"],
}


def classify_news_items(
    raw_items: list[dict[str, Any]],
    user_categories: set[str] | None = None,
) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items):
        text = f"{item.get('title', '')} {item.get('content', '')}"
        bull_hits = [kw for kw in BULLISH_KEYWORDS if kw in text]
        bear_hits = [kw for kw in BEARISH_KEYWORDS if kw in text]

        score = len(bull_hits) - len(bear_hits)
        if score > 0:
            sentiment, sentiment_label = "bullish", "利好"
        elif score < 0:
            sentiment, sentiment_label = "bearish", "利空"
        else:
            sentiment, sentiment_label = "neutral", "中性"

        matched_cats = [cat for cat, kws in CATEGORY_KEYWORDS.items() if any(kw in text for kw in kws)]
        if not matched_cats:
            matched_cats = ["宏观综合"]

        relates_to_portfolio = bool(user_categories and any(c in user_categories for c in matched_cats))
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
# 7. Alipay 15:00 cutoff / 14:30 decision window & 7-day fee check
# ----------------------------------------------------------------------
def get_alipay_trading_window(now: datetime | None = None) -> dict[str, Any]:
    dt = now or datetime.now()
    weekday = dt.weekday()
    is_weekend = weekday >= 5
    minutes_now = dt.hour * 60 + dt.minute
    cutoff_min = 15 * 60
    window_start = 14 * 60 + 30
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


def has_recent_7d_buy(
    transactions: list[dict[str, Any]],
    today: date | None = None,
    first_buy_date: str = "",
) -> bool:
    ref = today or date.today()
    for tx in transactions:
        if tx.get("tx_type") != "buy":
            continue
        try:
            td = date.fromisoformat(str(tx.get("tx_date", ""))[:10])
            if 0 <= (ref - td).days < 7:
                return True
        except ValueError:
            continue
    if not transactions and first_buy_date:
        try:
            fd = date.fromisoformat(str(first_buy_date)[:10])
            if 0 <= (ref - fd).days < 7:
                return True
        except ValueError:
            pass
    return False


def apply_template_weights_to_holdings(
    holdings: list[dict[str, Any]], template_key: str
) -> dict[str, float]:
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


# ----------------------------------------------------------------------
# 8. Losing-Position Recovery & Cost-Averaging Clinic (V5)
# ----------------------------------------------------------------------
def compute_recovery_plan(
    enriched_holdings: list[dict[str, Any]],
    plan_config: dict[str, Any],
) -> dict[str, Any]:
    """Compute breakeven rise needed, safe averaging-down simulations, and rational recovery guidance for underwater holdings."""
    max_sector_w = float(plan_config.get("max_sector_weight_pct", 15.0))
    total_portfolio = sum(max(0.0, float(h.get("current_amount", 0.0))) for h in enriched_holdings)
    total_cost_all = sum(max(0.0, float(h.get("cost_amount", 0.0))) for h in enriched_holdings)

    items: list[dict[str, Any]] = []
    for h in enriched_holdings:
        cost = float(h.get("cost_amount") or 0.0)
        curr = float(h.get("current_amount") or 0.0)
        if cost <= 0 or curr <= 0 or curr >= cost - 0.01:
            continue

        loss_amt = round(curr - cost, 2)
        loss_pct = round((curr / cost - 1.0) * 100.0, 2)
        need_rise_pct = round((cost / curr - 1.0) * 100.0, 2)
        shares = float(h.get("shares") or 0.0)
        cost_nav = float(h.get("cost_nav") or 0.0)
        nav_price = float(h.get("nav_price") or 0.0)
        if cost_nav <= 0 and shares > 0:
            cost_nav = round(cost / shares, 4)
        if nav_price <= 0 and shares > 0:
            nav_price = round(curr / shares, 4)

        temp = h.get("metrics", {}).get("temperature")
        weight_pct = float(h.get("weight_pct") or 0.0)
        is_high_vol = h.get("category") in HIGH_VOLATILITY_CATEGORIES

        # Simulate 3 practical averaging-down tiers
        sim_tiers: list[dict[str, Any]] = []
        for add_amt in (1000.0, 2000.0, 5000.0):
            new_cost = cost + add_amt
            new_curr = curr + add_amt
            new_loss_pct = round((new_curr / new_cost - 1.0) * 100.0, 2)
            new_need_rise = round((new_cost / new_curr - 1.0) * 100.0, 2)
            new_cost_nav = (
                round(new_cost / (shares + add_amt / nav_price), 4)
                if shares > 0 and nav_price > 0
                else None
            )
            post_w = round(new_curr / max(1.0, total_portfolio + add_amt) * 100.0, 1)
            breaches_cap = is_high_vol and post_w > max_sector_w
            sim_tiers.append(
                {
                    "add_amount": add_amt,
                    "new_cost_nav": new_cost_nav,
                    "new_loss_pct": new_loss_pct,
                    "new_need_rise_pct": new_need_rise,
                    "saved_rise_pct": round(need_rise_pct - new_need_rise, 2),
                    "post_weight_pct": post_w,
                    "breaches_sector_cap": breaches_cap,
                }
            )

        # Rational recovery triage — NEVER blindly tell a trapped beginner to average down!
        if h.get("mapping_status") == "unmapped" or temp is None:
            tag, tone = "先确认关联ETF再决策", "caution"
            advice = "该基金尚未绑定对应场内 ETF，无法评估近 3 年水位，建议先点「编辑」关联后再决定是否补仓。"
            allow_avg = False
        elif is_high_vol and weight_pct >= max_sector_w:
            tag, tone = "严禁盲目补仓·逢反弹减重仓", "risk"
            advice = (
                f"当前浮亏 {loss_pct:.1f}%（死拿需涨 +{need_rise_pct:.1f}% 回本），但该行业基金占比已达 {weight_pct:.1f}%（超出 {max_sector_w:.0f}% 护栏）。"
                "此时为了回本硬补仓只会越套越重！建议管住手，等反弹缩亏时先降仓位，用新资金补配国债/黄金/宽基平衡组合。"
            )
            allow_avg = False
        elif temp >= 55.0:
            tag, tone = "当前水温不低·暂停补仓观望", "caution"
            advice = (
                f"虽然浮亏 {loss_pct:.1f}%，但近 3 年水温仍在 {temp}°（未跌进便宜区），说明之前大概率买在了阶段高位。"
                "先按兵不动，等水温跌破 40° 或再跌 8%–10% 时再考虑小额分批摊薄。"
            )
            allow_avg = False
        elif temp < 40.0:
            tag, tone = "低位可分批网格补仓", "opportunity"
            advice = (
                f"3 年水温已跌至 {temp}° 便宜区且仓位（{weight_pct:.1f}%）可控！死拿需涨 +{need_rise_pct:.1f}% 回本；"
                "建议把补仓资金分成 3 批，每跌 5%–8% 补一批（同时确保补后不超行业上限），能明显拉低成本加快回本。"
            )
            allow_avg = True
        else:
            tag, tone = "耐心持有·随定投平滑成本", "good"
            advice = (
                f"当前浮亏 {loss_pct:.1f}%（需涨 +{need_rise_pct:.1f}% 回本），3 年水温 {temp}° 处于中性区。"
                "无需焦虑割肉，也无需急着大额重补，跟着每月正常定投节奏慢慢拉低均价即可。"
            )
            allow_avg = True

        items.append(
            {
                "fund_code": h["fund_code"],
                "fund_name": h["fund_name"],
                "category": h["category"],
                "cost_amount": round(cost, 2),
                "current_amount": round(curr, 2),
                "shares": round(shares, 4),
                "cost_nav": round(cost_nav, 4),
                "nav_price": round(nav_price, 4),
                "loss_amount": loss_amt,
                "loss_pct": loss_pct,
                "need_rise_pct": need_rise_pct,
                "temperature": temp,
                "weight_pct": weight_pct,
                "allow_averaging": allow_avg,
                "strategy_tag": tag,
                "strategy_tone": tone,
                "advice": advice,
                "simulations": sim_tiers,
            }
        )

    total_loss_items = round(sum(i["loss_amount"] for i in items), 2)
    portfolio_underwater = total_portfolio > 0 and total_portfolio < total_cost_all - 0.01
    portfolio_need_rise = (
        round((total_cost_all / total_portfolio - 1.0) * 100.0, 2) if portfolio_underwater else 0.0
    )

    if not items:
        summary = "当前所有持仓均处于浮盈状态，暂无套牢回本压力，继续严守止盈与定投纪律即可。"
    elif portfolio_underwater:
        summary = (
            f"当前有 {len(items)} 只基金浮亏（合计 {total_loss_items:+,.2f} 元），整体组合距回本还需上涨 +{portfolio_need_rise:.2f}%。"
            "请按下方每只基金的 3 年水温与仓位红线科学解套，切忌盲目梭哈接飞刀！"
        )
    else:
        summary = (
            f"整体组合已盈利，但仍有 {len(items)} 只单只基金浮亏（合计 {total_loss_items:+,.2f} 元）；"
            "下方已为你测算好各自的死拿回本涨幅与分批补仓效果。"
        )

    return {
        "losing_count": len(items),
        "total_loss_amount": total_loss_items,
        "portfolio_underwater": portfolio_underwater,
        "portfolio_need_rise_pct": portfolio_need_rise,
        "summary": summary,
        "items": sorted(items, key=lambda x: x["loss_amount"]),
    }


# ----------------------------------------------------------------------
# 9. Historical 3-Year Strategy Backtest Sandbox (Zero Look-Ahead Bias, V5)
# ----------------------------------------------------------------------
def compute_strategy_backtest(
    enriched_holdings: list[dict[str, Any]],
    histories: dict[str, list[dict[str, Any]]],
    monthly_budget: float = 3000.0,
    stop_profit_pct: float = 25.0,
) -> dict[str, Any]:
    """Backtest Plain DCA vs 3Y-Temperature Weighted DCA vs Temperature + Staged Take-Profit on the user's real portfolio."""
    mapped = [
        h for h in enriched_holdings
        if h.get("mapping_status") != "unmapped" and h.get("etf_code") and len(histories.get(h["etf_code"], [])) >= 90
    ]
    if not mapped:
        return {
            "available": False,
            "reason": "当前持仓缺少足够的历史行情数据（至少需 90 个交易日），请先录入并确认关联场内 ETF。",
            "strategies": [],
            "curve": [],
        }

    # Build aligned date series across mapped holdings
    price_maps: dict[str, dict[str, float]] = {}
    for h in mapped:
        code = h["fund_code"]
        hist = histories.get(h["etf_code"], [])
        price_maps[code] = {row["date"]: float(row["close"]) for row in hist if float(row.get("close", 0)) > 0}

    common_dates = sorted(set.intersection(*(set(m.keys()) for m in price_maps.values())))
    if len(common_dates) < 90:
        return {
            "available": False,
            "reason": f"各持仓重叠的历史交易日仅 {len(common_dates)} 天（不足 90 天），暂无法做跨资产回测。",
            "strategies": [],
            "curve": [],
        }

    # Normalize target weights
    w_sum = sum(max(0.0, float(h.get("target_weight", 0.0))) for h in mapped)
    weights = {
        h["fund_code"]: (float(h.get("target_weight", 0.0)) / w_sum if w_sum > 0 else 1.0 / len(mapped))
        for h in mapped
    }
    is_bond_map = {h["fund_code"]: (h.get("category") == "固收债基") for h in mapped}
    codes = [h["fund_code"] for h in mapped]

    # Start investing after 60-day warmup window so temperature has valid lookback with ZERO look-ahead bias
    warmup = 60
    sim_dates = common_dates[warmup:]
    if len(sim_dates) < 30:
        return {
            "available": False,
            "reason": "有效回测窗口不足 30 个交易日，暂无法生成对比曲线。",
            "strategies": [],
            "curve": [],
        }

    budget = max(100.0, float(monthly_budget))
    stop_line = max(5.0, float(stop_profit_pct))

    # State for 3 strategies: plain, temp, rebal (using time-weighted unit NAV for exact max drawdown!)
    def _init_state() -> dict[str, Any]:
        return {
            "shares": {c: 0.0 for c in codes},
            "cost_by_code": {c: 0.0 for c in codes},
            "cash": 0.0,
            "total_contributed": 0.0,
            "nav_units": 0.0,
            "unit_nav": 1.0,
            "peak_nav": 1.0,
            "max_dd_pct": 0.0,
            "ret_series": [],
        }

    st_plain = _init_state()
    st_temp = _init_state()
    st_rebal = _init_state()

    def _rolling_temp(code: str, full_idx: int) -> float:
        window_dates = common_dates[max(0, full_idx - 500) : full_idx + 1]
        pxs = [price_maps[code][d] for d in window_dates]
        cur = pxs[-1]
        pct_rank = sum(1 for p in pxs if p <= cur) / len(pxs) * 100.0
        ma_win = pxs[-120:] if len(pxs) >= 120 else pxs
        ma120 = sum(ma_win) / len(ma_win)
        bias = (cur / ma120 - 1.0) * 100.0 if ma120 > 0 else 0.0
        bias_score = max(0.0, min(100.0, 50.0 + bias * 2.0))
        return round(0.7 * pct_rank + 0.3 * bias_score, 1)

    for step_idx, dt in enumerate(sim_dates):
        full_idx = warmup + step_idx
        prices_today = {c: price_maps[c][dt] for c in codes}

        # Monthly payday every 21 trading days
        if step_idx % 21 == 0:
            # First mark unit_nav to today's open/pre-deposit equity before issuing new nav_units for deposit!
            for st in (st_plain, st_temp, st_rebal):
                if st["nav_units"] > 0:
                    pre_eq = st["cash"] + sum(st["shares"][c] * prices_today[c] for c in codes)
                    st["unit_nav"] = pre_eq / st["nav_units"]
                st["nav_units"] += budget / max(1e-6, st["unit_nav"])

            # 1) Plain DCA: blindly invest budget by target weights
            st_plain["total_contributed"] += budget
            for c in codes:
                alloc = budget * weights[c]
                st_plain["shares"][c] += alloc / prices_today[c]
                st_plain["cost_by_code"][c] += alloc

            # Compute zero-lookahead historical temperatures today
            temps_today = {c: _rolling_temp(c, full_idx) for c in codes}

            # 2) & 3) Temp-weighted DCA & Rebal DCA
            for st, enable_tp in ((st_temp, False), (st_rebal, True)):
                st["total_contributed"] += budget
                st["cash"] += budget

                # Optional staged take-profit before allocating new cash
                if enable_tp:
                    for c in codes:
                        if is_bond_map[c]:
                            continue
                        val_c = st["shares"][c] * prices_today[c]
                        cost_c = st["cost_by_code"][c]
                        if cost_c > 100 and val_c > 0:
                            prof_pct = (val_c / cost_c - 1.0) * 100.0
                            if prof_pct >= stop_line and temps_today[c] >= 72.0:
                                sell_sh = st["shares"][c] * 0.25
                                st["shares"][c] -= sell_sh
                                st["cost_by_code"][c] *= 0.75
                                st["cash"] += sell_sh * prices_today[c]

                # Calculate desired buy per asset using temperature multiplier
                desired: dict[str, float] = {}
                for c in codes:
                    t = temps_today[c]
                    if is_bond_map[c]:
                        mult = 1.0
                    elif t < 35.0:
                        mult = 1.4
                    elif t < 68.0:
                        mult = 1.0
                    elif t < 78.0:
                        mult = 0.4
                    else:
                        mult = 0.0
                    desired[c] = budget * weights[c] * mult

                # Deploy extra accumulated cash reserve when cheap opportunities (<35°) appear
                cheap_codes = [c for c in codes if not is_bond_map[c] and temps_today[c] < 35.0]
                des_sum = sum(desired.values())
                if cheap_codes and st["cash"] > des_sum + budget * 0.5:
                    extra_deploy = min((st["cash"] - des_sum) * 0.35, budget * 0.8)
                    cheap_w = sum(weights[c] for c in cheap_codes) or 1.0
                    for c in cheap_codes:
                        desired[c] += extra_deploy * (weights[c] / cheap_w)
                    des_sum = sum(desired.values())

                spend_scale = min(1.0, st["cash"] / des_sum) if des_sum > 0 else 0.0
                for c in codes:
                    buy_amt = desired[c] * spend_scale
                    if buy_amt > 0:
                        st["shares"][c] += buy_amt / prices_today[c]
                        st["cost_by_code"][c] += buy_amt
                        st["cash"] -= buy_amt

        # Mark-to-market daily return % & true time-weighted unit-NAV max drawdown (unaffected by new deposits!)
        for st in (st_plain, st_temp, st_rebal):
            eq = st["cash"] + sum(st["shares"][c] * prices_today[c] for c in codes)
            contrib = max(1.0, st["total_contributed"])
            ret_pct = round((eq / contrib - 1.0) * 100.0, 2)
            st["ret_series"].append(ret_pct)
            if st["nav_units"] > 0:
                st["unit_nav"] = eq / st["nav_units"]
                if st["unit_nav"] > st["peak_nav"]:
                    st["peak_nav"] = st["unit_nav"]
                if st["peak_nav"] > 0:
                    dd = (st["unit_nav"] / st["peak_nav"] - 1.0) * 100.0
                    if dd < st["max_dd_pct"]:
                        st["max_dd_pct"] = dd

    years = max(0.25, len(sim_dates) / 242.0)

    def _summarize(key: str, name: str, st: dict[str, Any]) -> dict[str, Any]:
        last_px = {c: price_maps[c][sim_dates[-1]] for c in codes}
        final_val = round(st["cash"] + sum(st["shares"][c] * last_px[c] for c in codes), 2)
        contrib = round(st["total_contributed"], 2)
        tot_ret = round((final_val / max(1.0, contrib) - 1.0) * 100.0, 2)
        # Approximate CAGR on average capital deployed (~half duration for DCA)
        eff_years = max(0.25, years * 0.55)
        ann = round(((max(0.01, final_val / max(1.0, contrib))) ** (1.0 / eff_years) - 1.0) * 100.0, 2)
        return {
            "key": key,
            "name": name,
            "total_invested": contrib,
            "final_value": final_val,
            "profit": round(final_val - contrib, 2),
            "total_return_pct": tot_ret,
            "est_annualized_pct": ann,
            "max_drawdown_pct": round(st["max_dd_pct"], 2),
            "ending_cash": round(st["cash"], 2),
        }

    s_plain = _summarize("plain_dca", "普通定期定投（不管贵贱）", st_plain)
    s_temp = _summarize("temp_dca", "复利罗盘 · 3年水温加权定投", st_temp)
    s_rebal = _summarize("rebal_dca", "水温定投 + 达标分批止盈", st_rebal)

    # Downsample curve cleanly to ~100 points for snappy ECharts
    stride = max(1, len(sim_dates) // 100)
    curve = [
        {
            "date": sim_dates[i],
            "plain_ret_pct": st_plain["ret_series"][i],
            "temp_ret_pct": st_temp["ret_series"][i],
            "rebal_ret_pct": st_rebal["ret_series"][i],
        }
        for i in range(0, len(sim_dates), stride)
    ]
    if curve[-1]["date"] != sim_dates[-1]:
        curve.append(
            {
                "date": sim_dates[-1],
                "plain_ret_pct": st_plain["ret_series"][-1],
                "temp_ret_pct": st_temp["ret_series"][-1],
                "rebal_ret_pct": st_rebal["ret_series"][-1],
            }
        )

    best_ret = max((s_plain, s_temp, s_rebal), key=lambda x: x["total_return_pct"])
    best_dd = max((s_plain, s_temp, s_rebal), key=lambda x: x["max_drawdown_pct"])  # least negative
    verdict = (
        f"基于你当前 {len(mapped)} 只持仓过去 {len(sim_dates)} 个交易日（{sim_dates[0]} ~ {sim_dates[-1]}）真实行情回测："
        f"收益最高为「{best_ret['name']}」（累计 {best_ret['total_return_pct']:+.2f}%），"
        f"回撤控制最稳为「{best_dd['name']}」（最大回撤 {best_dd['max_drawdown_pct']:.2f}%）。"
        f"与无脑定投相比，水温+止盈纪律在回撤端差值为 {s_rebal['max_drawdown_pct'] - s_plain['max_drawdown_pct']:+.2f}%（正数表示更抗跌）。"
    )

    return {
        "available": True,
        "start_date": sim_dates[0],
        "end_date": sim_dates[-1],
        "trading_days": len(sim_dates),
        "monthly_budget": budget,
        "stop_profit_pct": stop_line,
        "verdict": verdict,
        "strategies": [s_plain, s_temp, s_rebal],
        "curve": curve,
    }
