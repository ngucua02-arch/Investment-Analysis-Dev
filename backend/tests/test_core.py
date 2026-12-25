"""Automated unit & API integration tests for Compound Compass backend."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from backend.app.db import Database
from backend.app.main import create_app
from backend.app.services.analytics import (
    calculate_xirr,
    classify_news_items,
    compute_etf_metrics,
    compute_smart_money_radar,
    generate_dca_action_plan,
    get_alipay_trading_window,
)


class MockMarketService:
    """Deterministic offline market service for fast, reliable API testing."""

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
                "quote_time": "20261225144500",
                "source": "mock_live",
                "fetched_at": "14:45:00",
            }
        return out

    def batch_get_etf_histories(self, etf_codes: list[str], days: int = 500) -> dict[str, list[dict[str, Any]]]:
        base = date(2026, 1, 1)
        out = {}
        for idx, code in enumerate(etf_codes):
            rows = []
            for d in range(160):
                dt = (base + timedelta(days=d)).isoformat()
                # Create varied slopes so temperature & correlation differ across funds
                close = 3.5 + (0.008 * d if idx % 2 == 0 else 0.002 * (160 - d))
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
                "published_at": "2026-12-25 14:35:00",
                "source": "财联社电报",
                "url": "",
            },
            {
                "title": "海外通胀反弹引发美联储加息担忧，科技股承压",
                "content": "美股纳斯达克短线承压，市场关注美联储利率路径。",
                "published_at": "2026-12-25 14:10:00",
                "source": "财联社电报",
                "url": "",
            },
        ]

    def lookup_fund_metadata(self, query: str) -> list[dict[str, Any]]:
        from backend.app.catalog import POPULAR_FUNDS

        return [f.to_dict() for f in POPULAR_FUNDS if query in f.fund_code or query in f.fund_name][:10]

    def get_fund_top_holdings(self, fund_code: str) -> list[dict[str, Any]]:
        return [{"stock_code": "600519", "stock_name": "贵州茅台", "weight_pct": 5.2, "quarter": "2026Q3"}]

    def _fetch_live_fund_name(self, fund_code: str) -> str:
        return f"测试基金 {fund_code}"


def test_xirr_calculation() -> None:
    cfs = [
        (date(2025, 1, 1), -10000.0),
        (date(2026, 1, 1), 11200.0),
    ]
    xirr = calculate_xirr(cfs)
    assert xirr is not None
    assert 11.8 <= xirr <= 12.2


def test_etf_metrics_and_dca_plan() -> None:
    # Falling series -> low temperature -> good buying timing
    hist = [
        {"date": f"2026-01-{(i % 28) + 1:02d}", "close": 5.0 - i * 0.012, "volume": 1000, "turnover": 1e9, "change_pct": -0.3}
        for i in range(150)
    ]
    m_low = compute_etf_metrics(hist, {"price": 3.1, "change_pct": -1.2, "volume": 2200}, "A股宽基")
    assert m_low["temperature"] < 30
    assert m_low["timing_score"] >= 70

    # Rising hot series -> high temperature
    hist_hot = [
        {"date": f"2026-01-{(i % 28) + 1:02d}", "close": 2.0 + i * 0.02, "volume": 1000, "turnover": 1e9, "change_pct": 0.5}
        for i in range(150)
    ]
    m_hot = compute_etf_metrics(hist_hot, {"price": 5.2, "change_pct": 1.8, "volume": 1100}, "海外QDII")
    assert m_hot["temperature"] > 78

    plan = generate_dca_action_plan(
        [
            {"fund_code": "110020", "fund_name": "沪深300联接", "category": "A股宽基", "current_amount": 5000, "target_weight": 50, "profit_pct": -5, "stop_profit_pct": 25, "metrics": m_low},
            {"fund_code": "270042", "fund_name": "纳指联接", "category": "海外QDII", "current_amount": 15000, "target_weight": 50, "profit_pct": 32, "stop_profit_pct": 25, "metrics": m_hot},
        ],
        {"dca_budget": 3000.0},
    )
    by_code = {i["fund_code"]: i for i in plan["items"]}
    assert by_code["110020"]["suggested_amount"] > by_code["270042"]["suggested_amount"]
    assert by_code["270042"]["action"] == "触发分批止盈"


def test_smart_money_and_news_sentiment() -> None:
    mock = MockMarketService()
    quotes = mock.get_realtime_etf_quotes(["sh510300", "sh510310", "sh510050", "sh510500", "sh512100", "sz159915"])
    hists = mock.batch_get_etf_histories(["510300", "510310", "510050", "510500", "512100", "159915"])
    radar = compute_smart_money_radar(quotes, hists, mock.get_market_fund_flow())
    assert 0 <= radar["radar_score"] <= 100
    assert len(radar["broad_etfs"]) == 6

    news = classify_news_items(mock.get_realtime_news(), {"A股宽基", "海外QDII"})
    assert news[0]["sentiment"] == "bullish"
    assert news[0]["relates_to_portfolio"] is True
    assert news[1]["sentiment"] == "bearish"


def test_trading_window_states() -> None:
    win_decision = get_alipay_trading_window(datetime(2026, 12, 25, 14, 40))  # Friday 14:40
    assert win_decision["is_decision_window"] is True
    win_after = get_alipay_trading_window(datetime(2026, 12, 25, 16, 10))
    assert win_after["phase"] == "after_hours"


def test_api_end_to_end(tmp_path: Path) -> None:
    test_db = Database(tmp_path / "test.db")
    app = create_app(database=test_db, market=MockMarketService())  # type: ignore[arg-type]
    client = TestClient(app)

    # First call seeds demo portfolio automatically
    r = client.get("/api/dashboard")
    assert r.status_code == 200
    data = r.json()
    assert data["summary"]["holding_count"] == 6
    assert data["summary"]["has_demo_data"] is True

    # Clear demo and add real holding
    assert client.post("/api/demo/clear").status_code == 200
    r_add = client.post(
        "/api/holdings",
        json={"fund_code": "110020", "cost_amount": 10000, "current_amount": 11000, "target_weight": 40},
    )
    assert r_add.status_code == 200

    # Add transaction
    r_tx = client.post(
        "/api/transactions",
        json={"fund_code": "110020", "tx_date": "2026-11-15", "tx_type": "buy", "amount": 2000},
    )
    assert r_tx.status_code == 200

    # Watchlist, Radar, News, AI fallback review
    assert client.get("/api/watchlist").status_code == 200
    assert client.get("/api/radar").status_code == 200
    assert client.get("/api/news").status_code == 200
    r_ai = client.post("/api/ai/review")
    assert r_ai.status_code == 200
    assert r_ai.json()["mode"] == "rule_fallback"
