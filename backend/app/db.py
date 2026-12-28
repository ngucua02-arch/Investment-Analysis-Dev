"""SQLite persistence layer for Compound Compass (supports dev and PyInstaller frozen EXE)."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


def get_runtime_data_dir() -> Path:
    """Keep user SQLite database in an independent user data dir when frozen (survives EXE rebuilds)."""
    if getattr(sys, "frozen", False):
        local_app = os.environ.get("LOCALAPPDATA")
        base = Path(local_app) / "CompoundCompass" / "data" if local_app else Path.home() / ".compound-compass" / "data"
        base.mkdir(parents=True, exist_ok=True)
        # One-time safe migration if user placed a portable db next to the EXE
        exe_legacy = Path(sys.executable).resolve().parent / "data" / "compass.db"
        target_db = base / "compass.db"
        if exe_legacy.is_file() and not target_db.exists():
            shutil.copy2(exe_legacy, target_db)
        return base
    return Path(__file__).resolve().parents[2] / "data"


def get_frontend_dist_dir() -> Path:
    """Locate built frontend static assets in both dev and PyInstaller frozen bundles."""
    if getattr(sys, "frozen", False):
        meipass = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        candidate = meipass / "frontend" / "dist"
        if candidate.exists():
            return candidate
        return Path(sys.executable).resolve().parent / "frontend" / "dist"
    return Path(__file__).resolve().parents[2] / "frontend" / "dist"


DEFAULT_DB_PATH = get_runtime_data_dir() / "compass.db"


class Database:
    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS holdings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fund_code TEXT NOT NULL UNIQUE,
                    fund_name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    share_class TEXT NOT NULL DEFAULT 'A',
                    etf_code TEXT NOT NULL DEFAULT '',
                    etf_market TEXT NOT NULL DEFAULT '',
                    etf_name TEXT NOT NULL DEFAULT '',
                    index_code TEXT NOT NULL DEFAULT '',
                    index_name TEXT NOT NULL DEFAULT '',
                    is_qdii INTEGER NOT NULL DEFAULT 0,
                    mapping_status TEXT NOT NULL DEFAULT 'confirmed',
                    version INTEGER NOT NULL DEFAULT 1,
                    cost_amount REAL NOT NULL DEFAULT 0,
                    current_amount REAL NOT NULL DEFAULT 0,
                    shares REAL NOT NULL DEFAULT 0,
                    target_weight REAL NOT NULL DEFAULT 0,
                    stop_profit_pct REAL NOT NULL DEFAULT 25.0,
                    is_demo INTEGER NOT NULL DEFAULT 0,
                    first_buy_date TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fund_code TEXT NOT NULL,
                    tx_date TEXT NOT NULL,
                    tx_type TEXT NOT NULL, -- buy | sell | dividend
                    amount REAL NOT NULL,
                    shares REAL NOT NULL DEFAULT 0,
                    nav REAL NOT NULL DEFAULT 0,
                    fee REAL NOT NULL DEFAULT 0,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS cache (
                    cache_key TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    fetched_at REAL NOT NULL
                );
                """
            )
            # Safe schema migration for V1 databases missing mapping_status
            cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(holdings)").fetchall()
            }
            if "mapping_status" not in cols:
                conn.execute(
                    "ALTER TABLE holdings ADD COLUMN mapping_status TEXT NOT NULL DEFAULT 'confirmed'"
                )
            if "version" not in cols:
                conn.execute(
                    "ALTER TABLE holdings ADD COLUMN version INTEGER NOT NULL DEFAULT 1"
                )

            defaults = {
                "plan_config": json.dumps(
                    {
                        "template_key": "balanced_growth",
                        "dca_budget": 3000.0,
                        "dca_frequency": "monthly",
                        "dca_day": "每月15日",
                        "rebalance_threshold_pct": 5.0,
                        "valuation_boost_low": 1.4,
                        "valuation_cut_high": 0.4,
                        "stop_profit_pct": 25.0,
                        "max_sector_weight_pct": 15.0,
                    },
                    ensure_ascii=False,
                ),
                "ai_config": json.dumps(
                    {
                        "provider": "deepseek",
                        "base_url": "https://api.deepseek.com/v1",
                        "model": "deepseek-chat",
                        "api_key": "",
                        "enabled": False,
                    },
                    ensure_ascii=False,
                ),
                "app_meta": json.dumps({"seeded_demo": False}, ensure_ascii=False),
            }
            for k, v in defaults.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v)
                )

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            if not row:
                return default
            try:
                return json.loads(row["value"])
            except json.JSONDecodeError:
                return row["value"]

    def set_setting(self, key: str, value: Any) -> None:
        raw = json.dumps(value, ensure_ascii=False)
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP
                """,
                (key, raw),
            )

    def get_cache(self, key: str, max_age_sec: float | None = None) -> tuple[Any | None, float | None]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload, fetched_at FROM cache WHERE cache_key = ?", (key,)
            ).fetchone()
            if not row:
                return None, None
            age = time.time() - float(row["fetched_at"])
            if max_age_sec is not None and age > max_age_sec:
                return None, float(row["fetched_at"])
            try:
                return json.loads(row["payload"]), float(row["fetched_at"])
            except json.JSONDecodeError:
                return None, None

    def set_cache(self, key: str, payload: Any) -> float:
        now = time.time()
        raw = json.dumps(payload, ensure_ascii=False)
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO cache (cache_key, payload, fetched_at)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET payload = excluded.payload, fetched_at = excluded.fetched_at
                """,
                (key, raw, now),
            )
        return now

    def list_holdings(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM holdings ORDER BY current_amount DESC, id ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_holding(self, fund_code: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM holdings WHERE fund_code = ?", (fund_code,)
            ).fetchone()
            return dict(row) if row else None

    def upsert_holding(self, data: dict[str, Any]) -> dict[str, Any]:
        payload = {"mapping_status": "confirmed", **data}
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO holdings (
                    fund_code, fund_name, category, share_class,
                    etf_code, etf_market, etf_name, index_code, index_name,
                    is_qdii, mapping_status, version, cost_amount, current_amount, shares,
                    target_weight, stop_profit_pct, is_demo, first_buy_date, notes,
                    updated_at
                )
                VALUES (
                    :fund_code, :fund_name, :category, :share_class,
                    :etf_code, :etf_market, :etf_name, :index_code, :index_name,
                    :is_qdii, :mapping_status, 1, :cost_amount, :current_amount, :shares,
                    :target_weight, :stop_profit_pct, :is_demo, :first_buy_date, :notes,
                    CURRENT_TIMESTAMP
                )
                ON CONFLICT(fund_code) DO UPDATE SET
                    fund_name = excluded.fund_name,
                    category = excluded.category,
                    share_class = excluded.share_class,
                    etf_code = excluded.etf_code,
                    etf_market = excluded.etf_market,
                    etf_name = excluded.etf_name,
                    index_code = excluded.index_code,
                    index_name = excluded.index_name,
                    is_qdii = excluded.is_qdii,
                    mapping_status = excluded.mapping_status,
                    version = holdings.version + 1,
                    cost_amount = excluded.cost_amount,
                    current_amount = excluded.current_amount,
                    shares = excluded.shares,
                    target_weight = excluded.target_weight,
                    stop_profit_pct = excluded.stop_profit_pct,
                    is_demo = excluded.is_demo,
                    first_buy_date = excluded.first_buy_date,
                    notes = excluded.notes,
                    updated_at = CURRENT_TIMESTAMP
                """,
                payload,
            )
        return self.get_holding(payload["fund_code"]) or payload

    def delete_holding(self, fund_code: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM holdings WHERE fund_code = ?", (fund_code,))
            conn.execute("DELETE FROM transactions WHERE fund_code = ?", (fund_code,))
            return cur.rowcount > 0

    def clear_demo_holdings(self) -> int:
        with self.connect() as conn:
            codes = [
                r["fund_code"]
                for r in conn.execute("SELECT fund_code FROM holdings WHERE is_demo = 1").fetchall()
            ]
            if not codes:
                return 0
            placeholders = ",".join("?" for _ in codes)
            conn.execute(f"DELETE FROM transactions WHERE fund_code IN ({placeholders})", codes)
            cur = conn.execute("DELETE FROM holdings WHERE is_demo = 1")
            return cur.rowcount

    def list_transactions(self, fund_code: str | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if fund_code:
                rows = conn.execute(
                    "SELECT * FROM transactions WHERE fund_code = ? ORDER BY tx_date DESC, id DESC",
                    (fund_code,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM transactions ORDER BY tx_date DESC, id DESC LIMIT 300"
                ).fetchall()
            return [dict(r) for r in rows]

    def add_transaction(self, data: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO transactions (fund_code, tx_date, tx_type, amount, shares, nav, fee, notes)
                VALUES (:fund_code, :tx_date, :tx_type, :amount, :shares, :nav, :fee, :notes)
                """,
                data,
            )
            row = conn.execute("SELECT * FROM transactions WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row) if row else data

    def update_holding_atomic(
        self,
        data: dict[str, Any],
        expected_version: int | None = None,
        clear_demo_tx: bool = False,
    ) -> dict[str, Any] | None:
        """Atomically update a holding with optimistic version check and optional demo tx cleanup in one transaction."""
        with self.connect() as conn:
            if expected_version is not None:
                cur = conn.execute(
                    """
                    UPDATE holdings SET
                        fund_name = :fund_name,
                        category = :category,
                        share_class = :share_class,
                        etf_code = :etf_code,
                        etf_market = :etf_market,
                        etf_name = :etf_name,
                        index_code = :index_code,
                        index_name = :index_name,
                        is_qdii = :is_qdii,
                        mapping_status = :mapping_status,
                        version = version + 1,
                        cost_amount = :cost_amount,
                        current_amount = :current_amount,
                        shares = :shares,
                        target_weight = :target_weight,
                        stop_profit_pct = :stop_profit_pct,
                        is_demo = :is_demo,
                        first_buy_date = :first_buy_date,
                        notes = :notes,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE fund_code = :fund_code AND version = :expected_version
                    """,
                    {**data, "expected_version": expected_version},
                )
            else:
                cur = conn.execute(
                    """
                    UPDATE holdings SET
                        fund_name = :fund_name,
                        category = :category,
                        share_class = :share_class,
                        etf_code = :etf_code,
                        etf_market = :etf_market,
                        etf_name = :etf_name,
                        index_code = :index_code,
                        index_name = :index_name,
                        is_qdii = :is_qdii,
                        mapping_status = :mapping_status,
                        version = version + 1,
                        cost_amount = :cost_amount,
                        current_amount = :current_amount,
                        shares = :shares,
                        target_weight = :target_weight,
                        stop_profit_pct = :stop_profit_pct,
                        is_demo = :is_demo,
                        first_buy_date = :first_buy_date,
                        notes = :notes,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE fund_code = :fund_code
                    """,
                    data,
                )
            if cur.rowcount == 0:
                return None
            if clear_demo_tx:
                conn.execute(
                    "DELETE FROM transactions WHERE fund_code = ? AND notes = '示例定投记录'",
                    (data["fund_code"],),
                )
            row = conn.execute(
                "SELECT * FROM holdings WHERE fund_code = ?", (data["fund_code"],)
            ).fetchone()
            return dict(row) if row else None

    def delete_demo_transactions_for_fund(self, fund_code: str) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM transactions WHERE fund_code = ? AND notes = '示例定投记录'",
                (fund_code,),
            )
            return cur.rowcount

    def delete_transaction(self, tx_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
            return cur.rowcount > 0

    def seed_demo_portfolio(self) -> list[dict[str, Any]]:
        from .catalog import CATALOG_BY_CODE

        demo_specs = [
            ("110020", 15000.0, 16350.0, 25.0, "2025-06-15"),
            ("007466", 12000.0, 13440.0, 20.0, "2025-05-15"),
            ("270042", 12000.0, 14520.0, 20.0, "2025-04-15"),
            ("013402", 8000.0, 8680.0, 10.0, "2025-08-15"),
            ("000216", 7000.0, 8330.0, 15.0, "2025-07-15"),
            ("019524", 6000.0, 6240.0, 10.0, "2025-09-15"),
        ]
        seeded: list[dict[str, Any]] = []
        for code, cost, curr, target_w, first_date in demo_specs:
            item = CATALOG_BY_CODE[code]
            h = self.upsert_holding(
                {
                    "fund_code": item.fund_code,
                    "fund_name": item.fund_name,
                    "category": item.category,
                    "share_class": item.share_class,
                    "etf_code": item.etf_code,
                    "etf_market": item.etf_market,
                    "etf_name": item.etf_name,
                    "index_code": item.index_code,
                    "index_name": item.index_name,
                    "is_qdii": 1 if item.is_qdii else 0,
                    "mapping_status": "confirmed",
                    "cost_amount": cost,
                    "current_amount": curr,
                    "shares": round(curr / 1.5, 2),
                    "target_weight": target_w,
                    "stop_profit_pct": 25.0,
                    "is_demo": 1,
                    "first_buy_date": first_date,
                    "notes": "示例持仓（可一键清空并录入你的真实支付宝基金）",
                }
            )
            seeded.append(h)
            if not self.list_transactions(code):
                for dt, amt in [
                    ("2025-09-15", round(cost * 0.35, 2)),
                    ("2025-12-15", round(cost * 0.35, 2)),
                    ("2026-06-15", round(cost * 0.30, 2)),
                ]:
                    self.add_transaction(
                        {
                            "fund_code": code,
                            "tx_date": dt,
                            "tx_type": "buy",
                            "amount": amt,
                            "shares": 0.0,
                            "nav": 0.0,
                            "fee": round(amt * 0.0012, 2),
                            "notes": "示例定投记录",
                        }
                    )
        self.set_setting("app_meta", {"seeded_demo": True})
        return seeded


db = Database()
