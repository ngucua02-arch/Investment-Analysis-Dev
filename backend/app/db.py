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

    @contextmanager
    def write_tx(self) -> Iterator[sqlite3.Connection]:
        """Acquire an immediate SQLite write lock before any read to prevent lost updates and double rollbacks."""
        conn = sqlite3.connect(str(self.db_path), timeout=15, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("BEGIN IMMEDIATE;")
        try:
            yield conn
            conn.execute("COMMIT;")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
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
                    cost_nav REAL NOT NULL DEFAULT 0,
                    nav_price REAL NOT NULL DEFAULT 0,
                    nav_date TEXT NOT NULL DEFAULT '',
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
                    synced_holding INTEGER NOT NULL DEFAULT 1,
                    cost_delta REAL,
                    curr_delta REAL,
                    shares_delta REAL,
                    tx_nav_date TEXT NOT NULL DEFAULT '',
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

                CREATE TABLE IF NOT EXISTS watchlist_targets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fund_code TEXT NOT NULL UNIQUE,
                    fund_name TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'A股宽基',
                    etf_code TEXT NOT NULL DEFAULT '',
                    etf_market TEXT NOT NULL DEFAULT '',
                    etf_name TEXT NOT NULL DEFAULT '',
                    target_temp_below REAL NOT NULL DEFAULT 35.0,
                    target_vol_ratio REAL NOT NULL DEFAULT 1.5,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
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
            if "nav_price" not in cols:
                conn.execute(
                    "ALTER TABLE holdings ADD COLUMN nav_price REAL NOT NULL DEFAULT 0"
                )
            if "nav_date" not in cols:
                conn.execute(
                    "ALTER TABLE holdings ADD COLUMN nav_date TEXT NOT NULL DEFAULT ''"
                )
            if "cost_nav" not in cols:
                conn.execute(
                    "ALTER TABLE holdings ADD COLUMN cost_nav REAL NOT NULL DEFAULT 0"
                )
            tx_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(transactions)").fetchall()
            }
            if "synced_holding" not in tx_cols:
                conn.execute(
                    "ALTER TABLE transactions ADD COLUMN synced_holding INTEGER NOT NULL DEFAULT 1"
                )
            if "cost_delta" not in tx_cols:
                conn.execute("ALTER TABLE transactions ADD COLUMN cost_delta REAL")
            if "curr_delta" not in tx_cols:
                conn.execute("ALTER TABLE transactions ADD COLUMN curr_delta REAL")
            if "shares_delta" not in tx_cols:
                conn.execute("ALTER TABLE transactions ADD COLUMN shares_delta REAL")
            if "tx_nav_date" not in tx_cols:
                conn.execute("ALTER TABLE transactions ADD COLUMN tx_nav_date TEXT NOT NULL DEFAULT ''")

            defaults = {
                "plan_config": json.dumps(
                    {
                        "risk_profile": "balanced",
                        "template_key": "balanced_growth",
                        "dca_budget": 3000.0,
                        "dca_frequency": "monthly",
                        "dca_day": "每月15日",
                        "rebalance_threshold_pct": 5.0,
                        "valuation_boost_low": 1.4,
                        "valuation_cut_high": 0.4,
                        "stop_profit_pct": 25.0,
                        "trailing_stop_pct": 8.0,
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
                "notify_config": json.dumps(
                    {
                        "enabled": False,
                        "channel": "feishu",
                        "webhook_url": "",
                        "push_time": "14:35",
                        "last_sent_date": "",
                        "version": 1,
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
        payload = {"mapping_status": "confirmed", "cost_nav": 0.0, "nav_price": 0.0, "nav_date": "", **data}
        with self.write_tx() as conn:
            existing = conn.execute(
                "SELECT nav_price, nav_date, current_amount, shares, cost_nav FROM holdings WHERE fund_code = ?",
                (payload["fund_code"],),
            ).fetchone()
            if existing:
                ex_nav = float(existing["nav_price"] or 0.0)
                ex_date = str(existing["nav_date"] or "")
                # If caller didn't supply explicit nav_price/shares, re-anchor shares to existing nav_price
                if float(payload.get("nav_price") or 0.0) <= 0 and ex_nav > 0:
                    payload["nav_price"] = ex_nav
                    payload["nav_date"] = ex_date
                    if float(payload.get("shares") or 0.0) <= 0 and float(payload["current_amount"]) > 0:
                        payload["shares"] = round(float(payload["current_amount"]) / ex_nav, 4)
            if float(payload.get("cost_nav") or 0.0) <= 0 and float(payload.get("shares") or 0.0) > 0 and float(payload.get("cost_amount") or 0.0) > 0:
                payload["cost_nav"] = round(float(payload["cost_amount"]) / float(payload["shares"]), 4)
            conn.execute(
                """
                INSERT INTO holdings (
                    fund_code, fund_name, category, share_class,
                    etf_code, etf_market, etf_name, index_code, index_name,
                    is_qdii, mapping_status, version, cost_amount, current_amount, shares,
                    cost_nav, nav_price, nav_date,
                    target_weight, stop_profit_pct, is_demo, first_buy_date, notes,
                    updated_at
                )
                VALUES (
                    :fund_code, :fund_name, :category, :share_class,
                    :etf_code, :etf_market, :etf_name, :index_code, :index_name,
                    :is_qdii, :mapping_status, 1, :cost_amount, :current_amount, :shares,
                    :cost_nav, :nav_price, :nav_date,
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
                    cost_nav = excluded.cost_nav,
                    nav_price = excluded.nav_price,
                    nav_date = excluded.nav_date,
                    target_weight = excluded.target_weight,
                    stop_profit_pct = excluded.stop_profit_pct,
                    is_demo = excluded.is_demo,
                    first_buy_date = excluded.first_buy_date,
                    notes = excluded.notes,
                    updated_at = CURRENT_TIMESTAMP
                """,
                payload,
            )
            row = conn.execute(
                "SELECT * FROM holdings WHERE fund_code = ?", (payload["fund_code"],)
            ).fetchone()
            return dict(row) if row else payload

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
        with self.write_tx() as conn:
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
                        cost_nav = :cost_nav,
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
                        cost_nav = :cost_nav,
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

    def add_transaction_atomic(
        self,
        data: dict[str, Any],
        sync_holding: bool = True,
    ) -> tuple[dict[str, Any], dict[str, Any]] | None:
        """Insert a transaction and optionally update holding cost/amount atomically under BEGIN IMMEDIATE."""
        with self.write_tx() as conn:
            row_h = conn.execute(
                "SELECT * FROM holdings WHERE fund_code = ?", (data["fund_code"],)
            ).fetchone()
            if not row_h:
                return None
            h = dict(row_h)

            amt = float(data["amount"])
            curr_val = float(h["current_amount"])
            cost_val = float(h["cost_amount"])
            shares_val = float(h.get("shares") or 0.0)
            nav_val = float(h.get("nav_price") or 0.0)
            tx_type = data["tx_type"]
            cost_delta = 0.0
            curr_delta = 0.0
            shares_delta = 0.0
            new_cost = cost_val
            new_curr = curr_val
            new_shares = shares_val

            if sync_holding:
                tx_shares_in = float(data.get("shares") or 0.0)
                tx_nav_in = float(data.get("nav") or 0.0)
                if tx_type == "buy":
                    new_cost = round(cost_val + amt, 2)
                    new_curr = round(curr_val + amt, 2)
                    # Only maintain holding shares if prior holding shares are already known (shares_val > 0)
                    # or the holding was previously empty (curr_val <= 0); otherwise defer full anchoring to NAV sync.
                    if shares_val > 0 or curr_val <= 0:
                        if tx_shares_in > 0:
                            new_shares = round(shares_val + tx_shares_in, 4)
                        elif tx_nav_in > 0:
                            new_shares = round(shares_val + amt / tx_nav_in, 4)
                        elif nav_val > 0 and shares_val > 0:
                            new_shares = round(shares_val + amt / nav_val, 4)
                elif tx_type == "sell":
                    amt_cents = int(round(amt * 100))
                    curr_cents = int(round(curr_val * 100))
                    if curr_cents <= 0 or amt_cents > curr_cents:
                        raise ValueError(
                            f"卖出金额（¥{amt:,.2f}）超过当前持仓市值（¥{curr_val:,.2f}），请核对后再录入。"
                        )
                    if amt_cents == curr_cents:
                        new_cost = 0.0
                        new_curr = 0.0
                        new_shares = 0.0
                    else:
                        # Proportional cost reduction so remaining return % stays mathematically accurate
                        sell_ratio = amt_cents / curr_cents
                        new_cost = round(max(0.0, cost_val * (1.0 - sell_ratio)), 2)
                        new_curr = round((curr_cents - amt_cents) / 100.0, 2)
                        if shares_val > 0:
                            if tx_shares_in > 0:
                                new_shares = round(max(0.0, shares_val - tx_shares_in), 4)
                            elif tx_nav_in > 0:
                                new_shares = round(max(0.0, shares_val - amt / tx_nav_in), 4)
                            else:
                                new_shares = round(max(0.0, shares_val * (1.0 - sell_ratio)), 4)
                else:
                    # Cash dividend leaves holding cost and market value unchanged
                    new_cost = cost_val
                    new_curr = curr_val

                cost_delta = round(new_cost - cost_val, 2)
                curr_delta = round(new_curr - curr_val, 2)
                shares_delta = round(new_shares - shares_val, 4)

            tx_payload = {
                **data,
                "synced_holding": 1 if sync_holding else 0,
                "cost_delta": cost_delta,
                "curr_delta": curr_delta,
                "shares_delta": shares_delta,
                "tx_nav_date": str(h.get("nav_date") or "") if sync_holding else "",
            }
            cur = conn.execute(
                """
                INSERT INTO transactions (
                    fund_code, tx_date, tx_type, amount, shares, nav, fee, notes,
                    synced_holding, cost_delta, curr_delta, shares_delta, tx_nav_date
                )
                VALUES (
                    :fund_code, :tx_date, :tx_type, :amount, :shares, :nav, :fee, :notes,
                    :synced_holding, :cost_delta, :curr_delta, :shares_delta, :tx_nav_date
                )
                """,
                tx_payload,
            )
            tx_row = conn.execute("SELECT * FROM transactions WHERE id = ?", (cur.lastrowid,)).fetchone()
            tx = dict(tx_row) if tx_row else tx_payload

            if sync_holding:
                was_demo = bool(h.get("is_demo", 0))
                new_cost_nav = round(new_cost / new_shares, 4) if new_shares > 0 else 0.0
                conn.execute(
                    """
                    UPDATE holdings
                    SET cost_amount = ?, current_amount = ?, shares = ?, cost_nav = ?, is_demo = 0, version = version + 1, updated_at = CURRENT_TIMESTAMP
                    WHERE fund_code = ?
                    """,
                    (new_cost, new_curr, new_shares, new_cost_nav, data["fund_code"]),
                )
                if was_demo:
                    conn.execute(
                        "DELETE FROM transactions WHERE fund_code = ? AND notes = '示例定投记录'",
                        (data["fund_code"],),
                    )
                h = dict(
                    conn.execute("SELECT * FROM holdings WHERE fund_code = ?", (data["fund_code"],)).fetchone()
                )
            return tx, h

    def delete_transaction_atomic(self, tx_id: int, rollback_holding: bool = False) -> tuple[bool, bool]:
        """Delete a transaction atomically under BEGIN IMMEDIATE; only the latest synced tx with recorded deltas may roll back holdings."""
        with self.write_tx() as conn:
            row = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
            if not row:
                return False, False
            tx = dict(row)

            will_rollback = False
            h_for_rb: dict[str, Any] | None = None
            if rollback_holding and int(tx.get("synced_holding", 1)) == 1:
                saved_cost_delta = tx.get("cost_delta")
                saved_curr_delta = tx.get("curr_delta")
                if saved_cost_delta is None or saved_curr_delta is None:
                    raise ValueError(
                        "旧版历史流水缺少原始变动增量，不支持自动回滚持仓，请使用「仅删」或手动核对持仓金额。"
                    )
                newer = conn.execute(
                    "SELECT id FROM transactions WHERE fund_code = ? AND synced_holding = 1 AND id > ? LIMIT 1",
                    (tx["fund_code"], tx_id),
                ).fetchone()
                if newer is not None:
                    raise ValueError(
                        "该笔交易之后已有更新的同步交易，为避免成本比例失真，请先撤销最新一笔交易，或改用「仅删」。"
                    )
                h_row_pre = conn.execute(
                    "SELECT * FROM holdings WHERE fund_code = ?", (tx["fund_code"],)
                ).fetchone()
                if h_row_pre:
                    h_for_rb = dict(h_row_pre)
                    is_anchored = float(h_for_rb.get("nav_price") or 0.0) > 0 and bool(h_for_rb.get("nav_date"))
                    sh_delta_val = tx.get("shares_delta")
                    if (
                        is_anchored
                        and tx["tx_type"] in ("buy", "sell")
                        and (sh_delta_val is None or abs(float(sh_delta_val)) <= 1e-9)
                    ):
                        raise ValueError(
                            "该笔交易发生于首次净值锚定之前，缺少有效份额增量记录，不支持自动回滚持仓，请使用「仅删」或手动核对市值。"
                        )
                will_rollback = True

            del_cur = conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
            if del_cur.rowcount == 0:
                return False, False

            did_rollback = False
            if will_rollback and h_for_rb is not None:
                h = h_for_rb
                curr_val = float(h["current_amount"])
                cost_val = float(h["cost_amount"])
                shares_val = float(h.get("shares") or 0.0)
                nav_val = float(h.get("nav_price") or 0.0)
                is_anchored = nav_val > 0 and bool(h.get("nav_date"))

                new_cost = round(max(0.0, cost_val - float(tx["cost_delta"])), 2)
                sh_delta = tx.get("shares_delta")
                new_shares = (
                    round(max(0.0, shares_val - float(sh_delta)), 4)
                    if sh_delta is not None
                    else shares_val
                )
                curr_nav_date = str(h.get("nav_date") or "")
                tx_nav_date = str(tx.get("tx_nav_date") or "")
                crossed_nav_day = is_anchored and bool(tx_nav_date) and curr_nav_date > tx_nav_date
                if crossed_nav_day and tx["tx_type"] in ("buy", "sell"):
                    # Cross-NAV-day rollback: recompute market value from rolled-back shares at current NAV
                    new_curr = round(new_shares * nav_val, 2)
                else:
                    # Same-day (or unanchored) rollback: restore exact user market value before this tx
                    new_curr = round(max(0.0, curr_val - float(tx["curr_delta"])), 2)

                new_cost_nav = round(new_cost / new_shares, 4) if new_shares > 0 else 0.0
                conn.execute(
                    """
                    UPDATE holdings
                    SET cost_amount = ?, current_amount = ?, shares = ?, cost_nav = ?, version = version + 1, updated_at = CURRENT_TIMESTAMP
                    WHERE fund_code = ?
                    """,
                    (new_cost, new_curr, new_shares, new_cost_nav, tx["fund_code"]),
                )
                did_rollback = True
            return True, did_rollback

    def sync_holding_nav_atomic(
        self,
        fund_code: str,
        nav_price: float,
        nav_date: str,
    ) -> dict[str, Any] | None:
        """Atomically anchor shares (preserving explicit shares if present) or roll current_amount forward on newer official NAV."""
        if nav_price <= 0 or not nav_date:
            return None
        with self.write_tx() as conn:
            row = conn.execute("SELECT * FROM holdings WHERE fund_code = ?", (fund_code,)).fetchone()
            if not row:
                return None
            h = dict(row)
            if int(h.get("is_demo", 0)) == 1:
                return None
            curr_val = float(h.get("current_amount") or 0.0)
            prev_date = str(h.get("nav_date") or "")
            shares_val = float(h.get("shares") or 0.0)
            if curr_val <= 0 and shares_val <= 0:
                return None

            if curr_val <= 0 and shares_val > 0:
                # Recover a positive-shares / zero-valuation holding as soon as official NAV succeeds
                new_curr = round(shares_val * nav_price, 2)
                conn.execute(
                    """
                    UPDATE holdings
                    SET current_amount = ?, nav_price = ?, nav_date = ?, version = version + 1, updated_at = CURRENT_TIMESTAMP
                    WHERE fund_code = ?
                    """,
                    (new_curr, round(nav_price, 6), nav_date, fund_code),
                )
                return {
                    "action": "rolled",
                    "fund_code": fund_code,
                    "nav_date": nav_date,
                    "nav_price": nav_price,
                    "prev_amount": 0.0,
                    "current_amount": new_curr,
                }

            if not prev_date or shares_val <= 0:
                # First anchor: preserve user's explicitly entered shares (>0); only back-calculate when shares missing!
                anchored_shares = shares_val if shares_val > 0 else round(curr_val / nav_price, 4)
                cost_amt = float(h.get("cost_amount") or 0.0)
                ex_cost_nav = float(h.get("cost_nav") or 0.0)
                anchored_cost_nav = ex_cost_nav if ex_cost_nav > 0 else (round(cost_amt / anchored_shares, 4) if anchored_shares > 0 and cost_amt > 0 else 0.0)
                conn.execute(
                    """
                    UPDATE holdings
                    SET shares = ?, cost_nav = ?, nav_price = ?, nav_date = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE fund_code = ?
                    """,
                    (anchored_shares, anchored_cost_nav, round(nav_price, 6), nav_date, fund_code),
                )
                return {
                    "action": "anchored",
                    "fund_code": fund_code,
                    "nav_date": nav_date,
                    "nav_price": nav_price,
                    "shares": anchored_shares,
                    "current_amount": curr_val,
                }

            if nav_date > prev_date:
                new_curr = round(shares_val * nav_price, 2)
                conn.execute(
                    """
                    UPDATE holdings
                    SET current_amount = ?, nav_price = ?, nav_date = ?, version = version + 1, updated_at = CURRENT_TIMESTAMP
                    WHERE fund_code = ?
                    """,
                    (new_curr, round(nav_price, 6), nav_date, fund_code),
                )
                return {"action": "rolled", "fund_code": fund_code, "nav_date": nav_date, "nav_price": nav_price, "prev_amount": curr_val, "current_amount": new_curr}
            return None

    def delete_transaction(self, tx_id: int) -> bool:
        deleted, _ = self.delete_transaction_atomic(tx_id, rollback_holding=False)
        return deleted

    def apply_plan_profile_atomic(
        self,
        plan_patch: dict[str, Any],
        weights_builder: Any,
        stop_profit_pct: float | None = None,
    ) -> tuple[dict[str, Any], dict[str, float]]:
        """Atomically update plan_config and targeted holding weight/stop-profit columns without touching cost/current_amount."""
        with self.write_tx() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = 'plan_config'").fetchone()
            cfg = json.loads(row["value"]) if row else {}
            cfg.update(plan_patch)
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES ('plan_config', ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP
                """,
                (json.dumps(cfg, ensure_ascii=False),),
            )
            holdings = [dict(r) for r in conn.execute("SELECT * FROM holdings").fetchall()]
            new_weights: dict[str, float] = weights_builder(holdings)
            for h in holdings:
                code = h["fund_code"]
                has_w = code in new_weights
                if has_w and stop_profit_pct is not None:
                    conn.execute(
                        "UPDATE holdings SET target_weight = ?, stop_profit_pct = ?, version = version + 1, updated_at = CURRENT_TIMESTAMP WHERE fund_code = ?",
                        (new_weights[code], stop_profit_pct, code),
                    )
                elif has_w:
                    conn.execute(
                        "UPDATE holdings SET target_weight = ?, version = version + 1, updated_at = CURRENT_TIMESTAMP WHERE fund_code = ?",
                        (new_weights[code], code),
                    )
                elif stop_profit_pct is not None:
                    conn.execute(
                        "UPDATE holdings SET stop_profit_pct = ?, version = version + 1, updated_at = CURRENT_TIMESTAMP WHERE fund_code = ?",
                        (stop_profit_pct, code),
                    )
            return cfg, new_weights

    # ------------------------------------------------------------------
    # Watchlist Sniper Targets (蹲坑观察池)
    # ------------------------------------------------------------------
    def list_watchlist_targets(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM watchlist_targets ORDER BY id DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def upsert_watchlist_target(
        self,
        data: dict[str, Any],
        preserve_existing: bool = False,
    ) -> tuple[dict[str, Any], bool]:
        """Insert or update a sniper target; when preserve_existing=True, keep existing thresholds/notes intact."""
        with self.write_tx() as conn:
            if preserve_existing:
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO watchlist_targets (
                        fund_code, fund_name, category, etf_code, etf_market, etf_name,
                        target_temp_below, target_vol_ratio, notes
                    )
                    VALUES (
                        :fund_code, :fund_name, :category, :etf_code, :etf_market, :etf_name,
                        :target_temp_below, :target_vol_ratio, :notes
                    )
                    """,
                    data,
                )
                created = cur.rowcount > 0
            else:
                conn.execute(
                    """
                    INSERT INTO watchlist_targets (
                        fund_code, fund_name, category, etf_code, etf_market, etf_name,
                        target_temp_below, target_vol_ratio, notes
                    )
                    VALUES (
                        :fund_code, :fund_name, :category, :etf_code, :etf_market, :etf_name,
                        :target_temp_below, :target_vol_ratio, :notes
                    )
                    ON CONFLICT(fund_code) DO UPDATE SET
                        fund_name = excluded.fund_name,
                        category = excluded.category,
                        etf_code = excluded.etf_code,
                        etf_market = excluded.etf_market,
                        etf_name = excluded.etf_name,
                        target_temp_below = excluded.target_temp_below,
                        target_vol_ratio = excluded.target_vol_ratio,
                        notes = excluded.notes
                    """,
                    data,
                )
                created = True
            row = conn.execute(
                "SELECT * FROM watchlist_targets WHERE fund_code = ?", (data["fund_code"],)
            ).fetchone()
            return (dict(row) if row else data), created

    def save_notify_config_atomic(self, patch: dict[str, Any]) -> dict[str, Any]:
        """Atomically update notify_config and bump version to prevent scheduler races."""
        with self.write_tx() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = 'notify_config'").fetchone()
            existing = json.loads(row["value"]) if row else {}
            new_ver = int(existing.get("version", 1)) + 1
            merged = {
                "enabled": bool(patch.get("enabled", False)),
                "channel": patch.get("channel", existing.get("channel", "feishu")),
                "webhook_url": patch.get("webhook_url", existing.get("webhook_url", "")),
                "push_time": patch.get("push_time", existing.get("push_time", "14:35")),
                "last_sent_date": str(existing.get("last_sent_date", "")),
                "version": new_ver,
            }
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES ('notify_config', ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP
                """,
                (json.dumps(merged, ensure_ascii=False),),
            )
            return merged

    def mark_notify_sent_if_version(self, expected_version: int, sent_date: str) -> bool:
        """Atomically update only last_sent_date if notify_config version still matches (never clobbers newer config)."""
        with self.write_tx() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = 'notify_config'").fetchone()
            if not row:
                return False
            cfg = json.loads(row["value"])
            if int(cfg.get("version", 1)) != expected_version:
                return False
            cfg["last_sent_date"] = sent_date
            conn.execute(
                "UPDATE settings SET value = ?, updated_at = CURRENT_TIMESTAMP WHERE key = 'notify_config'",
                (json.dumps(cfg, ensure_ascii=False),),
            )
            return True

    def delete_watchlist_target(self, fund_code: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM watchlist_targets WHERE fund_code = ?", (fund_code,))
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
