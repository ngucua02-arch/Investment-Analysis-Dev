"""FastAPI entrypoint for Compound Compass (Alipay Off-Market ETF Workbench)."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .catalog import CATALOG_BY_CODE, NATIONAL_TEAM_ETFS, PORTFOLIO_TEMPLATES, infer_mapping_from_name
from .db import Database, db as default_db
from .services.ai_copilot import PROVIDER_PRESETS, ai_service
from .services.analytics import (
    apply_template_weights_to_holdings,
    calculate_xirr,
    classify_news_items,
    compute_correlation_and_risk_parity,
    compute_etf_metrics,
    compute_smart_money_radar,
    generate_dca_action_plan,
    get_alipay_trading_window,
)
from .services.market_data import MarketDataService, market_service as default_market

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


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
    cost_amount: float = Field(ge=0)
    current_amount: float = Field(ge=0)
    shares: float = Field(default=0.0, ge=0)
    target_weight: float = Field(default=15.0, ge=0, le=100)
    stop_profit_pct: float = Field(default=25.0, ge=5, le=300)
    first_buy_date: str = ""
    notes: str = ""


class TransactionInput(BaseModel):
    fund_code: str = Field(..., min_length=6, max_length=6)
    tx_date: str
    tx_type: str = Field(..., pattern="^(buy|sell|dividend)$")
    amount: float = Field(gt=0)
    shares: float = Field(default=0.0, ge=0)
    nav: float = Field(default=0.0, ge=0)
    fee: float = Field(default=0.0, ge=0)
    notes: str = ""


class PlanConfigInput(BaseModel):
    template_key: str = "balanced_growth"
    dca_budget: float = Field(default=3000.0, ge=100)
    dca_frequency: str = "monthly"
    dca_day: str = "每月15日"
    rebalance_threshold_pct: float = Field(default=5.0, ge=1.0, le=30.0)
    valuation_boost_low: float = Field(default=1.4, ge=1.0, le=2.5)
    valuation_cut_high: float = Field(default=0.4, ge=0.0, le=1.0)
    stop_profit_pct: float = Field(default=25.0, ge=5.0, le=200.0)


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


# ----------------------------------------------------------------------
# Helper to assemble enriched holdings snapshot
# ----------------------------------------------------------------------
def build_portfolio_snapshot(
    database: Database,
    market: MarketDataService,
    force_refresh_quotes: bool = False,
) -> dict[str, Any]:
    holdings = database.list_holdings()
    meta = database.get_setting("app_meta", {"seeded_demo": False})
    if not holdings and not meta.get("seeded_demo"):
        holdings = database.seed_demo_portfolio()

    plan_config = database.get_setting("plan_config", {})
    symbols = [f"{h['etf_market']}{h['etf_code']}" for h in holdings]
    etf_codes = [h["etf_code"] for h in holdings]

    quotes = market.get_realtime_etf_quotes(symbols, force_refresh=force_refresh_quotes)
    histories = market.batch_get_etf_histories(etf_codes, days=260)
    all_tx = database.list_transactions()

    tx_by_code: dict[str, list[dict[str, Any]]] = {}
    for tx in all_tx:
        tx_by_code.setdefault(tx["fund_code"], []).append(tx)

    total_cost = 0.0
    total_amount = 0.0
    total_today_est = 0.0
    portfolio_cashflows: list[tuple[date, float]] = []
    enriched: list[dict[str, Any]] = []

    for h in holdings:
        sym = f"{h['etf_market']}{h['etf_code']}".lower()
        q = quotes.get(sym)
        hist = histories.get(h["etf_code"], [])
        metrics = compute_etf_metrics(hist, q, h["category"])

        cost = float(h["cost_amount"])
        curr = float(h["current_amount"])
        profit = curr - cost
        profit_pct = (profit / cost * 100.0) if cost > 0 else 0.0

        est_pct = q["change_pct"] if q else metrics["change_pct"]
        # Off-market ETF feeder tracks ~95% of exchange ETF
        feeder_est_pct = round(est_pct * 0.95, 2)
        today_est_profit = round(curr * feeder_est_pct / 100.0, 2)

        total_cost += cost
        total_amount += curr
        total_today_est += today_est_profit

        # Per-fund XIRR from transactions or first_buy_date fallback
        fund_cfs: list[tuple[date, float]] = []
        for tx in tx_by_code.get(h["fund_code"], []):
            try:
                td = date.fromisoformat(tx["tx_date"][:10])
                amt = float(tx["amount"])
                cf = -amt if tx["tx_type"] == "buy" else amt
                fund_cfs.append((td, cf))
                portfolio_cashflows.append((td, cf))
            except ValueError:
                continue
        if not fund_cfs and cost > 0 and h.get("first_buy_date"):
            try:
                fd = date.fromisoformat(h["first_buy_date"][:10])
                fund_cfs.append((fd, -cost))
                portfolio_cashflows.append((fd, -cost))
            except ValueError:
                pass
        if curr > 0:
            fund_cfs.append((date.today(), curr))

        fund_xirr = calculate_xirr(fund_cfs)

        enriched.append(
            {
                **h,
                "is_qdii": bool(h["is_qdii"]),
                "is_demo": bool(h["is_demo"]),
                "profit": round(profit, 2),
                "profit_pct": round(profit_pct, 2),
                "today_est_pct": feeder_est_pct,
                "today_est_profit": today_est_profit,
                "xirr_pct": fund_xirr,
                "live_quote": q,
                "metrics": metrics,
                "tx_count": len(tx_by_code.get(h["fund_code"], [])),
            }
        )

    # Current weight %
    for item in enriched:
        item["weight_pct"] = round(
            (item["current_amount"] / total_amount * 100.0) if total_amount > 0 else 0.0, 1
        )

    # Portfolio XIRR
    if total_amount > 0:
        portfolio_cashflows.append((date.today(), total_amount))
    portfolio_xirr = calculate_xirr(portfolio_cashflows)

    # Category breakdown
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

    # Portfolio health score (diversity + average temperature balance + drawdown)
    num_cats = len(cat_map)
    avg_temp = (
        round(
            sum(it["metrics"]["temperature"] * it["current_amount"] for it in enriched) / total_amount,
            1,
        )
        if total_amount > 0
        else 50.0
    )
    weighted_dd = (
        round(
            sum(it["metrics"]["max_drawdown_pct"] * it["current_amount"] for it in enriched) / total_amount,
            1,
        )
        if total_amount > 0
        else 0.0
    )
    health_score = 55
    health_score += min(25, num_cats * 5)
    if 30 <= avg_temp <= 65:
        health_score += 12
    elif avg_temp < 30:
        health_score += 16
    else:
        health_score -= 6
    if any(it["category"] in ("固收债基", "黄金商品", "红利稳健") for it in enriched):
        health_score += 8
    health_score = max(20, min(98, health_score))

    action_plan = generate_dca_action_plan(enriched, plan_config)
    correlation = compute_correlation_and_risk_parity(enriched, histories)

    total_profit = round(total_amount - total_cost, 2)
    total_profit_pct = round((total_profit / total_cost * 100.0) if total_cost > 0 else 0.0, 2)
    today_est_pct = round((total_today_est / total_amount * 100.0) if total_amount > 0 else 0.0, 2)

    return {
        "summary": {
            "total_cost": round(total_cost, 2),
            "total_amount": round(total_amount, 2),
            "total_profit": total_profit,
            "total_profit_pct": total_profit_pct,
            "today_est_profit": round(total_today_est, 2),
            "today_est_pct": today_est_pct,
            "xirr_pct": portfolio_xirr,
            "avg_temperature": avg_temp,
            "weighted_max_drawdown_pct": weighted_dd,
            "health_score": health_score,
            "holding_count": len(enriched),
            "has_demo_data": any(it["is_demo"] for it in enriched),
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        },
        "trading_window": get_alipay_trading_window(),
        "category_breakdown": category_breakdown,
        "holdings": enriched,
        "action_plan": action_plan,
        "correlation": correlation,
        "plan_config": plan_config,
    }


def create_app(
    database: Database = default_db,
    market: MarketDataService = default_market,
) -> FastAPI:
    app = FastAPI(title="复利罗盘 Compound Compass API", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "time": datetime.now().isoformat()}

    @app.get("/api/dashboard")
    def get_dashboard(refresh: bool = False) -> dict[str, Any]:
        return build_portfolio_snapshot(database, market, force_refresh_quotes=refresh)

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
            if etf_pct <= -1.8:
                alert_text = f"盘中急跌 {etf_pct:.2f}%，若 14:30 后跌幅仍在可考虑顺手补仓"
                alert_tone = "opportunity"
                alerts.append({"fund_name": h["fund_name"], "text": alert_text, "tone": alert_tone})
            elif etf_pct >= 2.2 and temp >= 72:
                alert_text = f"盘中大涨 {etf_pct:+.2f}% 且温度 {temp}° 偏热，切勿追高"
                alert_tone = "risk"
                alerts.append({"fund_name": h["fund_name"], "text": alert_text, "tone": alert_tone})

            items.append(
                {
                    "fund_code": h["fund_code"],
                    "fund_name": h["fund_name"],
                    "category": h["category"],
                    "etf_code": h["etf_code"],
                    "etf_symbol": f"{h['etf_market']}{h['etf_code']}",
                    "etf_name": h["etf_name"],
                    "is_qdii": h["is_qdii"],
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
        return {
            "trading_window": snap["trading_window"],
            "summary": snap["summary"],
            "items": items,
            "alerts": alerts,
        }

    @app.get("/api/etf/{symbol}/minute")
    def get_etf_minute(symbol: str) -> dict[str, Any]:
        return market.get_etf_minute_series(symbol)

    @app.get("/api/radar")
    def get_radar(refresh: bool = False) -> dict[str, Any]:
        nt_symbols = [f"{s['etf_market']}{s['etf_code']}" for s in NATIONAL_TEAM_ETFS]
        nt_codes = [s["etf_code"] for s in NATIONAL_TEAM_ETFS]
        quotes = market.get_realtime_etf_quotes(nt_symbols, force_refresh=refresh)
        histories = market.batch_get_etf_histories(nt_codes, days=260)
        mkt_flow = market.get_market_fund_flow(days=20)
        smart_money = compute_smart_money_radar(quotes, histories, mkt_flow)
        snap = build_portfolio_snapshot(database, market, force_refresh_quotes=False)
        return {
            "smart_money": smart_money,
            "holding_signals": [
                {
                    "fund_code": h["fund_code"],
                    "fund_name": h["fund_name"],
                    "category": h["category"],
                    "etf_code": h["etf_code"],
                    "is_qdii": h["is_qdii"],
                    "metrics": h["metrics"],
                }
                for h in snap["holdings"]
            ],
        }

    @app.get("/api/catalog/search")
    def search_catalog(q: str = Query(default="")) -> dict[str, Any]:
        return {"items": market.lookup_fund_metadata(q), "templates": PORTFOLIO_TEMPLATES}

    @app.get("/api/holdings/{fund_code}/penetration")
    def holding_penetration(fund_code: str) -> dict[str, Any]:
        return {"fund_code": fund_code, "top_holdings": market.get_fund_top_holdings(fund_code)}

    @app.post("/api/holdings")
    def upsert_holding(payload: HoldingInput) -> dict[str, Any]:
        base = CATALOG_BY_CODE.get(payload.fund_code)
        if base:
            mapped = base.to_dict()
        else:
            name = payload.fund_name or market._fetch_live_fund_name(payload.fund_code)
            mapped = infer_mapping_from_name(payload.fund_code, name)

        record = {
            "fund_code": payload.fund_code.strip(),
            "fund_name": (payload.fund_name or mapped["fund_name"]).strip(),
            "category": payload.category or mapped["category"],
            "share_class": payload.share_class or mapped["share_class"],
            "etf_code": (payload.etf_code or mapped["etf_code"]).strip(),
            "etf_market": (payload.etf_market or mapped["etf_market"]).strip().lower(),
            "etf_name": (payload.etf_name or mapped["etf_name"]).strip(),
            "index_code": payload.index_code if payload.index_code is not None else mapped["index_code"],
            "index_name": payload.index_name if payload.index_name is not None else mapped["index_name"],
            "is_qdii": 1 if (payload.is_qdii if payload.is_qdii is not None else mapped["is_qdii"]) else 0,
            "cost_amount": round(payload.cost_amount, 2),
            "current_amount": round(payload.current_amount, 2),
            "shares": round(payload.shares, 4),
            "target_weight": round(payload.target_weight, 2),
            "stop_profit_pct": round(payload.stop_profit_pct, 2),
            "is_demo": 0,
            "first_buy_date": payload.first_buy_date or date.today().isoformat(),
            "notes": payload.notes.strip(),
        }
        saved = database.upsert_holding(record)
        return {"holding": saved}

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
        h = database.get_holding(payload.fund_code)
        if not h:
            raise HTTPException(status_code=404, detail="请先将该基金添加到持仓列表")
        tx = database.add_transaction(payload.model_dump())
        # Sync holding cost & current amount automatically for convenience
        if payload.tx_type == "buy":
            h["cost_amount"] = round(float(h["cost_amount"]) + payload.amount, 2)
            h["current_amount"] = round(float(h["current_amount"]) + payload.amount, 2)
        elif payload.tx_type == "sell":
            h["cost_amount"] = round(max(0.0, float(h["cost_amount"]) - payload.amount), 2)
            h["current_amount"] = round(max(0.0, float(h["current_amount"]) - payload.amount), 2)
        h["is_demo"] = 0
        database.upsert_holding(h)
        return {"transaction": tx, "holding": h}

    @app.delete("/api/transactions/{tx_id}")
    def delete_transaction(tx_id: int) -> dict[str, Any]:
        ok = database.delete_transaction(tx_id)
        if not ok:
            raise HTTPException(status_code=404, detail="流水不存在")
        return {"deleted": True}

    @app.get("/api/plan/templates")
    def get_templates() -> dict[str, Any]:
        return {"templates": PORTFOLIO_TEMPLATES}

    @app.put("/api/plan/config")
    def update_plan_config(payload: PlanConfigInput) -> dict[str, Any]:
        cfg = payload.model_dump()
        database.set_setting("plan_config", cfg)
        return {"plan_config": cfg}

    @app.post("/api/plan/apply-template/{template_key}")
    def apply_template(template_key: str) -> dict[str, Any]:
        if template_key not in PORTFOLIO_TEMPLATES:
            raise HTTPException(status_code=404, detail="模板不存在")
        holdings = database.list_holdings()
        new_weights = apply_template_weights_to_holdings(holdings, template_key)
        for h in holdings:
            if h["fund_code"] in new_weights:
                h["target_weight"] = new_weights[h["fund_code"]]
                database.upsert_holding(h)
        cfg = database.get_setting("plan_config", {})
        cfg["template_key"] = template_key
        database.set_setting("plan_config", cfg)
        return {"applied": template_key, "weights": new_weights}

    @app.get("/api/news")
    def get_news(
        sentiment: str = Query(default="all"),
        only_portfolio: bool = Query(default=False),
        refresh: bool = Query(default=False),
    ) -> dict[str, Any]:
        holdings = database.list_holdings()
        user_cats = {h["category"] for h in holdings}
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
    # AI Copilot & Settings endpoints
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
        # Keep existing API key if user left blank while editing model/provider
        if not new_cfg["api_key"].strip() and existing.get("api_key") and new_cfg["provider"] == existing.get("provider"):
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
            market.batch_get_etf_histories(nt_codes, days=260),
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

    @app.post("/api/ai/news-interpret")
    def ai_interpret_news(payload: NewsInterpretRequest) -> dict[str, Any]:
        cfg = database.get_setting("ai_config", {})
        cats = sorted({h["category"] for h in database.list_holdings()})
        return ai_service.interpret_news(cfg, payload.title, payload.content, cats)

    # Serve production frontend static build if present
    if FRONTEND_DIST.exists():
        assets_dir = FRONTEND_DIST / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def spa_fallback(full_path: str) -> Any:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API not found")
            candidate = FRONTEND_DIST / full_path
            if candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(FRONTEND_DIST / "index.html"))

    return app


app = create_app()
