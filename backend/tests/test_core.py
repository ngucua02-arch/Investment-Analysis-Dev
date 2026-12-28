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
    compute_etf_metrics,
    compute_smart_money_radar,
    generate_dca_action_plan,
    get_alipay_trading_window,
    has_recent_7d_buy,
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
