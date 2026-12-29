"""FastAPI entrypoint for Compound Compass V5 (Alipay Off-Market ETF Desktop Workbench)."""

from __future__ import annotations

import logging
import threading
import time
from datetime import date, datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .catalog import (
    CATALOG_BY_CODE,
    MARKET_SECTOR_ETFS,
    NATIONAL_TEAM_ETFS,
    PORTFOLIO_TEMPLATES,
    RISK_PROFILES,
    infer_etf_market,
)
from .db import Database, db as default_db, get_frontend_dist_dir
from .services.ai_copilot import PROVIDER_PRESETS, ai_service
from .services.analytics import (
    apply_template_weights_to_holdings,
    build_unified_today_plan,
    calculate_xirr,
    classify_news_items,
    compute_correlation_and_risk_parity,
    compute_erp_thermometer,
    compute_etf_metrics,
    compute_market_sector_hotboard,
    compute_portfolio_diagnosis,
    compute_recovery_plan,
    compute_smart_money_radar,
    compute_strategy_backtest,
    compute_stress_test,
    generate_dca_action_plan,
    generate_sell_action_plan,
    get_alipay_trading_window,
    has_recent_7d_buy,
)
from .services.market_data import MarketDataService, market_service as default_market
from .services.notifier import (
    NOTIFY_CHANNELS,
    format_today_plan_message,
    mask_webhook_url,
    send_webhook_notification,
    validate_webhook_url,
)
from .services.screenshot_ocr import run_windows_ocr_on_base64

APP_VERSION = "5.0.0"
logger = logging.getLogger(__name__)


# ----------------------------------------------------------------------
# Request Schemas
# ----------------------------------------------------------------------
class HoldingInput(BaseModel):
    fund_code: str = Field(..., min_length=6, max_length=6)
    fund_name: str | None = None
    category: str | None = None
    share_class: str | None = None
    etf_code: str | None = None
    etf_market: str | None = None
    etf_name: str | None = None
    index_code: str | None = None
    index_name: str | None = None
    is_qdii: bool | None = None
    cost_amount: float = Field(default=0.0, ge=0)
    current_amount: float = Field(default=0.0, ge=0)
    shares: float = Field(default=0.0, ge=0)
    cost_nav: float = Field(default=0.0, ge=0)
    target_weight: float = Field(default=15.0, ge=0, le=100)
    stop_profit_pct: float = Field(default=25.0, ge=5, le=300)
    first_buy_date: str = ""
    notes: str = ""


class HoldingPatchInput(BaseModel):
    fund_name: str | None = None
    category: str | None = None
    share_class: str | None = None
    etf_code: str | None = None
    etf_name: str | None = None
    cost_amount: float | None = Field(default=None, ge=0)
    current_amount: float | None = Field(default=None, ge=0)
    shares: float | None = Field(default=None, ge=0)
    cost_nav: float | None = Field(default=None, ge=0)
    target_weight: float | None = Field(default=None, ge=0, le=100)
    stop_profit_pct: float | None = Field(default=None, ge=5, le=300)
    notes: str | None = None
    expected_version: int | None = None


class ScreenshotParseRequest(BaseModel):
    image_base64: str = Field(..., min_length=20)


