"""Automated unit & API integration tests for Compound Compass V2 backend."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from backend.app.catalog import infer_mapping_from_name
from backend.app.db import Database
from backend.app.main import create_app
from backend.app.services.analytics import (
    calculate_xirr,
    classify_news_items,
    compute_erp_thermometer,
    compute_etf_metrics,
    compute_market_sector_hotboard,
    compute_smart_money_radar,
    compute_stress_test,
    generate_dca_action_plan,
    generate_sell_action_plan,
    get_alipay_trading_window,
    has_recent_7d_buy,
    intraday_trading_progress,
)


class MockMarketService:
    """Deterministic offline market service for fast, reliable API testing."""

    def resolve_fund_info(self, fund_code: str) -> dict[str, Any]:
        if fund_code == "021533":
            return infer_mapping_from_name("021533", "天弘半导体设备指数C", "指数型-股票")
        if fund_code == "999888":
            return infer_mapping_from_name("999888", "", "")
        return infer_mapping_from_name(fund_code, f"易方达沪深300ETF联接A" if fund_code == "110020" else "某冷门主动混合A", "混合型")

    def get_realtime_etf_quotes(self, symbols: list[str], force_refresh: bool = False) -> dict[str, dict[str, Any]]:
        out = {}
        for i, sym in enumerate(symbols):
            out[sym.lower()] = {
                "symbol": sym.lower(),
                "name": f"MockETF-{sym}",
                "code": sym[2:],
                "price": 4.0 + i * 0.1,
                "prev_close": 4.05 + i * 0.1,
                "open": 4.02 + i * 0.1,
                "high": 4.08 + i * 0.1,
                "low": 3.96 + i * 0.1,
                "change_amt": -0.05,
                "change_pct": -1.95 if i == 0 else 0.45,
                "volume": 28000000,
                "turnover_yi": 95.0 if i == 0 else 28.0,
                "amplitude": 2.4,
                "quote_time": "2026-12-28 09:45",
                "source": "mock_live",
                "fetched_at": "09:45:00",
            }
        return out

    def batch_get_etf_histories(self, etf_codes: list[str], days: int = 750) -> dict[str, list[dict[str, Any]]]:
        base = date(2025, 1, 1)
        out = {}
        for idx, code in enumerate(etf_codes):
            rows = []
            for d in range(200):
                dt = (base + timedelta(days=d)).isoformat()
                close = 3.5 + (0.008 * d if idx % 2 == 0 else 0.002 * (200 - d))
                rows.append(
                    {
                        "date": dt,
                        "open": close * 0.995,
                        "close": round(close, 4),
                        "high": close * 1.01,
                        "low": close * 0.99,
                        "volume": 10000000,
                        "turnover": 40e8,
                        "change_pct": 0.2 if idx % 2 == 0 else -0.15,
                        "turnover_rate": 2.5,
                    }
                )
            out[code] = rows
        return out

    def get_etf_minute_series(self, tencent_symbol: str) -> dict[str, Any]:
        return {
            "symbol": tencent_symbol,
            "name": "沪深300ETF",
            "prev_close": 4.0,
            "points": [
                {"time": "09:30", "price": 4.01, "pct": 0.25, "volume": 10000},
                {"time": "10:00", "price": 3.96, "pct": -1.0, "volume": 25000},
            ],
            "source": "mock_live",
        }

    def get_market_fund_flow(self, days: int = 20) -> list[dict[str, Any]]:
        return [
            {
                "date": f"2026-12-{10 + i:02d}",
                "sh_close": 3550 + i * 5,
                "sh_pct": 0.3,
                "sz_pct": 0.4,
                "main_net_yi": 25.0,
                "main_net_pct": 0.8,
                "super_net_yi": 42.0,
                "super_net_pct": 1.2,
            }
            for i in range(10)
        ]

    def get_realtime_news(self, limit: int = 45, force_refresh: bool = False) -> list[dict[str, Any]]:
        return [
            {
                "title": "央行宣布降准并增持宽基ETF，利好A股与红利资产",
                "content": "中央汇金加大沪深300ETF净申购力度，高股息红利板块走强。",
                "published_at": "2026-12-28 09:35:00",
                "source": "财联社电报",
                "url": "",
            },
            {
                "title": "海外通胀反弹引发美联储加息担忧，科技股承压",
                "content": "美股纳斯达克短线承压，市场关注美联储利率路径。",
                "published_at": "2026-12-28 09:10:00",
                "source": "财联社电报",
                "url": "",
            },
        ]

    def lookup_fund_metadata(self, query: str) -> list[dict[str, Any]]:
        from backend.app.catalog import POPULAR_FUNDS

        return [f.to_dict() for f in POPULAR_FUNDS if query in f.fund_code or query in f.fund_name][:10]

    def get_fund_top_holdings(self, fund_code: str) -> list[dict[str, Any]]:
        return [{"stock_code": "600519", "stock_name": "贵州茅台", "weight_pct": 5.2, "quarter": "2026Q3"}]

    def get_etf_history(self, etf_code: str, days: int = 750) -> list[dict[str, Any]]:
        return self.batch_get_etf_histories([etf_code], days=days).get(etf_code, [])

    def get_csi300_erp_raw(self) -> dict[str, Any]:
        return {
            "csi300_pe": 13.99,
            "csi300_div_yield_pct": 2.96,
            "bond_10y_yield_pct": 1.80,
            "pe_date": "2026-12-25",
            "bond_source": "mock",
        }

    def batch_get_latest_official_navs(
        self,
        fund_codes: list[str],
        force_refresh: bool = False,
    ) -> dict[str, dict[str, Any]]:
        if hasattr(self, "nav_overrides"):
            return {c: self.nav_overrides[c] for c in fund_codes if c in self.nav_overrides}
        return {}


def test_xirr_calculation() -> None:
    cfs = [(date(2025, 1, 1), -10000.0), (date(2026, 1, 1), 11200.0)]
    xirr = calculate_xirr(cfs)
    assert xirr is not None
    assert 11.8 <= xirr <= 12.2


def test_unknown_fund_never_silently_maps_to_csi300() -> None:
    # Regression test for P0 bug: unknown code must stay unmapped instead of silently mapping to 510300
    unknown = infer_mapping_from_name("999888", "", "")
    assert unknown["mapping_status"] == "unmapped"
    assert unknown["etf_code"] == ""

    # 021533 must resolve accurately to semiconductor equipment C class -> 159516
    semi = infer_mapping_from_name("021533", "天弘半导体设备指数C", "指数型-股票")
    assert semi["share_class"] == "C"
    assert semi["category"] == "行业主题"
    assert semi["etf_code"] == "159516"
    assert semi["mapping_status"] == "confirmed"

    # Missing history or unmapped must NEVER fake temperature=50
    m_unmapped = compute_etf_metrics([], None, "混合/待确认", mapping_status="unmapped")
    assert m_unmapped["temperature"] is None
    assert m_unmapped["data_ready"] is False
    m_missing = compute_etf_metrics([], None, "A股宽基", mapping_status="confirmed")
    assert m_missing["temperature"] is None
    assert m_missing["data_ready"] is False


def test_etf_metrics_budget_cap_and_sector_guardrail() -> None:
    hist_low = [
        {"date": f"2026-01-{(i % 28) + 1:02d}", "close": 5.0 - i * 0.012, "volume": 1000, "turnover": 1e9, "change_pct": -0.3}
        for i in range(150)
    ]
    m_low = compute_etf_metrics(hist_low, {"price": 3.1, "change_pct": -1.2, "volume": 2200, "source": "mock_live"}, "A股宽基")
    assert m_low["temperature"] is not None and m_low["temperature"] < 30
    assert m_low["audit"]["history_days"] == 150

    hist_hot = [
        {"date": f"2026-01-{(i % 28) + 1:02d}", "close": 2.0 + i * 0.02, "volume": 1000, "turnover": 1e9, "change_pct": 0.5}
        for i in range(150)
    ]
    m_hot = compute_etf_metrics(hist_hot, {"price": 5.2, "change_pct": 1.8, "volume": 1100, "source": "mock_live"}, "海外QDII")
    assert m_hot["temperature"] is not None and m_hot["temperature"] > 78

    m_sector_low = compute_etf_metrics(hist_low, {"price": 3.1, "change_pct": -1.0, "volume": 1200, "source": "mock_live"}, "行业主题")
    m_unmapped = compute_etf_metrics([], None, "混合/待确认", mapping_status="unmapped")

    # Test budget cap (odd budget 1015 must NEVER be exceeded) + sector cap + unmapped skip
    plan = generate_dca_action_plan(
        [
            {"fund_code": "110020", "fund_name": "沪深300联接", "category": "A股宽基", "mapping_status": "confirmed", "current_amount": 5000, "target_weight": 35, "profit_pct": -5, "stop_profit_pct": 25, "metrics": m_low},
            {"fund_code": "007466", "fund_name": "红利低波联接", "category": "红利稳健", "mapping_status": "confirmed", "current_amount": 5000, "target_weight": 35, "profit_pct": 2, "stop_profit_pct": 25, "metrics": m_low},
            {"fund_code": "021533", "fund_name": "天弘半导体设备指数C", "category": "行业主题", "mapping_status": "confirmed", "current_amount": 8000, "target_weight": 15, "profit_pct": -8, "stop_profit_pct": 25, "metrics": m_sector_low},
            {"fund_code": "270042", "fund_name": "纳指联接", "category": "海外QDII", "mapping_status": "confirmed", "current_amount": 15000, "target_weight": 15, "profit_pct": 32, "stop_profit_pct": 25, "metrics": m_hot},
            {"fund_code": "999888", "fund_name": "未识别基金 999888", "category": "混合/待确认", "mapping_status": "unmapped", "current_amount": 2000, "target_weight": 0, "profit_pct": 0, "stop_profit_pct": 25, "metrics": m_unmapped},
        ],
        {"dca_budget": 1015.0, "max_sector_weight_pct": 15.0},
    )
    assert plan["total_allocated"] <= 1015.0
    by_code = {i["fund_code"]: i for i in plan["items"]}
    assert by_code["021533"]["action"] == "单行业触顶暂缓"
    assert by_code["021533"]["suggested_amount"] == 0.0
    assert by_code["999888"]["action"] == "待确认暂不建议"
    assert by_code["999888"]["suggested_amount"] == 0.0
    assert by_code["270042"]["action"] == "触发分批止盈"


def test_sector_post_investment_cap_enforced() -> None:
    """Regression test for Codex P0-4: pre-investment 14% (<15%), budget 3000 must NOT push post-weight >15%."""
    hist_low = [
        {"date": f"2026-01-{(i % 28) + 1:02d}", "close": 5.0 - i * 0.012, "volume": 1000, "turnover": 1e9, "change_pct": -0.3}
        for i in range(150)
    ]
    hist_hot = [
        {"date": f"2026-01-{(i % 28) + 1:02d}", "close": 2.0 + i * 0.02, "volume": 1000, "turnover": 1e9, "change_pct": 0.5}
        for i in range(150)
    ]
    m_sector_low = compute_etf_metrics(hist_low, {"price": 3.1, "change_pct": -1.0, "volume": 1200, "source": "mock_live"}, "行业主题")
    m_broad_hot = compute_etf_metrics(hist_hot, {"price": 5.2, "change_pct": 1.5, "volume": 1000, "source": "mock_live"}, "A股宽基")

    plan = generate_dca_action_plan(
        [
            {"fund_code": "021533", "fund_name": "天弘半导体设备指数C", "category": "行业主题", "mapping_status": "confirmed", "current_amount": 1400, "target_weight": 15, "profit_pct": -5, "stop_profit_pct": 25, "metrics": m_sector_low},
            {"fund_code": "110020", "fund_name": "沪深300联接", "category": "A股宽基", "mapping_status": "confirmed", "current_amount": 8600, "target_weight": 85, "profit_pct": 10, "stop_profit_pct": 25, "metrics": m_broad_hot},
        ],
        {"dca_budget": 3000.0, "max_sector_weight_pct": 15.0},
    )
    by_code = {i["fund_code"]: i for i in plan["items"]}
    add_sector = by_code["021533"]["suggested_amount"]
    post_weight = (1400 + add_sector) / (10000 + plan["total_allocated"]) * 100.0
    assert post_weight <= 15.01
    assert plan["total_allocated"] <= 3000.0
    assert plan["reserve_cash"] > 2000.0


def test_smart_money_news_and_7d_fee() -> None:
    mock = MockMarketService()
    quotes = mock.get_realtime_etf_quotes(["sh510300", "sh510310", "sh510050", "sh510500", "sh512100", "sz159915"])
    hists = mock.batch_get_etf_histories(["510300", "510310", "510050", "510500", "512100", "159915"])
    radar = compute_smart_money_radar(quotes, hists, mock.get_market_fund_flow())
    assert 0 <= radar["radar_score"] <= 100
    assert len(radar["broad_etfs"]) == 6

    news = classify_news_items(mock.get_realtime_news(), {"A股宽基", "海外QDII"})
    assert news[0]["sentiment"] == "bullish"
    assert news[1]["sentiment"] == "bearish"

    assert has_recent_7d_buy([{"tx_type": "buy", "tx_date": "2026-12-25"}], today=date(2026, 12, 28)) is True
    assert has_recent_7d_buy([{"tx_type": "buy", "tx_date": "2026-12-10"}], today=date(2026, 12, 28)) is False


def test_trading_window_states() -> None:
    win_decision = get_alipay_trading_window(datetime(2026, 12, 28, 14, 40))
    assert win_decision["is_decision_window"] is True
    win_after = get_alipay_trading_window(datetime(2026, 12, 28, 16, 10))
    assert win_after["phase"] == "after_hours"


def test_api_end_to_end_and_patch(tmp_path: Path) -> None:
    test_db = Database(tmp_path / "test.db")
    app = create_app(database=test_db, market=MockMarketService())  # type: ignore[arg-type]
    client = TestClient(app)

    r = client.get("/api/dashboard")
    assert r.status_code == 200
    data = r.json()
    assert data["summary"]["holding_count"] == 6
    assert data["data_freshness"]["is_live"] is True

    # Add unmapped fund -> must NOT map to 510300, must show unmapped_count == 1
    r_unk = client.post("/api/holdings", json={"fund_code": "999888", "cost_amount": 2000, "current_amount": 2000})
    assert r_unk.status_code == 200
    assert r_unk.json()["holding"]["mapping_status"] == "unmapped"
    assert r_unk.json()["holding"]["etf_code"] == ""

    # Manually bind ETF via PATCH endpoint -> becomes manual, and MUST NOT be overwritten by legacy repair
    r_patch = client.patch(
        "/api/holdings/999888",
        json={"fund_name": "场外基金 021533", "etf_code": "512480", "current_amount": 2200, "target_weight": 12},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["holding"]["mapping_status"] == "manual"
    assert r_patch.json()["holding"]["etf_code"] == "512480"
    stale_version = r_patch.json()["holding"]["version"]

    # Optimistic lock: recording a transaction bumps version, so stale PATCH must return 409 Conflict
    r_tx = client.post(
        "/api/transactions",
        json={"fund_code": "999888", "tx_date": "2026-12-27", "tx_type": "buy", "amount": 1000},
    )
    assert r_tx.status_code == 200
    r_stale = client.patch(
        "/api/holdings/999888",
        json={"current_amount": 2200, "expected_version": stale_version},
    )
    assert r_stale.status_code == 409

    # Legacy broken "场外基金 021533" (non-manual) auto-repairs on dashboard load without touching manual 999888
    test_db.set_setting("app_meta", {"seeded_demo": True, "legacy_repaired_v2": False})
    test_db.upsert_holding(
        {
            "fund_code": "021533",
            "fund_name": "场外基金 021533",
            "category": "A股宽基",
            "share_class": "A",
            "etf_code": "510300",
            "etf_market": "sh",
            "etf_name": "沪深300ETF华泰柏瑞",
            "index_code": "000300",
            "index_name": "沪深300",
            "is_qdii": 0,
            "mapping_status": "confirmed",
            "cost_amount": 10000,
            "current_amount": 10500,
            "shares": 0,
            "target_weight": 15,
            "stop_profit_pct": 25,
            "is_demo": 0,
            "first_buy_date": "2026-12-25",
            "notes": "",
        }
    )
    r_dash2 = client.get("/api/dashboard")
    assert r_dash2.status_code == 200
    h_021533 = next(h for h in r_dash2.json()["holdings"] if h["fund_code"] == "021533")
    h_999888 = next(h for h in r_dash2.json()["holdings"] if h["fund_code"] == "999888")
    assert h_021533["fund_name"] == "天弘半导体设备指数C"
    assert h_021533["share_class"] == "C"
    assert h_021533["etf_code"] == "159516"
    assert h_999888["etf_code"] == "512480"  # manual binding preserved!

    # Offline legacy broken record ("场外基金 999889" -> 510300) when lookup fails must clear 510300 -> unmapped & remain retryable
    test_db.set_setting("app_meta", {"seeded_demo": True, "legacy_repaired_v2": False})
    test_db.upsert_holding(
        {
            "fund_code": "999888",
            "fund_name": "场外基金 999888",
            "category": "A股宽基",
            "share_class": "A",
            "etf_code": "510300",
            "etf_market": "sh",
            "etf_name": "沪深300ETF华泰柏瑞",
            "index_code": "000300",
            "index_name": "沪深300",
            "is_qdii": 0,
            "mapping_status": "confirmed",
            "cost_amount": 5000,
            "current_amount": 5000,
            "shares": 0,
            "target_weight": 10,
            "stop_profit_pct": 25,
            "is_demo": 0,
            "first_buy_date": "2026-12-25",
            "notes": "",
        }
    )
    r_dash3 = client.get("/api/dashboard")
    assert r_dash3.status_code == 200
    h_999_cleared = next(h for h in r_dash3.json()["holdings"] if h["fund_code"] == "999888")
    assert h_999_cleared["mapping_status"] == "unmapped"
    assert h_999_cleared["etf_code"] == ""
    assert test_db.get_setting("app_meta", {}).get("legacy_repaired_v2") is False

    assert client.get("/api/watchlist").status_code == 200
    assert client.get("/api/radar").status_code == 200
    assert client.get("/api/news").status_code == 200
    assert client.post("/api/ai/review").status_code == 200


def test_v3_accounting_sell_proportional_and_backfill(tmp_path: Path) -> None:
    """Regression tests for V2/V3 accounting P0s: proportional sell, full liquidation rollback, oversell block, backfill rollback guard, concurrency, profile switch & sniper preserve."""
    import concurrent.futures

    test_db = Database(tmp_path / "acct.db")
    app = create_app(database=test_db, market=MockMarketService())  # type: ignore[arg-type]
    client = TestClient(app)

    client.post("/api/holdings", json={"fund_code": "110020", "cost_amount": 10000, "current_amount": 15000, "target_weight": 50})
    # 1. Partial sell 5000 (1/3 of 15000): remaining cost MUST be ~6666.67, NOT 5000
    r_sell = client.post(
        "/api/transactions",
        json={"fund_code": "110020", "tx_date": "2026-12-28", "tx_type": "sell", "amount": 5000, "sync_holding": True},
    )
    assert r_sell.status_code == 200
    h = r_sell.json()["holding"]
    assert abs(h["current_amount"] - 10000.0) < 0.01
    assert abs(h["cost_amount"] - 6666.67) < 0.05

    # 2. Oversell MUST be rejected with 400 — even 1 cent (0.01) over current_amount!
    r_over = client.post(
        "/api/transactions",
        json={"fund_code": "110020", "tx_date": "2026-12-28", "tx_type": "sell", "amount": 10000.01, "sync_holding": True},
    )
    assert r_over.status_code == 400

    # 3. Historical backfill with sync_holding=False MUST NOT touch holding, and rollback=true MUST be ignored
    r_hist = client.post(
        "/api/transactions",
        json={"fund_code": "110020", "tx_date": "2025-06-01", "tx_type": "buy", "amount": 4000, "sync_holding": False},
    )
    assert r_hist.status_code == 200
    assert abs(r_hist.json()["holding"]["current_amount"] - 10000.0) < 0.01
    assert r_hist.json()["transaction"]["synced_holding"] == 0

    hist_id = r_hist.json()["transaction"]["id"]
    r_del_hist = client.delete(f"/api/transactions/{hist_id}?rollback=true")
    assert r_del_hist.status_code == 200
    assert r_del_hist.json()["rolled_back"] is False
    after_hist_del = test_db.get_holding("110020")
    assert after_hist_del is not None
    assert abs(after_hist_del["current_amount"] - 10000.0) < 0.01
    assert abs(after_hist_del["cost_amount"] - 6666.67) < 0.05

    # 4. Rollback partial sell restores exact 15000 / 10000
    sell_tx_id = r_sell.json()["transaction"]["id"]
    r_del = client.delete(f"/api/transactions/{sell_tx_id}?rollback=true")
    assert r_del.status_code == 200 and r_del.json()["rolled_back"] is True
    restored = test_db.get_holding("110020")
    assert restored is not None
    assert abs(restored["current_amount"] - 15000.0) < 0.01
    assert abs(restored["cost_amount"] - 10000.0) < 0.01

    # 5. Full liquidation sell (15000) then rollback MUST restore original cost 10000 (NOT 15000!)
    r_full = client.post(
        "/api/transactions",
        json={"fund_code": "110020", "tx_date": "2026-12-28", "tx_type": "sell", "amount": 15000, "sync_holding": True},
    )
    assert r_full.status_code == 200
    assert r_full.json()["holding"]["cost_amount"] == 0.0
    assert r_full.json()["holding"]["current_amount"] == 0.0
    full_tx_id = r_full.json()["transaction"]["id"]
    r_undo_full = client.delete(f"/api/transactions/{full_tx_id}?rollback=true")
    assert r_undo_full.status_code == 200 and r_undo_full.json()["rolled_back"] is True
    restored_full = test_db.get_holding("110020")
    assert restored_full is not None
    assert abs(restored_full["cost_amount"] - 10000.0) < 0.01
    assert abs(restored_full["current_amount"] - 15000.0) < 0.01

    # 6. Concurrent buys (100 and 200) MUST both add up (+300), and concurrent duplicate deletes MUST roll back only once
    def _do_buy(amt: float) -> int:
        res = test_db.add_transaction_atomic(
            {"fund_code": "110020", "tx_date": "2026-12-28", "tx_type": "buy", "amount": amt, "shares": 0, "nav": 0, "fee": 0, "notes": ""},
            sync_holding=True,
        )
        assert res is not None
        return int(res[0]["id"])

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_do_buy, 100.0)
        f2 = pool.submit(_do_buy, 200.0)
        tx1_id, tx2_id = f1.result(), f2.result()

    after_conc_buy = test_db.get_holding("110020")
    assert after_conc_buy is not None
    assert abs(after_conc_buy["cost_amount"] - 10300.0) < 0.01
    assert abs(after_conc_buy["current_amount"] - 15300.0) < 0.01

    # 6b. Rolling back an EARLIER synced tx (non-latest) MUST be rejected with 400
    older_id, latest_id = min(tx1_id, tx2_id), max(tx1_id, tx2_id)
    r_mid_undo = client.delete(f"/api/transactions/{older_id}?rollback=true")
    assert r_mid_undo.status_code == 400

    # 6c. Concurrent duplicate deletes on the latest synced tx MUST roll back only once
    latest_amt = 200.0 if latest_id == tx2_id else 100.0
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        d1 = pool.submit(test_db.delete_transaction_atomic, latest_id, True)
        d2 = pool.submit(test_db.delete_transaction_atomic, latest_id, True)
        res_pair = [d1.result(), d2.result()]
    assert sorted(res_pair) == [(False, False), (True, True)]
    after_conc_del = test_db.get_holding("110020")
    assert after_conc_del is not None
    expected_cost = round(10300.0 - latest_amt, 2)
    expected_curr = round(15300.0 - latest_amt, 2)
    assert abs(after_conc_del["cost_amount"] - expected_cost) < 0.01
    assert abs(after_conc_del["current_amount"] - expected_curr) < 0.01

    # 6d. Legacy transaction missing cost_delta/curr_delta MUST forbid rollback (400), while plain delete works
    legacy_tx = test_db.add_transaction(
        {"fund_code": "110020", "tx_date": "2026-01-01", "tx_type": "sell", "amount": 5000.0, "shares": 0, "nav": 0, "fee": 0, "notes": "legacy"}
    )
    r_leg_rb = client.delete(f"/api/transactions/{legacy_tx['id']}?rollback=true")
    assert r_leg_rb.status_code == 400
    r_leg_del = client.delete(f"/api/transactions/{legacy_tx['id']}?rollback=false")
    assert r_leg_del.status_code == 200
    after_leg = test_db.get_holding("110020")
    assert after_leg is not None
    assert abs(after_leg["cost_amount"] - expected_cost) < 0.01

    # 7. Risk profile switch MUST NOT overwrite holding cost/current_amount
    r_prof = client.post("/api/plan/risk-profile/conservative")
    assert r_prof.status_code == 200
    after_prof = test_db.get_holding("110020")
    assert after_prof is not None
    assert abs(after_prof["cost_amount"] - expected_cost) < 0.01
    assert abs(after_prof["current_amount"] - expected_curr) < 0.01
    assert after_prof["stop_profit_pct"] == 15.0

    # 8. Radar quick-add (preserve_existing=True) MUST NOT overwrite user's custom sniper settings
    r_s1 = client.post(
        "/api/watchlist-targets",
        json={"fund_code": "000216", "target_temp_below": 20, "target_vol_ratio": 3.0, "notes": "keep"},
    )
    assert r_s1.status_code == 200
    r_s2 = client.post(
        "/api/watchlist-targets",
        json={"fund_code": "000216", "target_temp_below": 35, "target_vol_ratio": 1.5, "notes": "", "preserve_existing": True},
    )
    assert r_s2.status_code == 200 and r_s2.json()["already_exists"] is True
    kept = r_s2.json()["target"]
    assert kept["target_temp_below"] == 20.0
    assert kept["target_vol_ratio"] == 3.0
    assert kept["notes"] == "keep"


def test_v3_intraday_projection_bond_track_sell_plan_and_v3_endpoints(tmp_path: Path) -> None:
    # Intraday progress at 13:30 = 150/240 = 0.625 -> projected volume is 1.6x raw
    prog = intraday_trading_progress(datetime(2026, 12, 28, 13, 30))
    assert abs(prog - 0.625) < 0.01

    # Bond ETF with high temperature MUST stay steady ballast, NEVER halted as equity bubble
    hist_hot = [
        {"date": f"2026-01-{(i % 28) + 1:02d}", "close": 110.0 + i * 0.1, "volume": 1000, "turnover": 1e9, "change_pct": 0.1}
        for i in range(150)
    ]
    m_bond = compute_etf_metrics(hist_hot, {"price": 125.0, "change_pct": 0.05, "volume": 1000, "source": "mock_live"}, "固收债基")
    plan = generate_dca_action_plan(
        [
            {"fund_code": "019524", "fund_name": "30年国债联接A", "category": "固收债基", "mapping_status": "confirmed", "current_amount": 1000, "target_weight": 100, "profit_pct": 4, "stop_profit_pct": 25, "metrics": m_bond},
        ],
        {"dca_budget": 1000.0},
    )
    assert plan["items"][0]["action"] == "稳健压舱定投"
    assert plan["items"][0]["suggested_amount"] > 0

    # Sell plan triggers for profitable hot holding + ERP & stress test & opinion verifier
    m_hot_eq = compute_etf_metrics(hist_hot, {"price": 125.0, "change_pct": 1.0, "volume": 1000, "source": "mock_live"}, "海外QDII")
    sell = generate_sell_action_plan(
        [{"fund_code": "270042", "fund_name": "纳指联接", "category": "海外QDII", "mapping_status": "confirmed", "current_amount": 10000, "profit_pct": 32.0, "stop_profit_pct": 25.0, "weight_pct": 20.0, "has_7d_fee_risk": True, "metrics": m_hot_eq}],
        {"stop_profit_pct": 25.0, "trailing_stop_pct": 8.0},
    )
    assert len(sell["items"]) == 1
    assert sell["items"][0]["has_7d_fee_risk"] is True

    erp = compute_erp_thermometer({"csi300_pe": 13.99, "csi300_div_yield_pct": 2.96, "bond_10y_yield_pct": 1.80, "pe_date": "2026-12-25", "bond_source": "test"})
    assert erp["available"] is True and erp["erp_pct"] > 5.0

    # Full V3 endpoints smoke test
    test_db = Database(tmp_path / "v3.db")
    app = create_app(database=test_db, market=MockMarketService())  # type: ignore[arg-type]
    client = TestClient(app)
    dash = client.get("/api/dashboard").json()
    assert "sell_plan" in dash and "stress_test" in dash and "risk_profiles" in dash
    assert client.post("/api/watchlist-targets", json={"fund_code": "021533", "target_temp_below": 35}).status_code == 200
    assert len(client.get("/api/watchlist").json()["sniper_targets"]) == 1
    assert client.get("/api/holdings/110020/detail").status_code == 200
    rad = client.get("/api/radar").json()
    assert len(rad["sector_board"]) == 18 and rad["erp"]["available"] is True
    ver = client.post("/api/ai/verify-opinion", json={"opinion_text": "大V喊你满仓追高半导体和红利低波"}).json()
    assert len(ver["matched_sectors"]) >= 2
    assert client.post("/api/plan/risk-profile/conservative").status_code == 200


def test_v4_auto_nav_sync_premarket_guard_and_strict_diagnosis(tmp_path: Path) -> None:
    """V4 tests: official NAV anchor/roll + buy/sell/rollback shares sync + pre-market zeroing + honest XIRR + strict tech-heavy diagnosis."""
    from backend.app.main import build_portfolio_snapshot

    test_db = Database(tmp_path / "v4.db")
    mock = MockMarketService()
    app = create_app(database=test_db, market=mock)  # type: ignore[arg-type]
    client = TestClient(app)

    client.post("/api/demo/clear")
    # 1. Auto official NAV anchor & next-day roll
    mock.nav_overrides = {"110020": {"fund_code": "110020", "nav_price": 2.0, "nav_date": "2026-12-25", "daily_change_pct": 0.1}}
    client.post("/api/holdings", json={"fund_code": "110020", "cost_amount": 10000, "current_amount": 10000, "target_weight": 50})
    r_sync1 = client.post("/api/holdings/sync-nav")
    assert r_sync1.status_code == 200 and r_sync1.json()["synced_count"] == 1
    h1 = test_db.get_holding("110020")
    assert h1 is not None and abs(h1["shares"] - 5000.0) < 0.01 and h1["nav_date"] == "2026-12-25"
    assert abs(h1["current_amount"] - 10000.0) < 0.01  # Anchor day must NOT alter user amount

    # Next trading day NAV rises 5% to 2.10 -> current_amount auto-rolls to 10500.0
    mock.nav_overrides = {"110020": {"fund_code": "110020", "nav_price": 2.10, "nav_date": "2026-12-28", "daily_change_pct": 5.0}}
    r_sync2 = client.post("/api/holdings/sync-nav")
    assert r_sync2.status_code == 200
    h2 = test_db.get_holding("110020")
    assert h2 is not None and abs(h2["current_amount"] - 10500.0) < 0.01 and h2["nav_date"] == "2026-12-28"
    assert abs(h2["cost_amount"] - 10000.0) < 0.01

    # Buy +2100 -> shares increase by +1000 to 6000; rollback restores exact 5000 shares
    r_buy = client.post(
        "/api/transactions",
        json={"fund_code": "110020", "tx_date": "2026-12-28", "tx_type": "buy", "amount": 2100, "sync_holding": True},
    )
    assert r_buy.status_code == 200
    assert abs(r_buy.json()["holding"]["shares"] - 6000.0) < 0.05
    buy_id = r_buy.json()["transaction"]["id"]
    assert client.delete(f"/api/transactions/{buy_id}?rollback=true").status_code == 200
    h3 = test_db.get_holding("110020")
    assert h3 is not None and abs(h3["shares"] - 5000.0) < 0.05

    # P0-1: Cross-NAV-day rollback MUST recompute current_amount from remaining shares * current NAV (NOT curr - amount!)
    # 100 shares @ nav 2.0 -> buy 110 (+55 shares = 155 shares) -> next day nav 2.2 (curr = 341) -> rollback buy => 100 * 2.2 = 220!
    client.post("/api/holdings", json={"fund_code": "007466", "cost_amount": 200, "current_amount": 200, "shares": 100, "target_weight": 20})
    mock.nav_overrides = {"007466": {"fund_code": "007466", "nav_price": 2.0, "nav_date": "2026-12-25", "daily_change_pct": 0.0}}
    client.post("/api/holdings/sync-nav")
    r_cbuy = client.post(
        "/api/transactions",
        json={"fund_code": "007466", "tx_date": "2026-12-25", "tx_type": "buy", "amount": 110, "sync_holding": True},
    )
    assert r_cbuy.status_code == 200
    cbuy_id = r_cbuy.json()["transaction"]["id"]
    mock.nav_overrides = {"007466": {"fund_code": "007466", "nav_price": 2.2, "nav_date": "2026-12-28", "daily_change_pct": 10.0}}
    client.post("/api/holdings/sync-nav")
    assert client.delete(f"/api/transactions/{cbuy_id}?rollback=true").status_code == 200
    h_cross = test_db.get_holding("007466")
    assert h_cross is not None
    assert abs(h_cross["shares"] - 100.0) < 0.01
    assert abs(h_cross["current_amount"] - 220.0) < 0.01  # NOT 231!

    # P0-2: Pre-anchor transaction rollback after NAV anchor MUST be rejected with 400 (prevents phantom shares!)
    client.post("/api/holdings", json={"fund_code": "000216", "cost_amount": 200, "current_amount": 200, "target_weight": 20})
    r_pre = client.post(
        "/api/transactions",
        json={"fund_code": "000216", "tx_date": "2026-12-24", "tx_type": "buy", "amount": 110, "sync_holding": True},
    )
    pre_id = r_pre.json()["transaction"]["id"]
    mock.nav_overrides = {"000216": {"fund_code": "000216", "nav_price": 2.0, "nav_date": "2026-12-25", "daily_change_pct": 0.0}}
    client.post("/api/holdings/sync-nav")
    assert client.delete(f"/api/transactions/{pre_id}?rollback=true").status_code == 400

    # P0-3 & P0-4: First NAV sync preserves explicitly entered shares (90 != 100); buy honors explicit shares/nav (50 shares @ 2.2)
    client.post("/api/holdings", json={"fund_code": "019524", "cost_amount": 200, "current_amount": 200, "shares": 90, "target_weight": 10})
    mock.nav_overrides = {"019524": {"fund_code": "019524", "nav_price": 2.0, "nav_date": "2026-12-25", "daily_change_pct": 0.0}}
    client.post("/api/holdings/sync-nav")
    h_exp = test_db.get_holding("019524")
    assert h_exp is not None and abs(h_exp["shares"] - 90.0) < 0.01  # Preserved 90, NOT overwritten to 100!

    r_tx_exp = client.post(
        "/api/transactions",
        json={"fund_code": "019524", "tx_date": "2026-12-25", "tx_type": "buy", "amount": 110, "nav": 2.2, "shares": 50, "sync_holding": True},
    )
    assert r_tx_exp.status_code == 200
    assert abs(r_tx_exp.json()["holding"]["shares"] - 140.0) < 0.01  # 90 + 50, NOT 90 + 55!

    # Round-2 P0-2: Same-day rollback restores exact original user amount (200, NOT 90*2.0=180!)
    tx_exp_id = r_tx_exp.json()["transaction"]["id"]
    assert client.delete(f"/api/transactions/{tx_exp_id}?rollback=true").status_code == 200
    h_same_rb = test_db.get_holding("019524")
    assert h_same_rb is not None
    assert abs(h_same_rb["shares"] - 90.0) < 0.01
    assert abs(h_same_rb["current_amount"] - 200.0) < 0.01

    # Round-2 P0-1: Pre-anchor buy with explicit shares on unanchored holding (shares=0, curr=200)
    # must NOT drop prior 200 yuan's shares when first NAV anchors at 2.0 and rolls to 2.2 (155*2.2 = 341)!
    client.post("/api/holdings", json={"fund_code": "510300", "cost_amount": 200, "current_amount": 200, "target_weight": 10})
    r_pre_exp = client.post(
        "/api/transactions",
        json={"fund_code": "510300", "tx_date": "2026-12-24", "tx_type": "buy", "amount": 110, "shares": 55, "sync_holding": True},
    )
    assert r_pre_exp.status_code == 200
    mock.nav_overrides = {"510300": {"fund_code": "510300", "nav_price": 2.0, "nav_date": "2026-12-25", "daily_change_pct": 0.0}}
    client.post("/api/holdings/sync-nav")
    mock.nav_overrides = {"510300": {"fund_code": "510300", "nav_price": 2.2, "nav_date": "2026-12-28", "daily_change_pct": 10.0}}
    client.post("/api/holdings/sync-nav")
    h_pre_roll = test_db.get_holding("510300")
    assert h_pre_roll is not None
    assert abs(h_pre_roll["shares"] - 155.0) < 0.01
    assert abs(h_pre_roll["current_amount"] - 341.0) < 0.01  # NOT 121!

    # Clean up extra test holdings before section 2 & 3
    for c in ("007466", "000216", "019524", "510300"):
        client.delete(f"/api/holdings/{c}")

    # 2. Pre-market at 08:26 AM MUST zero out today_est_profit & set today_est_is_live=False; zero tx => xirr_pct is None
    snap_pre = build_portfolio_snapshot(test_db, mock, now=datetime(2026, 12, 29, 8, 26))  # type: ignore[arg-type]
    assert snap_pre["summary"]["today_est_is_live"] is False
    assert snap_pre["summary"]["today_est_profit"] == 0.0
    assert snap_pre["summary"]["today_est_pct"] == 0.0
    assert snap_pre["summary"]["xirr_pct"] is None

    # 3. Heavy-tech 0%-defensive portfolio MUST get strict low health_score, red flags, defensive_gap_cash & unified today_plan
    mock.nav_overrides = {}
    client.delete("/api/holdings/110020")
    client.post("/api/holdings", json={"fund_code": "021533", "cost_amount": 15000, "current_amount": 16200, "target_weight": 35, "first_buy_date": "2026-10-01"})
    client.post("/api/holdings", json={"fund_code": "008281", "cost_amount": 12000, "current_amount": 13800, "target_weight": 35, "first_buy_date": "2026-12-26"})
    client.post("/api/holdings", json={"fund_code": "110020", "cost_amount": 5000, "current_amount": 5200, "target_weight": 30, "first_buy_date": "2026-08-01"})

    snap_tech = build_portfolio_snapshot(test_db, mock, now=datetime(2026, 12, 28, 14, 40))  # type: ignore[arg-type]
    diag = snap_tech["diagnosis"]
    assert diag["is_missing_defensive"] is True
    assert diag["is_tech_heavy"] is True
    assert diag["health_score"] < 55
    assert len(diag["red_flags"]) >= 2
    assert snap_tech["action_plan"]["defensive_gap_cash"] > 0
    assert snap_tech["today_plan"]["defensive_fill_amount"] > 0
    # 008281 bought 2026-12-26 (<7 days from 2026-12-28) MUST be flagged with 7d fee risk!
    h_008281 = next(h for h in snap_tech["holdings"] if h["fund_code"] == "008281")
    assert h_008281["has_7d_fee_risk"] is True


def test_v5_cost_nav_recovery_ocr_backtest_and_notify(tmp_path: Path) -> None:
    """V5 tests: Alipay shares+cost_nav exact entry/edit, OCR self-healing, recovery clinic, 3Y backtest & webhook config."""
    from backend.app.services.notifier import format_today_plan_message
    from backend.app.services.screenshot_ocr import parse_alipay_ocr_lines

    # 1. OCR parser on real Windows OCR output of Alipay 021533 screenshot (including '乙 064.82' self-healing!)
    sample_lines = [
        "天 弘 半 导 体 材 料 设 备 指 数 C",
        "021533 中 高 风 险",
        "金 额 （ 元 ）",
        "4 ， 845 ． 51",
        "持 有 收 益 率 O",
        "一 10 ． 84 ％",
        "昨 日 收 益 （ 元 ） O",
        "一 1 2 ． 1 8",
        "持 有 收 益 （ 元 ） O",
        "一 588 · 81",
        "持 仓 成 本 价",
        "2 ． 6319",
        "持 有 份 额",
        "乙 064 ． 82",
        "基 金 净 值 2 ． 3467 （ 1 2 一 28 ）",
    ]
    parsed = parse_alipay_ocr_lines(sample_lines)
    assert parsed["fund_code"] == "021533"
    assert abs(parsed["current_amount"] - 4845.51) < 0.01
    assert abs(parsed["profit_amount"] - (-588.81)) < 0.01
    assert abs(parsed["cost_amount"] - 5434.32) < 0.01
    assert abs(parsed["cost_nav"] - 2.6319) < 0.0001
    assert abs(parsed["shares"] - 2064.82) < 0.02
    assert parsed["nav_date"] == "12-28"

    # 2. Precise shares + cost_nav holding entry & PATCH editing + recovery clinic
    test_db = Database(tmp_path / "v5.db")
    mock = MockMarketService()
    mock.nav_overrides = {"021533": {"fund_code": "021533", "nav_price": 2.3467, "nav_date": "2026-12-28", "daily_change_pct": -0.25}}
    app = create_app(database=test_db, market=mock)  # type: ignore[arg-type]
    client = TestClient(app)
    client.post("/api/demo/clear")

    r_add = client.post(
        "/api/holdings",
        json={"fund_code": "021533", "shares": 2064.82, "cost_nav": 2.6319, "current_amount": 4845.51, "target_weight": 15},
    )
    assert r_add.status_code == 200
    h = r_add.json()["holding"]
    assert abs(h["cost_amount"] - 5434.40) < 0.05
    assert abs(h["cost_nav"] - 2.6319) < 0.0001
    assert abs(h["shares"] - 2064.82) < 0.01

    # PATCH cost_nav updates cost_amount cleanly without wiping shares
    r_patch = client.patch(
        "/api/holdings/021533",
        json={"cost_nav": 2.50, "expected_version": h["version"]},
    )
    assert r_patch.status_code == 200
    hp = r_patch.json()["holding"]
    assert abs(hp["shares"] - 2064.82) < 0.01
    assert abs(hp["cost_amount"] - round(2064.82 * 2.50, 2)) < 0.05

    # Dashboard includes app_version 5.0.0 and recovery_plan for underwater 021533
    dash = client.get("/api/dashboard").json()
    assert dash["app_version"] == "5.0.0"
    rec = dash["recovery_plan"]
    assert rec["losing_count"] == 1
    assert rec["items"][0]["need_rise_pct"] > 5.0
    assert len(rec["items"][0]["simulations"]) == 3

    # 3. 3-year strategy backtest endpoint
    r_bt = client.get("/api/backtest")
    assert r_bt.status_code == 200
    bt = r_bt.json()
    assert bt["available"] is True
    assert len(bt["strategies"]) == 3
    assert len(bt["curve"]) >= 5

    # 4. Webhook notify config validation, atomic version guard & message formatting
    assert client.put("/api/notify/config", json={"enabled": True, "channel": "feishu", "webhook_url": "ftp://bad", "push_time": "14:35"}).status_code == 400
    r_nc1 = client.put("/api/notify/config", json={"enabled": True, "channel": "feishu", "webhook_url": "https://open.feishu.cn/open-apis/bot/v2/hook/demo-token-123456", "push_time": "14:35"})
    assert r_nc1.status_code == 200
    ver1 = r_nc1.json()["version"]
    # Simulate newer config saved concurrently -> stale version mark_notify_sent_if_version MUST fail & never clobber new URL
    r_nc2 = client.put("/api/notify/config", json={"enabled": False, "channel": "feishu", "webhook_url": "https://open.feishu.cn/open-apis/bot/v2/hook/new-token-999999", "push_time": "14:40"})
    assert r_nc2.status_code == 200 and r_nc2.json()["version"] == ver1 + 1
    assert test_db.mark_notify_sent_if_version(ver1, "2026-12-29") is False
    nc_latest = test_db.get_setting("notify_config", {})
    assert nc_latest["enabled"] is False and "new-token-999999" in nc_latest["webhook_url"]

    nc = client.get("/api/notify/config").json()["config"]
    assert nc["has_webhook"] is True and "****" in nc["webhook_masked"]
    title, body = format_today_plan_message(dash)
    assert "14:35" in title and "亏损回本提醒" in body

    # 5. Regression tests for Codex V5 P0-1, P0-2 & Round-2 P0s:
    # empty OR single-sided partial payload MUST NOT wipe existing holding's cost/value
    assert client.post("/api/holdings", json={"fund_code": "021533"}).status_code == 400
    assert client.post("/api/holdings", json={"fund_code": "021533", "current_amount": 180}).status_code == 400
    h_still = test_db.get_holding("021533")
    assert h_still is not None and h_still["current_amount"] > 4000 and h_still["cost_amount"] > 4000

    # Stale expected_version on manual notify test/send MUST return 409 Conflict!
    assert client.post("/api/notify/test", json={"expected_version": ver1}).status_code == 409
    assert client.post("/api/notify/send-now", json={"expected_version": ver1}).status_code == 409

    mock.nav_overrides = {}  # simulate official NAV failure
    r_zero_val = client.post("/api/holdings", json={"fund_code": "110020", "shares": 100, "cost_nav": 2.0})
    assert r_zero_val.status_code == 400

    # Backtest honors 100 yuan budget & 5% stop_profit (P1-1)
    r_bt_small = client.get("/api/backtest?budget=100&stop_profit_pct=5")
    assert r_bt_small.status_code == 200
    assert r_bt_small.json()["monthly_budget"] == 100.0
    assert r_bt_small.json()["stop_profit_pct"] == 5.0
