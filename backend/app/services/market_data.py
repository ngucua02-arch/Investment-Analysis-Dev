"""Live market data fetching with Tencent primary K-line/quote, circuit-breaker fallback, and SQLite cache."""

from __future__ import annotations

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any

import akshare as ak
import efinance as ef
import httpx
import pandas as pd

from ..catalog import CATALOG_BY_CODE, POPULAR_FUNDS, infer_mapping_from_name
from ..db import Database, db as default_db

logger = logging.getLogger(__name__)

TENCENT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://gu.qq.com/",
}


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or val == "" or (isinstance(val, float) and pd.isna(val)):
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def _infer_etf_market(etf_code: str) -> str:
    code = etf_code.strip()
    if code.startswith(("5", "6")):
        return "sh"
    return "sz"


class MarketDataService:
    def __init__(self, database: Database = default_db) -> None:
        self.db = database
        self._em_blocked_until: float = 0.0
        self._client = httpx.Client(
            headers=TENCENT_HEADERS,
            timeout=httpx.Timeout(7.0, connect=4.0),
            limits=httpx.Limits(max_connections=16, max_keepalive_connections=8),
        )

    def _is_em_blocked(self) -> bool:
        return time.time() < self._em_blocked_until

    def _trip_em_breaker(self, seconds: float = 600.0) -> None:
        self._em_blocked_until = time.time() + seconds

    # ------------------------------------------------------------------
    # 1. Tencent ultra-fast realtime ETF quotes
    # ------------------------------------------------------------------
    def get_realtime_etf_quotes(
        self, symbols: list[str], force_refresh: bool = False
    ) -> dict[str, dict[str, Any]]:
        """Fetch realtime ETF quotes via qt.gtimg.cn (symbols like ['sh510300', 'sz159915'])."""
        clean_symbols = sorted({s.strip().lower() for s in symbols if s and s.strip()})
        if not clean_symbols:
            return {}

        cache_key = "rt_quotes:" + ",".join(clean_symbols)
        if not force_refresh:
            cached, _ = self.db.get_cache(cache_key, max_age_sec=15)
            if cached:
                return cached

        result: dict[str, dict[str, Any]] = {}
        try:
            url = f"https://qt.gtimg.cn/q={','.join(clean_symbols)}"
            resp = self._client.get(url)
            resp.encoding = "gbk"
            text = resp.text
            for line in text.splitlines():
                m = re.match(r'v_([a-z0-9]+)="(.*)";?', line.strip())
                if not m:
                    continue
                sym, payload = m.group(1).lower(), m.group(2)
                parts = payload.split("~")
                if len(parts) < 40:
                    continue
                price = _safe_float(parts[3])
                prev_close = _safe_float(parts[4])
                open_price = _safe_float(parts[5])
                volume_hands = _safe_float(parts[6])
                change_amt = _safe_float(parts[31])
                change_pct = _safe_float(parts[32])
                high_price = _safe_float(parts[33])
                low_price = _safe_float(parts[34])
                turnover_wan = _safe_float(parts[37])
                amplitude = _safe_float(parts[43]) if len(parts) > 43 else 0.0
                quote_time = parts[30] if len(parts) > 30 else ""
                if price <= 0 and prev_close > 0:
                    price = prev_close
                result[sym] = {
                    "symbol": sym,
                    "name": parts[1],
                    "code": parts[2],
                    "price": round(price, 4),
                    "prev_close": round(prev_close, 4),
                    "open": round(open_price, 4),
                    "high": round(high_price, 4),
                    "low": round(low_price, 4),
                    "change_amt": round(change_amt, 4),
                    "change_pct": round(change_pct, 2),
                    "volume": round(volume_hands, 2),
                    "turnover_yi": round(turnover_wan / 10000.0, 3),
                    "amplitude": round(amplitude, 2),
                    "quote_time": quote_time,
                    "source": "tencent_live",
                    "fetched_at": datetime.now().strftime("%H:%M:%S"),
                }
        except Exception as exc:
            logger.warning("Tencent realtime quote failed: %s", exc)

        if result:
            self.db.set_cache(cache_key, result)
            return result

        stale, _ = self.db.get_cache(cache_key, max_age_sec=None)
        if stale:
            for v in stale.values():
                v["source"] = "local_cache"
            return stale
        return {}

    # ------------------------------------------------------------------
    # 2. Tencent intraday minute curve for live watchlist chart
    # ------------------------------------------------------------------
    def get_etf_minute_series(self, tencent_symbol: str) -> dict[str, Any]:
        sym = tencent_symbol.strip().lower()
        cache_key = f"etf_min:{sym}"
        cached, _ = self.db.get_cache(cache_key, max_age_sec=30)
        if cached:
            return cached

        try:
            url = f"https://web.ifzq.gtimg.cn/appstock/app/minute/query?code={sym}"
            resp = self._client.get(url)
            raw = resp.json()
            node = raw.get("data", {}).get(sym, {})
            qt_arr = node.get("qt", {}).get(sym, [])
            prev_close = _safe_float(qt_arr[4]) if len(qt_arr) > 4 else 0.0
            name = qt_arr[1] if len(qt_arr) > 1 else sym
            rows = node.get("data", {}).get("data", [])
            points: list[dict[str, Any]] = []
            for row in rows:
                cols = row.split(" ")
                if len(cols) < 3:
                    continue
                t_raw = cols[0]
                t_fmt = f"{t_raw[:2]}:{t_raw[2:]}" if len(t_raw) == 4 else t_raw
                p = _safe_float(cols[1])
                vol = _safe_float(cols[2])
                pct = round(((p - prev_close) / prev_close) * 100.0, 2) if prev_close > 0 else 0.0
                points.append({"time": t_fmt, "price": p, "pct": pct, "volume": vol})
            payload = {
                "symbol": sym,
                "name": name,
                "prev_close": prev_close,
                "points": points,
                "source": "tencent_live",
            }
            if points:
                self.db.set_cache(cache_key, payload)
                return payload
        except Exception as exc:
            logger.warning("Tencent minute fetch failed for %s: %s", sym, exc)

        stale, _ = self.db.get_cache(cache_key, max_age_sec=None)
        if stale:
            stale["source"] = "local_cache"
            return stale
        return {"symbol": sym, "name": sym, "prev_close": 0.0, "points": [], "source": "unavailable"}

    # ------------------------------------------------------------------
    # 3. Historical daily ETF K-line (Tencent PRIMARY -> AkShare fallback with breaker)
    # ------------------------------------------------------------------
    def get_etf_history(self, etf_code: str, days: int = 260) -> list[dict[str, Any]]:
        code = etf_code.strip()
        cache_key = f"etf_hist_v2:{code}"
        cached, _ = self.db.get_cache(cache_key, max_age_sec=6 * 3600)
        if cached:
            return cached[-days:] if len(cached) > days else cached

        records: list[dict[str, Any]] = []
        sym = f"{_infer_etf_market(code)}{code}"

        # Primary: Tencent fqkline (fast, reliable, zero EastMoney IP throttle)
        try:
            url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,,320,qfq"
            resp = self._client.get(url)
            raw = resp.json()
            node = raw.get("data", {}).get(sym, {})
            arr = node.get("qfqday") or node.get("day") or []
            prev_c = 0.0
            for row in arr:
                if not isinstance(row, list) or len(row) < 6:
                    continue
                dt = str(row[0])[:10]
                op = _safe_float(row[1])
                cl = _safe_float(row[2])
                hi = _safe_float(row[3])
                lo = _safe_float(row[4])
                vol_hands = _safe_float(row[5])  # hands (100 shares)
                chg_pct = round(((cl - prev_c) / prev_c) * 100.0, 2) if prev_c > 0 else 0.0
                prev_c = cl if cl > 0 else prev_c
                # Approximate RMB turnover = hands * 100 * close
                est_turnover = vol_hands * 100.0 * cl
                records.append(
                    {
                        "date": dt,
                        "open": op,
                        "close": cl,
                        "high": hi,
                        "low": lo,
                        "volume": vol_hands,
                        "turnover": est_turnover,
                        "change_pct": chg_pct,
                        "turnover_rate": 0.0,
                    }
                )
        except Exception as exc:
            logger.warning("Tencent fqkline failed for %s: %s", sym, exc)

        # Fallback: AkShare EastMoney (only if circuit breaker is closed)
        if not records and not self._is_em_blocked():
            end_dt = datetime.now()
            start_dt = end_dt - timedelta(days=int(days * 1.5))
            try:
                df = ak.fund_etf_hist_em(
                    symbol=code,
                    period="daily",
                    start_date=start_dt.strftime("%Y%m%d"),
                    end_date=end_dt.strftime("%Y%m%d"),
                    adjust="qfq",
                )
                if df is not None and not df.empty:
                    for _, r in df.tail(320).iterrows():
                        records.append(
                            {
                                "date": str(r.get("日期", ""))[:10],
                                "open": _safe_float(r.get("开盘")),
                                "close": _safe_float(r.get("收盘")),
                                "high": _safe_float(r.get("最高")),
                                "low": _safe_float(r.get("最低")),
                                "volume": _safe_float(r.get("成交量")),
                                "turnover": _safe_float(r.get("成交额")),
                                "change_pct": _safe_float(r.get("涨跌幅")),
                                "turnover_rate": _safe_float(r.get("换手率")),
                            }
                        )
            except Exception as exc:
                logger.warning("ak.fund_etf_hist_em failed for %s: %s", code, exc)
                self._trip_em_breaker(600.0)

        if records:
            self.db.set_cache(cache_key, records)
            return records[-days:] if len(records) > days else records

        stale, _ = self.db.get_cache(cache_key, max_age_sec=None)
        return (stale[-days:] if stale and len(stale) > days else stale) or []

    # ------------------------------------------------------------------
    # 4. Off-market fund NAV history & info lookup
    # ------------------------------------------------------------------
    def get_fund_nav_history(self, fund_code: str, limit: int = 260) -> list[dict[str, Any]]:
        code = fund_code.strip()
        cache_key = f"fund_nav:{code}"
        cached, _ = self.db.get_cache(cache_key, max_age_sec=6 * 3600)
        if cached:
            return cached[-limit:] if len(cached) > limit else cached

        records: list[dict[str, Any]] = []
        try:
            df = ak.fund_open_fund_info_em(symbol=code, indicator="单位净值走势")
            if df is not None and not df.empty:
                for _, r in df.tail(limit).iterrows():
                    records.append(
                        {
                            "date": str(r.get("净值日期", ""))[:10],
                            "nav": _safe_float(r.get("单位净值")),
                            "change_pct": _safe_float(r.get("日增长率")),
                        }
                    )
        except Exception as exc:
            logger.warning("ak.fund_open_fund_info_em failed for %s: %s", code, exc)

        if records:
            self.db.set_cache(cache_key, records)
            return records

        stale, _ = self.db.get_cache(cache_key, max_age_sec=None)
        return stale or []

    def lookup_fund_metadata(self, query: str) -> list[dict[str, Any]]:
        q = query.strip()
        if not q:
            return [item.to_dict() for item in POPULAR_FUNDS]

        q_lower = q.lower()
        matches = [
            item.to_dict()
            for item in POPULAR_FUNDS
            if q_lower in item.fund_code.lower()
            or q_lower in item.fund_name.lower()
            or q_lower in item.category.lower()
            or q_lower in item.index_name.lower()
            or q_lower in item.etf_code.lower()
        ]

        if re.fullmatch(r"\d{6}", q) and q not in CATALOG_BY_CODE:
            live_name = self._fetch_live_fund_name(q)
            inferred = infer_mapping_from_name(q, live_name)
            inferred["is_custom_lookup"] = True
            matches.insert(0, inferred)

        return matches[:25]

    def _fetch_live_fund_name(self, fund_code: str) -> str:
        cache_key = f"fund_name:{fund_code}"
        cached, _ = self.db.get_cache(cache_key, max_age_sec=7 * 86400)
        if cached:
            return str(cached)
        try:
            info = ef.fund.get_base_info(fund_code)
            if isinstance(info, pd.Series) and "基金简称" in info:
                name = str(info["基金简称"])
                self.db.set_cache(cache_key, name)
                return name
        except Exception as exc:
            logger.warning("ef.fund.get_base_info failed for %s: %s", fund_code, exc)
        return f"场外基金 {fund_code}"

    # ------------------------------------------------------------------
    # 5. Fund top holdings penetration
    # ------------------------------------------------------------------
    def get_fund_top_holdings(self, fund_code: str) -> list[dict[str, Any]]:
        code = fund_code.strip()
        cache_key = f"fund_hold:{code}"
        cached, _ = self.db.get_cache(cache_key, max_age_sec=24 * 3600)
        if cached is not None:
            return cached

        year = str(datetime.now().year)
        holdings: list[dict[str, Any]] = []
        for y in (year, str(int(year) - 1)):
            try:
                df = ak.fund_portfolio_hold_em(symbol=code, date=y)
                if df is not None and not df.empty:
                    if "季度" in df.columns:
                        latest_q = df["季度"].iloc[0]
                        df = df[df["季度"] == latest_q]
                    for _, r in df.head(10).iterrows():
                        holdings.append(
                            {
                                "stock_code": str(r.get("股票代码", "")),
                                "stock_name": str(r.get("股票名称", "")),
                                "weight_pct": _safe_float(r.get("占净值比例")),
                                "quarter": str(r.get("季度", "")),
                            }
                        )
                    if holdings:
                        break
            except Exception as exc:
                logger.warning("fund_portfolio_hold_em failed for %s (%s): %s", code, y, exc)

        self.db.set_cache(cache_key, holdings)
        return holdings

    # ------------------------------------------------------------------
    # 6. Market main-force / super-large order fund flow
    # ------------------------------------------------------------------
    def get_market_fund_flow(self, days: int = 20) -> list[dict[str, Any]]:
        cache_key = "mkt_flow_v2"
        cached, _ = self.db.get_cache(cache_key, max_age_sec=30 * 60)
        if cached:
            return cached[-days:] if len(cached) > days else cached

        records: list[dict[str, Any]] = []
        if not self._is_em_blocked():
            try:
                df = ak.stock_fund_flow_market_em()
                if df is not None and not df.empty:
                    for _, r in df.tail(30).iterrows():
                        records.append(
                            {
                                "date": str(r.get("日期", ""))[:10],
                                "sh_close": _safe_float(r.get("上证-收盘价")),
                                "sh_pct": _safe_float(r.get("上证-涨跌幅")),
                                "sz_pct": _safe_float(r.get("深证-涨跌幅")),
                                "main_net_yi": round(_safe_float(r.get("主力净流入-净额")) / 1e8, 2),
                                "main_net_pct": _safe_float(r.get("主力净流入-净占比")),
                                "super_net_yi": round(_safe_float(r.get("超大单净流入-净额")) / 1e8, 2),
                                "super_net_pct": _safe_float(r.get("超大单净流入-净占比")),
                            }
                        )
            except Exception as exc:
                logger.warning("ak.stock_fund_flow_market_em failed: %s", exc)
                self._trip_em_breaker(300.0)

        if records:
            self.db.set_cache(cache_key, records)
            return records[-days:] if len(records) > days else records

        stale, _ = self.db.get_cache(cache_key, max_age_sec=None)
        return (stale[-days:] if stale and len(stale) > days else stale) or []

    # ------------------------------------------------------------------
    # 7. Real-time financial news (CLS primary -> EM backup)
    # ------------------------------------------------------------------
    def get_realtime_news(self, limit: int = 45, force_refresh: bool = False) -> list[dict[str, Any]]:
        cache_key = f"news:{limit}"
        if not force_refresh:
            cached, _ = self.db.get_cache(cache_key, max_age_sec=180)
            if cached:
                return cached

        items: list[dict[str, Any]] = []
        try:
            df = ak.stock_news_global_cls(symbol="全部")
            if df is not None and not df.empty:
                for _, r in df.head(limit).iterrows():
                    title = str(r.get("标题", "")).strip()
                    content = str(r.get("内容", "")).strip()
                    if not title and content:
                        title = content[:42] + ("..." if len(content) > 42 else "")
                    pub_date = str(r.get("发布日期", "")).strip()
                    pub_time = str(r.get("发布时间", "")).strip()
                    published = f"{pub_date} {pub_time}".strip()
                    items.append(
                        {
                            "title": title,
                            "content": content or title,
                            "published_at": published or datetime.now().strftime("%Y-%m-%d %H:%M"),
                            "source": "财联社电报",
                            "url": "",
                        }
                    )
        except Exception as exc:
            logger.warning("ak.stock_news_global_cls failed: %s", exc)

        if not items and not self._is_em_blocked():
            try:
                df = ak.stock_news_global_em()
                if df is not None and not df.empty:
                    for _, r in df.head(limit).iterrows():
                        items.append(
                            {
                                "title": str(r.get("标题", "")).strip(),
                                "content": str(r.get("摘要", r.get("内容", ""))).strip(),
                                "published_at": str(r.get("发布时间", "")).strip(),
                                "source": "东方财富快讯",
                                "url": str(r.get("链接", "")).strip(),
                            }
                        )
            except Exception as exc:
                logger.warning("ak.stock_news_global_em failed: %s", exc)

        if items:
            self.db.set_cache(cache_key, items)
            return items

        stale, _ = self.db.get_cache(cache_key, max_age_sec=None)
        return stale or []

    # ------------------------------------------------------------------
    # 8. Concurrent batch ETF history loader (unified cache key)
    # ------------------------------------------------------------------
    def batch_get_etf_histories(self, etf_codes: list[str], days: int = 260) -> dict[str, list[dict[str, Any]]]:
        unique_codes = sorted({c.strip() for c in etf_codes if c and c.strip()})
        if not unique_codes:
            return {}
        results: dict[str, list[dict[str, Any]]] = {}
        with ThreadPoolExecutor(max_workers=min(6, len(unique_codes))) as pool:
            futures = {pool.submit(self.get_etf_history, code, days): code for code in unique_codes}
            for fut, code in futures.items():
                try:
                    results[code] = fut.result(timeout=12)
                except Exception as exc:
                    logger.warning("Batch history failed for %s: %s", code, exc)
                    results[code] = []
        return results


market_service = MarketDataService()