class NotifyConfigInput(BaseModel):
    enabled: bool = False
    channel: str = "feishu"
    webhook_url: str = ""
    push_time: str = Field(default="14:35", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class NotifyActionRequest(BaseModel):
    expected_version: int | None = None


class TransactionInput(BaseModel):
    fund_code: str = Field(..., min_length=6, max_length=6)
    tx_date: str
    tx_type: str = Field(..., pattern="^(buy|sell|dividend)$")
    amount: float = Field(gt=0)
    shares: float = Field(default=0.0, ge=0)
    nav: float = Field(default=0.0, ge=0)
    fee: float = Field(default=0.0, ge=0)
    notes: str = ""
    sync_holding: bool = True  # True=今日新交易更新现值; False=仅补录历史流水算XIRR


class WatchlistTargetInput(BaseModel):
    fund_code: str = Field(..., min_length=6, max_length=6)
    fund_name: str | None = None
    category: str | None = None
    etf_code: str | None = None
    etf_market: str | None = None
    etf_name: str | None = None
    target_temp_below: float = Field(default=35.0, ge=5.0, le=90.0)
    target_vol_ratio: float = Field(default=1.5, ge=0.5, le=5.0)
    notes: str = ""
    preserve_existing: bool = False


class PlanConfigInput(BaseModel):
    risk_profile: str = "balanced"
    template_key: str = "balanced_growth"
    dca_budget: float = Field(default=3000.0, ge=100)
    dca_frequency: str = "monthly"
    dca_day: str = "每月15日"
    rebalance_threshold_pct: float = Field(default=5.0, ge=1.0, le=30.0)
    valuation_boost_low: float = Field(default=1.4, ge=1.0, le=2.5)
    valuation_cut_high: float = Field(default=0.4, ge=0.0, le=1.0)
    stop_profit_pct: float = Field(default=25.0, ge=5.0, le=200.0)
    trailing_stop_pct: float = Field(default=8.0, ge=2.0, le=30.0)
    max_sector_weight_pct: float = Field(default=15.0, ge=5.0, le=50.0)


class AIConfigInput(BaseModel):
    provider: str = "deepseek"
    base_url: str = "https://api.deepseek.com/v1"
    model: str = "deepseek-chat"
    api_key: str = ""
    enabled: bool = False


class RiskChallengeRequest(BaseModel):
    fund_code: str
    action: str = Field(pattern="^(buy|sell)$")
    amount: float = Field(gt=0)


class NewsInterpretRequest(BaseModel):
    title: str
    content: str


class OpinionVerifyRequest(BaseModel):
    opinion_text: str = Field(..., min_length=2)


# ----------------------------------------------------------------------
# Auto-repair legacy mis-mapped V1 holdings (safe & retryable)
# ----------------------------------------------------------------------
def _repair_legacy_unknown_holdings(database: Database, market: MarketDataService) -> None:
    meta = database.get_setting("app_meta", {"seeded_demo": False})
    if meta.get("legacy_repaired_v2"):
        return

    unresolved_remain = False
    for h in database.list_holdings():
        if h.get("mapping_status") == "manual":
            continue
        name = str(h.get("fund_name", ""))
        if name.startswith("场外基金 ") and str(h.get("etf_code", "")) in ("", "510300"):
            resolved = market.resolve_fund_info(h["fund_code"])
            if not resolved["fund_name"].startswith("未识别基金 "):
                h["fund_name"] = resolved["fund_name"]
                h["category"] = resolved["category"]
                h["share_class"] = resolved["share_class"]
                h["etf_code"] = resolved["etf_code"]
                h["etf_market"] = resolved["etf_market"]
                h["etf_name"] = resolved["etf_name"]
                h["index_code"] = resolved["index_code"]
                h["index_name"] = resolved["index_name"]
                h["is_qdii"] = 1 if resolved["is_qdii"] else 0
                h["mapping_status"] = resolved.get("mapping_status", "inferred")
                database.upsert_holding(h)
            else:
                h["etf_code"] = ""
                h["etf_market"] = ""
                h["etf_name"] = "待确认关联 ETF"
                h["mapping_status"] = "unmapped"
                database.upsert_holding(h)
                unresolved_remain = True

    if not unresolved_remain:
        meta["legacy_repaired_v2"] = True
        database.set_setting("app_meta", meta)


def _get_sector_board(market: MarketDataService, force_refresh: bool = False) -> list[dict[str, Any]]:
    syms = [f"{s['etf_market']}{s['etf_code']}" for s in MARKET_SECTOR_ETFS]
    codes = [s["etf_code"] for s in MARKET_SECTOR_ETFS]
    quotes = market.get_realtime_etf_quotes(syms, force_refresh=force_refresh)
    histories = market.batch_get_etf_histories(codes, days=750)
    return compute_market_sector_hotboard(quotes, histories)


def _sync_non_demo_holdings_nav(
    database: Database,
    market: MarketDataService,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Anchor shares or roll current_amount forward using official CN mutual fund daily NAV (non-demo only)."""
    if not hasattr(market, "batch_get_latest_official_navs"):
        return {"checked_count": 0, "fetched_count": 0, "failed_count": 0, "synced_count": 0, "details": []}
    holdings = database.list_holdings()
    targets = [
        h["fund_code"]
        for h in holdings
        if int(h.get("is_demo", 0)) == 0
        and (float(h.get("current_amount") or 0.0) > 0 or float(h.get("shares") or 0.0) > 0)
    ]
    if not targets:
        return {"checked_count": 0, "fetched_count": 0, "failed_count": 0, "synced_count": 0, "details": []}
    nav_map = market.batch_get_latest_official_navs(targets, force_refresh=force_refresh)
    results: list[dict[str, Any]] = []
    for code, info in nav_map.items():
        res = database.sync_holding_nav_atomic(code, float(info["nav_price"]), str(info["nav_date"]))
        if res:
            results.append(res)
    fetched = len(nav_map)
    return {
        "checked_count": len(targets),
        "fetched_count": fetched,
        "failed_count": max(0, len(targets) - fetched),
        "synced_count": len(results),
        "details": results,
    }


# ----------------------------------------------------------------------
# Helper to assemble enriched holdings snapshot
# ----------------------------------------------------------------------
def build_portfolio_snapshot(
    database: Database,
    market: MarketDataService,
    force_refresh_quotes: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    _repair_legacy_unknown_holdings(database, market)
    _sync_non_demo_holdings_nav(database, market, force_refresh=force_refresh_quotes)

    holdings = database.list_holdings()
    meta = database.get_setting("app_meta", {"seeded_demo": False})
    if not holdings and not meta.get("seeded_demo"):
        holdings = database.seed_demo_portfolio()

    plan_config = database.get_setting("plan_config", {})
    plan_config.setdefault("risk_profile", "balanced")
    plan_config.setdefault("trailing_stop_pct", 8.0)
    plan_config.setdefault("max_sector_weight_pct", 15.0)

    mapped_holdings = [h for h in holdings if h.get("etf_code") and h.get("mapping_status") != "unmapped"]
    symbols = [f"{h['etf_market']}{h['etf_code']}" for h in mapped_holdings if h.get("etf_market")]
    etf_codes = [h["etf_code"] for h in mapped_holdings]

    quotes = market.get_realtime_etf_quotes(symbols, force_refresh=force_refresh_quotes)
    histories = market.batch_get_etf_histories(etf_codes, days=750)
    all_tx = database.list_transactions()

    tx_by_code: dict[str, list[dict[str, Any]]] = {}
    for tx in all_tx:
        tx_by_code.setdefault(tx["fund_code"], []).append(tx)

    trading_window = get_alipay_trading_window(now)
    ref_dt = now or datetime.now()
    today_iso = ref_dt.date().isoformat()
    is_pre_or_weekend = trading_window["phase"] in ("pre_market", "weekend")

    total_cost = 0.0
    total_amount = 0.0
    total_today_est = 0.0
    total_prev_est = 0.0
    any_today_live = False
    portfolio_cashflows: list[tuple[date, float]] = []
    enriched: list[dict[str, Any]] = []
    quote_sources: set[str] = set()
    latest_quote_time = ""
    latest_hist_date = ""
    unmapped_count = 0

    for h in holdings:
        m_status = h.get("mapping_status", "confirmed")
        if not h.get("etf_code"):
            m_status = "unmapped"
        if m_status == "unmapped":
            unmapped_count += 1

        sym = f"{h['etf_market']}{h['etf_code']}".lower() if (h.get("etf_market") and h.get("etf_code")) else ""
        q = quotes.get(sym) if sym and m_status != "unmapped" else None
        hist = histories.get(h["etf_code"], []) if h.get("etf_code") and m_status != "unmapped" else []
        metrics = compute_etf_metrics(hist, q, h["category"], mapping_status=m_status)

        if q:
            quote_sources.add(q.get("source", "unknown"))
            if q.get("quote_time", "") > latest_quote_time:
                latest_quote_time = q["quote_time"]
        h_end = metrics.get("audit", {}).get("history_end", "")
        if h_end > latest_hist_date:
            latest_hist_date = h_end

        cost = float(h["cost_amount"])
        curr = float(h["current_amount"])
        profit = curr - cost
        profit_pct = (profit / cost * 100.0) if cost > 0 else 0.0

        raw_est_pct = (q["change_pct"] if q else metrics["change_pct"]) if m_status != "unmapped" else 0.0
        raw_feeder_pct = round(raw_est_pct * 0.95, 2)
        quote_date = str(q.get("quote_time", ""))[:10] if q else ""
        quote_is_today = bool(
            q
            and not is_pre_or_weekend
            and (q.get("source") == "mock_live" or quote_date == today_iso or quote_date == "")
        )

        if m_status == "unmapped" or not quote_is_today:
            feeder_est_pct = 0.0
            today_est_profit = 0.0
        else:
            any_today_live = True
            feeder_est_pct = raw_feeder_pct
            today_est_profit = round(curr * feeder_est_pct / 100.0, 2)

        total_prev_est += round(curr * raw_feeder_pct / 100.0, 2)
        total_cost += cost
        total_amount += curr
        total_today_est += today_est_profit

        fund_txs = tx_by_code.get(h["fund_code"], [])
        fund_cfs: list[tuple[date, float]] = []
        for tx in fund_txs:
            try:
                td = date.fromisoformat(tx["tx_date"][:10])
                amt = float(tx["amount"])
                cf = -amt if tx["tx_type"] == "buy" else amt
                fund_cfs.append((td, cf))
                portfolio_cashflows.append((td, cf))
            except ValueError:
                continue
        if fund_cfs and curr > 0:
            fund_cfs.append((ref_dt.date(), curr))

        # Honest XIRR: only calculate when real transaction history exists (never fabricate from first_buy_date!)
        fund_xirr = calculate_xirr(fund_cfs) if fund_txs else None

        enriched.append(
            {
                **h,
                "mapping_status": m_status,
                "is_qdii": bool(h["is_qdii"]),
                "is_demo": bool(h["is_demo"]),
                "has_7d_fee_risk": has_recent_7d_buy(
                    fund_txs, today=ref_dt.date(), first_buy_date=str(h.get("first_buy_date", ""))
                ),
                "profit": round(profit, 2),
                "profit_pct": round(profit_pct, 2),
                "today_est_pct": feeder_est_pct,
                "today_est_profit": today_est_profit,
                "prev_session_est_pct": raw_feeder_pct,
                "xirr_pct": fund_xirr,
                "live_quote": q,
                "metrics": metrics,
                "tx_count": len(fund_txs),
            }
        )

    for item in enriched:
        item["weight_pct"] = round(
            (item["current_amount"] / total_amount * 100.0) if total_amount > 0 else 0.0, 1
        )

    active_holdings = [it for it in enriched if it["current_amount"] > 0]
    all_holdings_have_tx = bool(active_holdings) and all(it["tx_count"] > 0 for it in active_holdings)
    if all_holdings_have_tx and portfolio_cashflows and total_amount > 0:
        portfolio_cashflows.append((ref_dt.date(), total_amount))
        portfolio_xirr = calculate_xirr(portfolio_cashflows)
    else:
        portfolio_xirr = None

    cat_map: dict[str, float] = {}
    for item in enriched:
        cat_map[item["category"]] = cat_map.get(item["category"], 0.0) + item["current_amount"]
    category_breakdown = [
        {
            "category": k,
            "amount": round(v, 2),
            "weight_pct": round((v / total_amount * 100.0) if total_amount > 0 else 0.0, 1),
        }
        for k, v in sorted(cat_map.items(), key=lambda kv: kv[1], reverse=True)
    ]

    ready_items = [it for it in enriched if it["metrics"]["temperature"] is not None]
    ready_amt = sum(it["current_amount"] for it in ready_items)
    avg_temp = (
        round(
            sum(it["metrics"]["temperature"] * it["current_amount"] for it in ready_items) / ready_amt,
            1,
        )
        if ready_amt > 0
        else None
    )
    weighted_dd = (
        round(
            sum(it["metrics"]["max_drawdown_pct"] * it["current_amount"] for it in ready_items) / ready_amt,
            1,
        )
        if ready_amt > 0
        else 0.0
    )

    rp_key = plan_config.get("risk_profile", "balanced")
    tolerance = float(RISK_PROFILES.get(rp_key, RISK_PROFILES["balanced"])["max_drawdown_tolerance"])
    stress_test = compute_stress_test(enriched, risk_tolerance_pct=tolerance)
    correlation = compute_correlation_and_risk_parity(enriched, histories)
    diagnosis = compute_portfolio_diagnosis(
        enriched,
        category_breakdown,
        stress_test,
        correlation,
        plan_config,
        unmapped_count=unmapped_count,
        avg_temp=avg_temp,
        weighted_dd=weighted_dd,
    )
    health_score = diagnosis["health_score"]

    action_plan = generate_dca_action_plan(enriched, plan_config, diagnosis=diagnosis)
    sell_plan = generate_sell_action_plan(enriched, plan_config)
    recovery_plan = compute_recovery_plan(enriched, plan_config)
    today_plan = build_unified_today_plan(action_plan, sell_plan, diagnosis, trading_window)

    total_profit = round(total_amount - total_cost, 2)
    total_profit_pct = round((total_profit / total_cost * 100.0) if total_cost > 0 else 0.0, 2)
    today_est_pct = round((total_today_est / total_amount * 100.0) if total_amount > 0 else 0.0, 2)
    prev_session_est_pct = round((total_prev_est / total_amount * 100.0) if total_amount > 0 else 0.0, 2)

    if any_today_live:
        today_est_status_text = "盘中实时估算（按关联场内ETF×0.95）"
    elif trading_window["phase"] == "pre_market":
        today_est_status_text = f"盘前未开盘（09:30 开盘估算 · 上日参考 {prev_session_est_pct:+.2f}%）"
    elif trading_window["phase"] == "weekend":
        today_est_status_text = f"周末休市（上个交易日参考 {prev_session_est_pct:+.2f}%）"
    else:
        today_est_status_text = f"今日休市/暂无新行情（上日参考 {prev_session_est_pct:+.2f}%）"

    is_live = "tencent_live" in quote_sources or "mock_live" in quote_sources
    nav_dates = [str(it.get("nav_date") or "") for it in enriched if it.get("nav_date")]
    data_freshness = {
        "is_live": is_live,
        "source_label": "腾讯直连实时" if is_live else "本地离线缓存",
        "latest_quote_time": latest_quote_time or "暂无实时报价",
        "latest_history_date": latest_hist_date or "待同步",
        "latest_nav_date": max(nav_dates) if nav_dates else "",
        "unmapped_count": unmapped_count,
    }

    return {
        "app_version": APP_VERSION,
        "summary": {
            "total_cost": round(total_cost, 2),
            "total_amount": round(total_amount, 2),
            "total_profit": total_profit,
            "total_profit_pct": total_profit_pct,
            "today_est_profit": round(total_today_est, 2),
            "today_est_pct": today_est_pct,
            "today_est_is_live": any_today_live,
            "today_est_status_text": today_est_status_text,
            "prev_session_est_pct": prev_session_est_pct,
            "xirr_pct": portfolio_xirr,
            "avg_temperature": avg_temp,
            "weighted_max_drawdown_pct": weighted_dd,
            "health_score": health_score,
            "health_grade": diagnosis["health_grade"],
            "holding_count": len(enriched),
            "has_demo_data": any(it["is_demo"] for it in enriched),
            "updated_at": ref_dt.strftime("%Y-%m-%d %H:%M:%S"),
        },
        "data_freshness": data_freshness,
        "trading_window": trading_window,
        "category_breakdown": category_breakdown,
        "holdings": enriched,
        "diagnosis": diagnosis,
        "today_plan": today_plan,
        "action_plan": action_plan,
        "sell_plan": sell_plan,
        "recovery_plan": recovery_plan,
        "stress_test": stress_test,
        "risk_profiles": RISK_PROFILES,
        "correlation": correlation,
        "plan_config": plan_config,
    }


def create_app(
    database: Database = default_db,
    market: MarketDataService = default_market,
) -> FastAPI:
    app = FastAPI(title="复利罗盘 Compound Compass API", version=APP_VERSION)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "version": "3.0.0", "time": datetime.now().isoformat()}

    @app.get("/api/dashboard")
    def get_dashboard(refresh: bool = False) -> dict[str, Any]:
        return build_portfolio_snapshot(database, market, force_refresh_quotes=refresh)

    # ------------------------------------------------------------------
    # Watchlist + Sniper Observation Pool (蹲坑观察池)
    # ------------------------------------------------------------------
    @app.get("/api/watchlist")
    def get_watchlist(refresh: bool = False) -> dict[str, Any]:
        snap = build_portfolio_snapshot(database, market, force_refresh_quotes=refresh)
        items = []
        alerts = []
        for h in snap["holdings"]:
            pct = h["today_est_pct"]
            etf_pct = h["live_quote"]["change_pct"] if h.get("live_quote") else pct
            temp = h["metrics"]["temperature"]
            alert_text = ""
            alert_tone = "neutral"
            if h["mapping_status"] == "unmapped":
                alert_text = "尚未关联场内 ETF，请前往持仓页点编辑手动绑定对应 ETF"
                alert_tone = "caution"
            elif etf_pct <= -1.8:
                alert_text = f"盘中急跌 {etf_pct:.2f}%，若 14:30 后跌幅仍在可考虑按计划分批补仓"
                alert_tone = "opportunity"
                alerts.append({"fund_name": h["fund_name"], "text": alert_text, "tone": alert_tone})
            elif etf_pct >= 2.2 and temp is not None and temp >= 72:
                alert_text = f"盘中大涨 {etf_pct:+.2f}% 且3年水温 {temp}° 偏高，切勿追高"
                alert_tone = "risk"
                alerts.append({"fund_name": h["fund_name"], "text": alert_text, "tone": alert_tone})

            items.append(
                {
                    "fund_code": h["fund_code"],
                    "fund_name": h["fund_name"],
                    "category": h["category"],
                    "mapping_status": h["mapping_status"],
                    "etf_code": h["etf_code"],
                    "etf_symbol": f"{h['etf_market']}{h['etf_code']}" if (h["etf_market"] and h["etf_code"]) else "",
                    "etf_name": h["etf_name"],
                    "is_qdii": h["is_qdii"],
                    "has_7d_fee_risk": h["has_7d_fee_risk"],
                    "current_amount": h["current_amount"],
                    "today_est_pct": pct,
                    "today_est_profit": h["today_est_profit"],
                    "live_quote": h["live_quote"],
                    "temperature": temp,
                    "signal_label": h["metrics"]["signal_label"],
                    "signal_tone": h["metrics"]["signal_tone"],
                    "alert_text": alert_text,
                    "alert_tone": alert_tone,
                }
            )

        # Enrich sniper targets (蹲坑观察池)
        raw_targets = database.list_watchlist_targets()
        t_syms = [f"{t['etf_market']}{t['etf_code']}" for t in raw_targets if t.get("etf_market") and t.get("etf_code")]
        t_codes = [t["etf_code"] for t in raw_targets if t.get("etf_code")]
        t_quotes = market.get_realtime_etf_quotes(t_syms, force_refresh=refresh) if t_syms else {}
        t_hists = market.batch_get_etf_histories(t_codes, days=750) if t_codes else {}
        sniper_targets = []
        for t in raw_targets:
            sym = f"{t['etf_market']}{t['etf_code']}".lower() if (t.get("etf_market") and t.get("etf_code")) else ""
            q = t_quotes.get(sym) if sym else None
            hist = t_hists.get(t["etf_code"], []) if t.get("etf_code") else []
            m = compute_etf_metrics(hist, q, t["category"], "confirmed" if sym else "unmapped")
            temp = m["temperature"]
            vol_r = m["volume_ratio_20d"]
            triggered_temp = temp is not None and temp <= float(t["target_temp_below"])
            triggered_vol = vol_r >= float(t["target_vol_ratio"])
            triggered = triggered_temp or triggered_vol
            trigger_reason = (
                f"已跌入蹲坑低位（水温 {temp}° ≤ {t['target_temp_below']}°）"
                if triggered_temp
                else (f"放量异动（折算量比 {vol_r}x ≥ {t['target_vol_ratio']}x）" if triggered_vol else "继续耐心蹲守")
            )
            if triggered:
                alerts.append({"fund_name": f"[蹲坑触发] {t['fund_name']}", "text": trigger_reason, "tone": "opportunity"})
            sniper_targets.append(
                {
                    **t,
                    "etf_symbol": sym,
                    "live_quote": q,
                    "temperature": temp,
                    "volume_ratio": vol_r,
                    "triggered": triggered,
                    "trigger_reason": trigger_reason,
                }
            )

        return {
            "trading_window": snap["trading_window"],
            "data_freshness": snap["data_freshness"],
            "summary": snap["summary"],
            "items": items,
            "sniper_targets": sniper_targets,
            "alerts": alerts,
        }

    @app.post("/api/watchlist-targets")
    def upsert_watchlist_target(payload: WatchlistTargetInput) -> dict[str, Any]:
        code = payload.fund_code.strip()
        resolved = market.resolve_fund_info(code)
        ec = (payload.etf_code or resolved["etf_code"]).strip()
        em = (payload.etf_market or (infer_etf_market(ec) if ec else "")).strip().lower()
        saved, created = database.upsert_watchlist_target(
            {
                "fund_code": code,
                "fund_name": (payload.fund_name or resolved["fund_name"]).strip(),
                "category": payload.category or resolved["category"],
                "etf_code": ec,
                "etf_market": em,
                "etf_name": (payload.etf_name or resolved["etf_name"]).strip(),
                "target_temp_below": payload.target_temp_below,
                "target_vol_ratio": payload.target_vol_ratio,
                "notes": payload.notes.strip(),
            },
            preserve_existing=payload.preserve_existing,
        )
        return {"target": saved, "created": created, "already_exists": not created}

    @app.delete("/api/watchlist-targets/{fund_code}")
    def delete_watchlist_target(fund_code: str) -> dict[str, Any]:
        ok = database.delete_watchlist_target(fund_code)
        if not ok:
            raise HTTPException(status_code=404, detail="观察池标的不存在")
        return {"deleted": True}

    @app.get("/api/etf/{symbol}/minute")
    def get_etf_minute(symbol: str) -> dict[str, Any]:
        return market.get_etf_minute_series(symbol)

    # ------------------------------------------------------------------
    # Full-Market Smart Money Radar (V3: Broad ETFs + 18 Sector Hotboard + Macro ERP)
    # ------------------------------------------------------------------
    @app.get("/api/radar")
    def get_radar(refresh: bool = False) -> dict[str, Any]:
        nt_symbols = [f"{s['etf_market']}{s['etf_code']}" for s in NATIONAL_TEAM_ETFS]
        nt_codes = [s["etf_code"] for s in NATIONAL_TEAM_ETFS]
        quotes = market.get_realtime_etf_quotes(nt_symbols, force_refresh=refresh)
        histories = market.batch_get_etf_histories(nt_codes, days=750)
        mkt_flow = market.get_market_fund_flow(days=20)
        smart_money = compute_smart_money_radar(quotes, histories, mkt_flow)
        sector_board = _get_sector_board(market, force_refresh=refresh)
        erp = compute_erp_thermometer(market.get_csi300_erp_raw())
        return {
            "smart_money": smart_money,
            "sector_board": sector_board,
            "erp": erp,
            "existing_sniper_codes": [t["fund_code"] for t in database.list_watchlist_targets()],
        }

    # ------------------------------------------------------------------
    # Holdings, Panoramic Single-Holding Detail, & Transactions
    # ------------------------------------------------------------------
    @app.get("/api/catalog/search")
    def search_catalog(q: str = Query(default="")) -> dict[str, Any]:
        return {"items": market.lookup_fund_metadata(q), "templates": PORTFOLIO_TEMPLATES}

    @app.get("/api/holdings/{fund_code}/detail")
    def get_holding_detail(fund_code: str) -> dict[str, Any]:
        snap = build_portfolio_snapshot(database, market, force_refresh_quotes=False)
        target = next((h for h in snap["holdings"] if h["fund_code"] == fund_code), None)
        if not target:
            raise HTTPException(status_code=404, detail="持仓不存在")
        hist = (
            market.get_etf_history(target["etf_code"], days=750)
            if target.get("etf_code") and target.get("mapping_status") != "unmapped"
            else []
        )
        # Downsample 3Y chart neatly to ~180 points for snappy ECharts rendering
        step = max(1, len(hist) // 180)
        series = [{"date": row["date"], "close": row["close"]} for row in hist[::step]]
        if hist and (not series or series[-1]["date"] != hist[-1]["date"]):
            series.append({"date": hist[-1]["date"], "close": hist[-1]["close"]})

        # Estimate equivalent ETF cost line & stop-profit line on chart
        latest_px = target["metrics"]["latest_price"]
        profit_ratio = (target["profit_pct"] / 100.0) if target["cost_amount"] > 0 else 0.0
        est_cost_px = round(latest_px / (1.0 + profit_ratio), 4) if (latest_px > 0 and (1.0 + profit_ratio) > 0.05) else None
        est_stop_px = round(est_cost_px * (1.0 + target["stop_profit_pct"] / 100.0), 4) if est_cost_px else None

        txs = database.list_transactions(fund_code)
        return {
            "holding": target,
            "price_series": series,
            "est_cost_price": est_cost_px,
            "est_stop_price": est_stop_px,
            "transactions": txs,
            "top_holdings": market.get_fund_top_holdings(fund_code),
        }

    @app.get("/api/holdings/{fund_code}/penetration")
    def holding_penetration(fund_code: str) -> dict[str, Any]:
        return {"fund_code": fund_code, "top_holdings": market.get_fund_top_holdings(fund_code)}

    @app.post("/api/holdings")
    def upsert_holding(payload: HoldingInput) -> dict[str, Any]:
        code = payload.fund_code.strip()
        resolved = market.resolve_fund_info(code)

        etf_code = (payload.etf_code if payload.etf_code is not None else resolved["etf_code"]).strip()
        etf_market = (
            payload.etf_market.strip().lower()
            if payload.etf_market
            else (infer_etf_market(etf_code) if etf_code else "")
        )
        etf_name = (
            payload.etf_name.strip()
            if payload.etf_name
            else (resolved["etf_name"] if etf_code == resolved["etf_code"] else (f"ETF {etf_code}" if etf_code else "待确认关联 ETF"))
        )
        mapping_status = (
            "confirmed"
            if (payload.etf_code and payload.etf_code.strip()) or code in CATALOG_BY_CODE
            else resolved.get("mapping_status", "unmapped" if not etf_code else "inferred")
        )

        shares_val = round(payload.shares, 4)
        cost_nav_val = round(payload.cost_nav, 4)
        cost_amt_val = round(payload.cost_amount, 2)
        curr_amt_val = round(payload.current_amount, 2)
        nav_price_val = 0.0
        nav_date_val = ""

        # Require paired amount inputs (cost & current both > 0) OR paired (shares & cost_nav both > 0)
        # so single-sided partial payloads can NEVER zero out an existing holding's cost or value!
        has_amount_pair = cost_amt_val > 0 and curr_amt_val > 0
        has_share_pair = shares_val > 0 and cost_nav_val > 0
        if not has_amount_pair and not has_share_pair:
            raise HTTPException(
                status_code=400,
                detail="请成对填写「投入成本 + 持有金额」，或成对填写支付宝「持有份额 + 持仓成本价」。",
            )

        # Support Alipay-native "shares + cost_nav" direct entry with exact cost & official NAV valuation
        if shares_val > 0 and cost_nav_val > 0 and cost_amt_val <= 0:
            cost_amt_val = round(shares_val * cost_nav_val, 2)
        if shares_val > 0 and curr_amt_val <= 0:
            nav_info = market.get_latest_official_nav(code) if hasattr(market, "get_latest_official_nav") else None
            if nav_info and float(nav_info.get("nav_price") or 0) > 0:
                nav_price_val = float(nav_info["nav_price"])
                nav_date_val = str(nav_info.get("nav_date") or "")
                curr_amt_val = round(shares_val * nav_price_val, 2)
            else:
                raise HTTPException(
                    status_code=400,
                    detail="暂未拉取到该基金最新官方净值，请顺手填写支付宝「持有金额」后再保存，避免零估值。",
                )
        if cost_nav_val <= 0 and shares_val > 0 and cost_amt_val > 0:
            cost_nav_val = round(cost_amt_val / shares_val, 4)

        record = {
            "fund_code": code,
            "fund_name": (payload.fund_name or resolved["fund_name"]).strip(),
            "category": payload.category or resolved["category"],
            "share_class": payload.share_class or resolved["share_class"],
            "etf_code": etf_code,
            "etf_market": etf_market,
            "etf_name": etf_name,
            "index_code": payload.index_code if payload.index_code is not None else resolved["index_code"],
            "index_name": payload.index_name if payload.index_name is not None else resolved["index_name"],
            "is_qdii": 1 if (payload.is_qdii if payload.is_qdii is not None else resolved["is_qdii"]) else 0,
            "mapping_status": mapping_status,
            "cost_amount": cost_amt_val,
            "current_amount": curr_amt_val,
            "shares": shares_val,
            "cost_nav": cost_nav_val,
            "nav_price": nav_price_val,
            "nav_date": nav_date_val,
            "target_weight": round(payload.target_weight, 2),
            "stop_profit_pct": round(payload.stop_profit_pct, 2),
            "is_demo": 0,
            "first_buy_date": payload.first_buy_date or date.today().isoformat(),
            "notes": payload.notes.strip(),
        }
        saved = database.upsert_holding(record)
        return {"holding": saved}

    @app.patch("/api/holdings/{fund_code}")
    def patch_holding(fund_code: str, payload: HoldingPatchInput) -> dict[str, Any]:
        existing = database.get_holding(fund_code)
        if not existing:
            raise HTTPException(status_code=404, detail="持仓不存在")
        if payload.expected_version is not None and int(existing.get("version", 1)) != payload.expected_version:
            raise HTTPException(
                status_code=409,
                detail="该持仓在编辑期间已发生交易或更新，请刷新页面后重试，避免覆盖最新金额。",
            )
        was_demo = bool(existing.get("is_demo", 0))
        updates = payload.model_dump(exclude_none=True, exclude={"expected_version"})
        for k in ("fund_name", "category", "share_class", "cost_amount", "current_amount", "shares", "cost_nav", "target_weight", "stop_profit_pct", "notes"):
            if k in updates:
                existing[k] = updates[k]

        # Reconcile shares / cost_nav / cost_amount / current_amount cleanly
        sh_now = float(existing.get("shares") or 0.0)
        cn_now = float(existing.get("cost_nav") or 0.0)
        nav_px = float(existing.get("nav_price") or 0.0)
        if ("shares" in updates or "cost_nav" in updates) and "cost_amount" not in updates:
            if sh_now > 0 and cn_now > 0:
                existing["cost_amount"] = round(sh_now * cn_now, 2)
        if "shares" in updates and "current_amount" not in updates and sh_now > 0 and nav_px > 0:
            existing["current_amount"] = round(sh_now * nav_px, 2)
        if "current_amount" in updates and "shares" not in updates:
            existing["shares"] = round(float(existing["current_amount"]) / nav_px, 4) if nav_px > 0 else 0.0
            sh_now = float(existing["shares"])
        if "cost_amount" in updates and "cost_nav" not in updates and sh_now > 0:
            existing["cost_nav"] = round(float(existing["cost_amount"]) / sh_now, 4)

        if "etf_code" in updates:
            ec = str(updates["etf_code"]).strip()
            existing["etf_code"] = ec
            existing["etf_market"] = infer_etf_market(ec) if ec else ""
            existing["mapping_status"] = "manual" if ec else "unmapped"
            if "etf_name" in updates and updates["etf_name"]:
                existing["etf_name"] = updates["etf_name"].strip()
            elif ec:
                q = market.get_realtime_etf_quotes([f"{existing['etf_market']}{ec}"])
                q_node = q.get(f"{existing['etf_market']}{ec}")
                existing["etf_name"] = q_node["name"] if q_node and q_node.get("name") else f"ETF {ec}"
            else:
                existing["etf_name"] = "待确认关联 ETF"
        existing["is_demo"] = 0
        saved = database.update_holding_atomic(
            existing,
            expected_version=payload.expected_version,
            clear_demo_tx=was_demo,
        )
        if saved is None:
            raise HTTPException(
                status_code=409,
                detail="该持仓在编辑期间已发生交易或更新，请刷新页面后重试，避免覆盖最新金额。",
            )
        return {"holding": saved}

    @app.post("/api/holdings/sync-nav")
    def sync_holdings_nav() -> dict[str, Any]:
        return _sync_non_demo_holdings_nav(database, market, force_refresh=True)

    @app.post("/api/holdings/parse-screenshot")
    def parse_holding_screenshot(payload: ScreenshotParseRequest) -> dict[str, Any]:
        try:
            parsed = run_windows_ocr_on_base64(payload.image_base64)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        resolved = market.resolve_fund_info(parsed["fund_code"]) if parsed.get("fund_code") else None
        return {"parsed": parsed, "resolved": resolved}

    @app.get("/api/backtest")
    def get_strategy_backtest(
        budget: float | None = Query(default=None, ge=100),
        stop_profit_pct: float | None = Query(default=None, ge=5, le=200),
    ) -> dict[str, Any]:
        snap = build_portfolio_snapshot(database, market, force_refresh_quotes=False)
        cfg = snap["plan_config"]
        etf_codes = [h["etf_code"] for h in snap["holdings"] if h.get("etf_code") and h.get("mapping_status") != "unmapped"]
        histories = market.batch_get_etf_histories(etf_codes, days=750)
        return compute_strategy_backtest(
            snap["holdings"],
            histories,
            monthly_budget=budget if budget is not None else float(cfg.get("dca_budget", 3000.0)),
            stop_profit_pct=stop_profit_pct if stop_profit_pct is not None else float(cfg.get("stop_profit_pct", 25.0)),
        )

    @app.delete("/api/holdings/{fund_code}")
    def delete_holding(fund_code: str) -> dict[str, Any]:
        ok = database.delete_holding(fund_code)
        if not ok:
            raise HTTPException(status_code=404, detail="持仓不存在")
        return {"deleted": True}

    @app.post("/api/demo/clear")
    def clear_demo() -> dict[str, Any]:
        count = database.clear_demo_holdings()
        database.set_setting("app_meta", {"seeded_demo": True})
        return {"cleared": count}

    @app.post("/api/demo/load")
    def load_demo() -> dict[str, Any]:
        seeded = database.seed_demo_portfolio()
        return {"loaded": len(seeded)}

    @app.get("/api/transactions")
    def list_transactions(fund_code: str | None = None) -> dict[str, Any]:
        return {"items": database.list_transactions(fund_code)}

    @app.post("/api/transactions")
    def add_transaction(payload: TransactionInput) -> dict[str, Any]:
        tx_data = payload.model_dump(exclude={"sync_holding"})
        try:
            res = database.add_transaction_atomic(tx_data, sync_holding=payload.sync_holding)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if res is None:
            raise HTTPException(status_code=404, detail="请先将该基金添加到持仓列表")
        tx, h = res
        return {"transaction": tx, "holding": h}

    @app.delete("/api/transactions/{tx_id}")
    def delete_transaction(tx_id: int, rollback: bool = Query(default=False)) -> dict[str, Any]:
        try:
            ok, rolled_back = database.delete_transaction_atomic(tx_id, rollback_holding=rollback)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not ok:
            raise HTTPException(status_code=404, detail="流水不存在")
        return {"deleted": True, "rolled_back": rolled_back}

    # ------------------------------------------------------------------
    # Plan, Templates, & Personal Risk Profile
    # ------------------------------------------------------------------
    @app.get("/api/plan/templates")
    def get_templates() -> dict[str, Any]:
        return {"templates": PORTFOLIO_TEMPLATES, "risk_profiles": RISK_PROFILES}

    @app.put("/api/plan/config")
    def update_plan_config(payload: PlanConfigInput) -> dict[str, Any]:
        cfg = payload.model_dump()
        database.set_setting("plan_config", cfg)
        return {"plan_config": cfg}

    @app.post("/api/plan/apply-template/{template_key}")
    def apply_template(template_key: str) -> dict[str, Any]:
        if template_key not in PORTFOLIO_TEMPLATES:
            raise HTTPException(status_code=404, detail="模板不存在")
        _, new_weights = database.apply_plan_profile_atomic(
            plan_patch={"template_key": template_key},
            weights_builder=lambda hs: apply_template_weights_to_holdings(hs, template_key),
        )
        return {"applied": template_key, "weights": new_weights}

    @app.post("/api/plan/risk-profile/{profile_key}")
    def apply_risk_profile(profile_key: str) -> dict[str, Any]:
        if profile_key not in RISK_PROFILES:
            raise HTTPException(status_code=404, detail="风险画像不存在")
        prof = RISK_PROFILES[profile_key]
        cfg, _ = database.apply_plan_profile_atomic(
            plan_patch={
                "risk_profile": profile_key,
                "template_key": prof["template_key"],
                "stop_profit_pct": prof["stop_profit_pct"],
                "trailing_stop_pct": prof["trailing_stop_pct"],
                "max_sector_weight_pct": prof["max_sector_weight_pct"],
                "valuation_boost_low": prof["valuation_boost_low"],
            },
            weights_builder=lambda hs: apply_template_weights_to_holdings(hs, prof["template_key"]),
            stop_profit_pct=prof["stop_profit_pct"],
        )
        return {"applied": profile_key, "plan_config": cfg}

    # ------------------------------------------------------------------
    # News Feed (matched against both holdings & sniper watchlist!)
    # ------------------------------------------------------------------
    @app.get("/api/news")
    def get_news(
        sentiment: str = Query(default="all"),
        only_portfolio: bool = Query(default=False),
        refresh: bool = Query(default=False),
    ) -> dict[str, Any]:
        holdings = database.list_holdings()
        targets = database.list_watchlist_targets()
        user_cats = {h["category"] for h in holdings} | {t["category"] for t in targets}
        raw = market.get_realtime_news(limit=45, force_refresh=refresh)
        items = classify_news_items(raw, user_cats)
        bull_cnt = sum(1 for i in items if i["sentiment"] == "bullish")
        bear_cnt = sum(1 for i in items if i["sentiment"] == "bearish")
        neu_cnt = len(items) - bull_cnt - bear_cnt

        filtered = items
        if sentiment in ("bullish", "bearish", "neutral"):
            filtered = [i for i in filtered if i["sentiment"] == sentiment]
        if only_portfolio:
            filtered = [i for i in filtered if i["relates_to_portfolio"]]

        return {
            "counts": {"total": len(items), "bullish": bull_cnt, "bearish": bear_cnt, "neutral": neu_cnt},
            "user_categories": sorted(user_cats),
            "items": filtered,
        }

    # ------------------------------------------------------------------
    # AI Copilot, Influencer Opinion Verifier, & Settings
    # ------------------------------------------------------------------
    @app.get("/api/ai/config")
    def get_ai_config() -> dict[str, Any]:
        cfg = database.get_setting("ai_config", {})
        masked = dict(cfg)
        raw_key = str(cfg.get("api_key", ""))
        masked["has_api_key"] = bool(raw_key.strip())
        masked["api_key_masked"] = (
            f"{raw_key[:4]}****{raw_key[-4:]}" if len(raw_key) > 8 else ("****" if raw_key else "")
        )
        masked.pop("api_key", None)
        return {"config": masked, "presets": PROVIDER_PRESETS}

    @app.put("/api/ai/config")
    def save_ai_config(payload: AIConfigInput) -> dict[str, Any]:
        existing = database.get_setting("ai_config", {})
        new_cfg = payload.model_dump()
        if (
            not new_cfg["api_key"].strip()
            and existing.get("api_key")
            and new_cfg["provider"] == existing.get("provider")
        ):
            new_cfg["api_key"] = existing["api_key"]
        new_cfg["enabled"] = bool(new_cfg["api_key"].strip() or new_cfg["provider"] == "ollama")
        database.set_setting("ai_config", new_cfg)
        return {"saved": True, "enabled": new_cfg["enabled"]}

    @app.post("/api/ai/test")
    def test_ai() -> dict[str, Any]:
        cfg = database.get_setting("ai_config", {})
        return ai_service.test_connection(cfg)

    @app.post("/api/ai/review")
    def ai_review() -> dict[str, Any]:
        cfg = database.get_setting("ai_config", {})
        snap = build_portfolio_snapshot(database, market, force_refresh_quotes=False)
        nt_symbols = [f"{s['etf_market']}{s['etf_code']}" for s in NATIONAL_TEAM_ETFS]
        nt_codes = [s["etf_code"] for s in NATIONAL_TEAM_ETFS]
        smart_money = compute_smart_money_radar(
            market.get_realtime_etf_quotes(nt_symbols),
            market.batch_get_etf_histories(nt_codes, days=750),
            market.get_market_fund_flow(days=15),
        )
        return ai_service.generate_portfolio_review(cfg, snap, smart_money)

    @app.post("/api/ai/challenge")
    def ai_challenge(payload: RiskChallengeRequest) -> dict[str, Any]:
        cfg = database.get_setting("ai_config", {})
        snap = build_portfolio_snapshot(database, market, force_refresh_quotes=False)
        target = next((h for h in snap["holdings"] if h["fund_code"] == payload.fund_code), None)
        if not target:
            raise HTTPException(status_code=404, detail="未在持仓中找到该基金")
        return ai_service.run_risk_challenge(cfg, target, payload.action, payload.amount)

    @app.post("/api/ai/verify-opinion")
    def ai_verify_opinion(payload: OpinionVerifyRequest) -> dict[str, Any]:
        cfg = database.get_setting("ai_config", {})
        board = _get_sector_board(market, force_refresh=False)
        return ai_service.verify_influencer_opinion(cfg, payload.opinion_text, board)

    @app.post("/api/ai/news-interpret")
    def ai_interpret_news(payload: NewsInterpretRequest) -> dict[str, Any]:
        cfg = database.get_setting("ai_config", {})
        cats = sorted({h["category"] for h in database.list_holdings()})
        return ai_service.interpret_news(cfg, payload.title, payload.content, cats)

    # ------------------------------------------------------------------
    # Mobile Webhook Push Notifications (14:35 Daily Decision Alert, V5)
    # ------------------------------------------------------------------
    @app.get("/api/notify/config")
    def get_notify_config() -> dict[str, Any]:
        cfg = database.get_setting(
            "notify_config",
            {"enabled": False, "channel": "feishu", "webhook_url": "", "push_time": "14:35", "last_sent_date": ""},
        )
        raw_url = str(cfg.get("webhook_url", ""))
        masked = {
            "enabled": bool(cfg.get("enabled", False)),
            "channel": cfg.get("channel", "feishu"),
            "push_time": cfg.get("push_time", "14:35"),
            "last_sent_date": cfg.get("last_sent_date", ""),
            "version": int(cfg.get("version", 1)),
            "has_webhook": bool(raw_url.strip()),
            "webhook_masked": mask_webhook_url(raw_url),
        }
        return {"config": masked, "channels": NOTIFY_CHANNELS}

    @app.put("/api/notify/config")
    def save_notify_config(payload: NotifyConfigInput) -> dict[str, Any]:
        existing = database.get_setting("notify_config", {})
        url = payload.webhook_url.strip()
        if not url and existing.get("webhook_url") and payload.channel == existing.get("channel"):
            url = str(existing["webhook_url"])
        if url:
            try:
                url = validate_webhook_url(url)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        if payload.enabled and not url:
            raise HTTPException(status_code=400, detail="开启定时推送前请先填写有效的 Webhook 地址。")
        saved = database.save_notify_config_atomic(
            {
                "enabled": bool(payload.enabled and url),
                "channel": payload.channel if payload.channel in NOTIFY_CHANNELS else "custom",
                "webhook_url": url,
                "push_time": payload.push_time,
            }
        )
        return {"saved": True, "enabled": saved["enabled"], "version": saved["version"]}

    @app.post("/api/notify/test")
    def test_notify(payload: NotifyActionRequest | None = None) -> dict[str, Any]:
        cfg = database.get_setting("notify_config", {})
        cur_ver = int(cfg.get("version", 1))
        if payload and payload.expected_version is not None and payload.expected_version != cur_ver:
            raise HTTPException(
                status_code=409,
                detail="推送配置已在其他窗口变更，请刷新页面核对最新接收地址后再测试。",
            )
        url = str(cfg.get("webhook_url", "")).strip()
        if not url:
            return {"ok": False, "message": "请先保存 Webhook 地址后再测试推送。"}
        return send_webhook_notification(
            str(cfg.get("channel", "feishu")),
            url,
            f"复利罗盘 v{APP_VERSION} · 推送连通测试成功",
            "恭喜！你的手机推送通道已打通。交易日到达设定时间后，系统会自动发送今日操作单与风控提醒。",
        )

    @app.post("/api/notify/send-now")
    def send_notify_now(payload: NotifyActionRequest | None = None) -> dict[str, Any]:
        cfg_before = database.get_setting("notify_config", {})
        ver_before = int(cfg_before.get("version", 1))
        if payload and payload.expected_version is not None and payload.expected_version != ver_before:
            raise HTTPException(
                status_code=409,
                detail="推送配置已在其他窗口变更，请刷新页面核对最新接收地址后再发送。",
            )
        url = str(cfg_before.get("webhook_url", "")).strip()
        if not url:
            return {"ok": False, "message": "请先保存 Webhook 地址后再推送今日操作单。"}
        snap = build_portfolio_snapshot(database, market, force_refresh_quotes=True)
        # Re-verify config version right before sending so stale config never fires or overwrites newer settings
        cfg_now = database.get_setting("notify_config", {})
        if int(cfg_now.get("version", 1)) != ver_before or not str(cfg_now.get("webhook_url", "")).strip():
            return {"ok": False, "message": "推送配置在准备期间已变更，已中止旧配置发送，请重新触发。"}
        title, body = format_today_plan_message(snap)
        res = send_webhook_notification(str(cfg_now.get("channel", "feishu")), str(cfg_now["webhook_url"]), title, body)
        if res.get("ok"):
            database.mark_notify_sent_if_version(ver_before, date.today().isoformat())
        return res

    # Lightweight background daemon for weekday 14:35 scheduled push (only on default live DB)
    if database is default_db:
        def _notify_scheduler_loop() -> None:
            while True:
                time.sleep(30)
                try:
                    now_dt = datetime.now()
                    if now_dt.weekday() >= 5:
                        continue
                    cfg = database.get_setting("notify_config", {})
                    if not cfg.get("enabled") or not str(cfg.get("webhook_url", "")).strip():
                        continue
                    today_s = now_dt.date().isoformat()
                    if str(cfg.get("last_sent_date", "")) == today_s:
                        continue
                    target_hm = str(cfg.get("push_time", "14:35"))
                    if now_dt.strftime("%H:%M") >= target_hm:
                        ver_before = int(cfg.get("version", 1))
                        snap = build_portfolio_snapshot(database, market, force_refresh_quotes=True)
                        # Re-check latest config right before external push!
                        cfg_now = database.get_setting("notify_config", {})
                        if (
                            int(cfg_now.get("version", 1)) != ver_before
                            or not cfg_now.get("enabled")
                            or not str(cfg_now.get("webhook_url", "")).strip()
                            or str(cfg_now.get("last_sent_date", "")) == today_s
                        ):
                            continue
                        title, body = format_today_plan_message(snap)
                        res = send_webhook_notification(
                            str(cfg_now.get("channel", "feishu")),
                            str(cfg_now["webhook_url"]),
                            title,
                            body,
                        )
                        if res.get("ok"):
                            database.mark_notify_sent_if_version(ver_before, today_s)
                except Exception as exc:
                    logger.warning("Scheduled webhook push check failed: %s", exc)

        t = threading.Thread(target=_notify_scheduler_loop, daemon=True, name="compass-webhook-scheduler")
        t.start()

    # Serve production frontend static build
    frontend_dist = get_frontend_dist_dir()
    if frontend_dist.exists():
        assets_dir = frontend_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def spa_fallback(full_path: str) -> Any:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API not found")
            candidate = frontend_dist / full_path
            if candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(frontend_dist / "index.html"))

    return app


app = create_app()
