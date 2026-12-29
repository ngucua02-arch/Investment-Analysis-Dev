"""Live market data fetching with proxy-bypass direct domestic links, full 20k+ China fund directory, and 3Y K-lines."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any, Iterator

import akshare as ak
import httpx
import pandas as pd

from ..catalog import CATALOG_BY_CODE, POPULAR_FUNDS, infer_etf_market, infer_mapping_from_name
from ..db import Database, db as default_db

logger = logging.getLogger(__name__)

DOMESTIC_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://gu.qq.com/",
}


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or val == "" or (isinstance(val, float) and pd.isna(val)):
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


@contextmanager
def _bypass_system_proxy() -> Iterator[None]:
    """Temporarily disable system proxy env vars when calling akshare/requests for domestic CN finance endpoints."""
    keys = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
    saved = {k: os.environ.get(k) for k in keys if k in os.environ}
    prev_no_proxy = os.environ.get("NO_PROXY")
    try:
        for k in saved:
            os.environ.pop(k, None)
        os.environ["NO_PROXY"] = "*"
        yield
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v
        if prev_no_proxy is None:
            os.environ.pop("NO_PROXY", None)
        else:
            os.environ["NO_PROXY"] = prev_no_proxy


class MarketDataService:
    def __init__(self, database: Database = default_db) -> None:
        self.db = database
        self._em_blocked_until: float = 0.0
        self._fund_dir_mem: dict[str, tuple[str, str, str]] | None = None
        # trust_env=False avoids Windows VPN/proxy SSL EOF failures on domestic CN finance hosts
        self._client = httpx.Client(
            headers=DOMESTIC_HEADERS,
            trust_env=False,
            timeout=httpx.Timeout(8.0, connect=4.5),
            limits=httpx.Limits(max_connections=16, max_keepalive_connections=8),
        )

    def _is_em_blocked(self) -> bool:
        return time.time() < self._em_blocked_until

    def _trip_em_breaker(self, seconds: float = 600.0) -> None:
        self._em_blocked_until = time.time() + seconds

    # ------------------------------------------------------------------
    # 0. Full China 20,000+ Public Mutual Fund Directory (Tiantian direct)
    # ------------------------------------------------------------------
    def _load_full_fund_directory(self) -> dict[str, tuple[str, str, str]]:
        """Load {fund_code: (name, fund_type, pinyin_abbr)} cached in SQLite for 7 days."""
        if self._fund_dir_mem is not None:
            return self._fund_dir_mem

        cache_key = "cn_full_fund_dir_v1"
        cached, _ = self.db.get_cache(cache_key, max_age_sec=7 * 86400)
        if isinstance(cached, dict) and len(cached) > 1000:
            self._fund_dir_mem = {k: (v[0], v[1], v[2]) for k, v in cached.items()}
            return self._fund_dir_mem

        parsed: dict[str, list[str]] = {}
        try:
            resp = self._client.get(
                "https://fund.eastmoney.com/js/fundcode_search.js",
                headers={**DOMESTIC_HEADERS, "Referer": "https://fund.eastmoney.com/"},
                timeout=12.0,
            )
            text = resp.text
            m = re.search(r"var\s+r\s*=\s*(\[\[.*\]\])\s*;?", text, re.S)
            if m:
                arr = json.loads(m.group(1))
                for row in arr:
                    if isinstance(row, list) and len(row) >= 4:
                        code = str(row[0]).strip()
                        abbr = str(row[1]).strip().upper()
                        name = str(row[2]).strip()
                        ftype = str(row[3]).strip()
                        if len(code) == 6:
                            parsed[code] = [name, ftype, abbr]
        except Exception as exc:
            logger.warning("Failed to fetch full CN fund directory: %s", exc)

        if parsed:
            self.db.set_cache(cache_key, parsed)
            self._fund_dir_mem = {k: (v[0], v[1], v[2]) for k, v in parsed.items()}
            return self._fund_dir_mem

        stale, _ = self.db.get_cache(cache_key, max_age_sec=None)
        if isinstance(stale, dict) and stale:
            self._fund_dir_mem = {k: (v[0], v[1], v[2]) for k, v in stale.items()}
            return self._fund_dir_mem

        return {}

    def resolve_fund_info(self, fund_code: str) -> dict[str, Any]:
        """Resolve exact official name, share class, category, and safe ETF mapping for any 6-digit fund code."""
        code = fund_code.strip()
        if code in CATALOG_BY_CODE:
            return CATALOG_BY_CODE[code].to_dict()

        fdir = self._load_full_fund_directory()
        entry = fdir.get(code)
        if entry:
            name, ftype, _ = entry
            mapped = infer_mapping_from_name(code, name, ftype)
            mapped["official_fund_type"] = ftype
            return mapped

        return infer_mapping_from_name(code, "", "")

    def lookup_fund_metadata(self, query: str) -> list[dict[str, Any]]:
        """Search built-in curated catalog first, then 20,000+ full China mutual fund directory."""
        q = query.strip()
        if not q:
            return [item.to_dict() for item in POPULAR_FUNDS]

        q_lower = q.lower()
        q_upper = q.upper()
        results: list[dict[str, Any]] = []
        seen: set[str] = set()

        # 1) Curated popular Alipay ETF feeder catalog (highest precision)
        for item in POPULAR_FUNDS:
            if (
                q_lower in item.fund_code.lower()
                or q_lower in item.fund_name.lower()
                or q_lower in item.category.lower()
                or q_lower in item.index_name.lower()
                or q_lower in item.etf_code.lower()
            ):
                results.append(item.to_dict())
                seen.add(item.fund_code)

        # 2) Full 20,000+ China fund directory
        fdir = self._load_full_fund_directory()
        if re.fullmatch(r"\d{6}", q) and q not in seen:
            entry = fdir.get(q)
            if entry:
                mapped = infer_mapping_from_name(q, entry[0], entry[1])
                mapped["official_fund_type"] = entry[1]
                results.insert(0, mapped)
                seen.add(q)
            else:
                results.insert(0, infer_mapping_from_name(q, "", ""))
                seen.add(q)
        elif fdir and len(results) < 20:
            # Prefer ETF / index / QDII / bond / gold funds in broad keyword search
            for code, (name, ftype, abbr) in fdir.items():
                if code in seen:
                    continue
                if q_lower in code or q_lower in name.lower() or (len(q) >= 2 and q_upper in abbr):
                    mapped = infer_mapping_from_name(code, name, ftype)
                    mapped["official_fund_type"] = ftype
                    results.append(mapped)
                    seen.add(code)
                    if len(results) >= 25:
                        break

        return results[:25]

    # ------------------------------------------------------------------
    # 1. Tencent ultra-fast realtime ETF quotes (direct, no proxy)
    # ------------------------------------------------------------------
    def get_realtime_etf_quotes(
        self, symbols: list[str], force_refresh: bool = False
    ) -> dict[str, dict[str, Any]]:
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
            for line in resp.text.splitlines():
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
                raw_time = parts[30] if len(parts) > 30 else ""
                fmt_time = (
                    f"{raw_time[:4]}-{raw_time[4:6]}-{raw_time[6:8]} {raw_time[8:10]}:{raw_time[10:12]}"
                    if len(raw_time) >= 12 and raw_time[:12].isdigit()
                    else datetime.now().strftime("%Y-%m-%d %H:%M")
                )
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
                    "quote_time": fmt_time,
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
    # 2. Tencent intraday minute curve
    # ------------------------------------------------------------------
    def get_etf_minute_series(self, tencent_symbol: str) -> dict[str, Any]:
        sym = tencent_symbol.strip().lower()
        if not sym:
            return {"symbol": "", "name": "", "prev_close": 0.0, "points": [], "source": "unmapped"}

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
    # 3. 3-Year Historical daily ETF K-line (750 trading days via Tencent direct)
    # ------------------------------------------------------------------
    def get_etf_history(self, etf_code: str, days: int = 750) -> list[dict[str, Any]]:
        code = (etf_code or "").strip()
        if not code:
            return []

        cache_key = f"etf_hist_v3_750:{code}"
        cached, _ = self.db.get_cache(cache_key, max_age_sec=6 * 3600)
        if cached:
            return cached[-days:] if len(cached) > days else cached

        records: list[dict[str, Any]] = []
        sym = f"{infer_etf_market(code)}{code}"

        # Primary: Tencent fqkline 750 days (~3 years) direct
        try:
            url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,,750,qfq"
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
                vol_hands = _safe_float(row[5])
                chg_pct = round(((cl - prev_c) / prev_c) * 100.0, 2) if prev_c > 0 else 0.0
                prev_c = cl if cl > 0 else prev_c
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
            logger.warning("Tencent 750d fqkline failed for %s: %s", sym, exc)

        # Fallback: AkShare EastMoney (only if breaker closed)
        if not records and not self._is_em_blocked():
            end_dt = datetime.now()
            start_dt = end_dt - timedelta(days=int(days * 1.5))
            try:
                with _bypass_system_proxy():
                    df = ak.fund_etf_hist_em(
                        symbol=code,
                        period="daily",
                        start_date=start_dt.strftime("%Y%m%d"),
                        end_date=end_dt.strftime("%Y%m%d"),
                        adjust="qfq",
                    )
                if df is not None and not df.empty:
                    for _, r in df.tail(750).iterrows():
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
    # 4. Fund top holdings penetration (direct, no proxy)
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
                with _bypass_system_proxy():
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
    # 5. Market main-force / super-large order fund flow (direct)
    # ------------------------------------------------------------------
    def get_market_fund_flow(self, days: int = 20) -> list[dict[str, Any]]:
        cache_key = "mkt_flow_v2"
        cached, _ = self.db.get_cache(cache_key, max_age_sec=30 * 60)
        if cached:
            return cached[-days:] if len(cached) > days else cached

        records: list[dict[str, Any]] = []
        if not self._is_em_blocked():
            try:
                with _bypass_system_proxy():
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
    # 6. Real-time financial news (CLS primary -> EM backup, direct)
    # ------------------------------------------------------------------
    def get_realtime_news(self, limit: int = 45, force_refresh: bool = False) -> list[dict[str, Any]]:
        cache_key = f"news:{limit}"
        if not force_refresh:
            cached, _ = self.db.get_cache(cache_key, max_age_sec=180)
            if cached:
                return cached

        items: list[dict[str, Any]] = []
        try:
            with _bypass_system_proxy():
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
                with _bypass_system_proxy():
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
    # 7. Concurrent batch ETF history loader (3-year unified cache)
    # ------------------------------------------------------------------
    def batch_get_etf_histories(self, etf_codes: list[str], days: int = 750) -> dict[str, list[dict[str, Any]]]:
        unique_codes = sorted({c.strip() for c in etf_codes if c and c.strip()})
        if not unique_codes:
            return {}
        results: dict[str, list[dict[str, Any]]] = {}
        with ThreadPoolExecutor(max_workers=min(6, len(unique_codes))) as pool:
            futures = {pool.submit(self.get_etf_history, code, days): code for code in unique_codes}
            for fut, code in futures.items():
                try:
                    results[code] = fut.result(timeout=14)
                except Exception as exc:
                    logger.warning("Batch history failed for %s: %s", code, exc)
                    results[code] = []
        return results

    # ------------------------------------------------------------------
    # 8. CSI 300 PE / Dividend Yield + 10Y CGB Yield for Macro ERP Thermometer
    # ------------------------------------------------------------------
    def get_csi300_erp_raw(self) -> dict[str, Any]:
        """Fetch latest official CSI 300 PE & dividend yield (CSIndex direct) + 10Y bond yield reference."""
        cache_key = "macro_erp_csi300_v1"
        cached, _ = self.db.get_cache(cache_key, max_age_sec=12 * 3600)
        if cached:
            return cached

        pe = 0.0
        div_yield = 0.0
        pe_date = ""
        try:
            with _bypass_system_proxy():
                df = ak.index_value_csindex(symbol="000300")
            if df is not None and not df.empty:
                last = df.iloc[-1]
                pe = _safe_float(last.get("市盈率1"))
                div_yield = _safe_float(last.get("股息率1"))
                pe_date = str(last.get("日期", ""))[:10]
        except Exception as exc:
            logger.warning("ak.index_value_csindex(000300) failed: %s", exc)

        # 10Y China Government Bond yield (fallback to 1.80% benchmark if upstream throttles)
        bond_10y = 1.80
        bond_source = "参考基准(10年期国债约1.80%)"
        if not self._is_em_blocked():
            try:
                with _bypass_system_proxy():
                    bdf = ak.bond_zh_us_yield_em(start_date=(datetime.now() - timedelta(days=30)).strftime("%Y%m%d"))
                if bdf is not None and not bdf.empty:
                    for col in bdf.columns:
                        if "中国国债收益率10年" in str(col):
                            vals = bdf[col].dropna()
                            if not vals.empty:
                                bond_10y = round(float(vals.iloc[-1]), 3)
                                bond_source = "中债10年期国债官方收益率"
                            break
            except Exception as exc:
                logger.warning("bond_zh_us_yield_em failed: %s", exc)

        if pe > 0:
            payload = {
                "csi300_pe": round(pe, 2),
                "csi300_div_yield_pct": round(div_yield, 2),
                "bond_10y_yield_pct": round(bond_10y, 2),
                "pe_date": pe_date,
                "bond_source": bond_source,
            }
            self.db.set_cache(cache_key, payload)
            return payload

        stale, _ = self.db.get_cache(cache_key, max_age_sec=None)
        if stale:
            return stale
        return {
            "csi300_pe": 0.0,
            "csi300_div_yield_pct": 0.0,
            "bond_10y_yield_pct": round(bond_10y, 2),
            "pe_date": "",
            "bond_source": bond_source,
        }

    # ------------------------------------------------------------------
    # 9. Official Public Mutual Fund Daily NAV (Direct Tiantian/EastMoney F10)
    # ------------------------------------------------------------------
    def get_latest_official_nav(self, fund_code: str, force_refresh: bool = False) -> dict[str, Any] | None:
        """Fetch latest official unit NAV (DWJZ + FSRQ) for a 6-digit CN mutual fund."""
        code = fund_code.strip()
        if not re.fullmatch(r"\d{6}", code):
            return None
        cache_key = f"fund_nav_v1:{code}"
        if not force_refresh:
            cached, _ = self.db.get_cache(cache_key, max_age_sec=4 * 3600)
            if isinstance(cached, dict) and cached.get("nav_price", 0) > 0:
                return cached

        try:
            resp = self._client.get(
                f"https://api.fund.eastmoney.com/f10/lsjz?fundCode={code}&pageIndex=1&pageSize=2",
                headers={**DOMESTIC_HEADERS, "Referer": "https://fundf10.eastmoney.com/"},
                timeout=6.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                rows = (data.get("Data") or {}).get("LSJZList") or []
                for r in rows:
                    nav_val = _safe_float(r.get("DWJZ"))
                    nav_dt = str(r.get("FSRQ") or "")[:10]
                    if nav_val > 0 and len(nav_dt) == 10:
                        payload = {
                            "fund_code": code,
                            "nav_price": round(nav_val, 6),
                            "nav_date": nav_dt,
                            "daily_change_pct": _safe_float(r.get("JZZZL")),
                        }
                        self.db.set_cache(cache_key, payload)
                        return payload
        except Exception as exc:
            logger.warning("Official NAV fetch failed for %s: %s", code, exc)

        stale, _ = self.db.get_cache(cache_key, max_age_sec=None)
        return stale if isinstance(stale, dict) and stale.get("nav_price", 0) > 0 else None

    def batch_get_latest_official_navs(
        self,
        fund_codes: list[str],
        force_refresh: bool = False,
    ) -> dict[str, dict[str, Any]]:
        unique = list(dict.fromkeys(c.strip() for c in fund_codes if re.fullmatch(r"\d{6}", c.strip())))
        if not unique:
            return {}
        out: dict[str, dict[str, Any]] = {}
        with ThreadPoolExecutor(max_workers=min(6, len(unique))) as pool:
            futs = {pool.submit(self.get_latest_official_nav, c, force_refresh): c for c in unique}
            for fut, c in futs.items():
                try:
                    res = fut.result(timeout=8)
                    if res:
                        out[c] = res
                except Exception as exc:
                    logger.warning("Batch official NAV failed for %s: %s", c, exc)
        return out


market_service = MarketDataService()
