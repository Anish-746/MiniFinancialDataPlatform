import sqlite3
from pathlib import Path
from typing import Iterable

import pandas as pd

from app.config import DB_PATH


def get_connection() -> sqlite3.Connection:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_connection()
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS companies (
                symbol TEXT PRIMARY KEY,
                name TEXT NOT NULL
            )
            """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS stock_prices (
                symbol TEXT NOT NULL,
                date TEXT NOT NULL,
                open REAL,
                high REAL,
                low REAL,
                close REAL,
                volume REAL,
                daily_return REAL,
                ma_7 REAL,
                high_52w REAL,
                low_52w REAL,
                volatility_14 REAL,
                PRIMARY KEY (symbol, date)
            )
            """)
    conn.close()


def upsert_company(symbol: str, name: str) -> None:
    conn = get_connection()
    with conn:
        conn.execute(
            """
            INSERT INTO companies(symbol, name)
            VALUES (?, ?)
            ON CONFLICT(symbol) DO UPDATE SET name = excluded.name
            """,
            (symbol.upper(), name),
        )
    conn.close()


def upsert_stock_data(symbol: str, data: pd.DataFrame) -> None:
    if data.empty:
        return

    conn = get_connection()
    rows: Iterable[tuple] = [
        (
            symbol.upper(),
            row["date"],
            row["open"],
            row["high"],
            row["low"],
            row["close"],
            row["volume"],
            row["daily_return"],
            row["ma_7"],
            row["high_52w"],
            row["low_52w"],
            row["volatility_14"],
        )
        for _, row in data.iterrows()
    ]

    with conn:
        conn.executemany(
            """
            INSERT INTO stock_prices(
                symbol, date, open, high, low, close, volume,
                daily_return, ma_7, high_52w, low_52w, volatility_14
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(symbol, date) DO UPDATE SET
                open = excluded.open,
                high = excluded.high,
                low = excluded.low,
                close = excluded.close,
                volume = excluded.volume,
                daily_return = excluded.daily_return,
                ma_7 = excluded.ma_7,
                high_52w = excluded.high_52w,
                low_52w = excluded.low_52w,
                volatility_14 = excluded.volatility_14
            """,
            rows,
        )
    conn.close()


def get_companies() -> list[dict]:
    conn = get_connection()
    rows = conn.execute("SELECT symbol, name FROM companies ORDER BY symbol").fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_last_days(symbol: str, days: int = 30) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT symbol, date, open, high, low, close, volume,
               daily_return, ma_7, high_52w, low_52w, volatility_14
        FROM stock_prices
        WHERE symbol = ?
        ORDER BY date DESC
        LIMIT ?
        """,
        (symbol.upper(), days),
    ).fetchall()
    conn.close()
    data = [dict(row) for row in rows]
    return list(reversed(data))


def get_summary(symbol: str) -> dict | None:
    conn = get_connection()
    row = conn.execute(
        """
        SELECT
            symbol,
            MAX(high_52w) AS high_52w,
            MIN(low_52w) AS low_52w,
            AVG(close) AS avg_close,
            MAX(date) AS latest_date
        FROM stock_prices
        WHERE symbol = ?
        """,
        (symbol.upper(),),
    ).fetchone()
    conn.close()

    if row is None or row["symbol"] is None:
        return None

    return dict(row)


def get_close_series(symbol: str, days: int = 90) -> pd.DataFrame:
    conn = get_connection()
    frame = pd.read_sql_query(
        """
        SELECT date, close
        FROM stock_prices
        WHERE symbol = ?
        ORDER BY date DESC
        LIMIT ?
        """,
        conn,
        params=(symbol.upper(), days),
    )
    conn.close()
    if frame.empty:
        return frame
    frame = frame.sort_values("date")
    frame["date"] = pd.to_datetime(frame["date"])
    frame["close"] = frame["close"].astype(float)
    return frame


def has_stock_data() -> bool:
    conn = get_connection()
    row = conn.execute("SELECT COUNT(1) AS c FROM stock_prices").fetchone()
    conn.close()
    return bool(row["c"])


def get_top_movers(limit: int = 3) -> dict:
    conn = get_connection()
    rows = conn.execute("""
        WITH ranked AS (
            SELECT
                symbol,
                date,
                close,
                ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY date DESC) AS rn
            FROM stock_prices
        ),
        latest_pair AS (
            SELECT
                symbol,
                MAX(CASE WHEN rn = 1 THEN date END) AS latest_date,
                MAX(CASE WHEN rn = 1 THEN close END) AS latest_close,
                MAX(CASE WHEN rn = 2 THEN close END) AS prev_close
            FROM ranked
            WHERE rn <= 2
            GROUP BY symbol
        )
        SELECT
            lp.symbol,
            c.name,
            lp.latest_date,
            lp.latest_close,
            lp.prev_close,
            CASE
                WHEN lp.prev_close IS NULL OR lp.prev_close = 0 THEN NULL
                ELSE ((lp.latest_close - lp.prev_close) / lp.prev_close) * 100
            END AS change_pct
        FROM latest_pair lp
        JOIN companies c ON c.symbol = lp.symbol
        WHERE lp.prev_close IS NOT NULL
        """).fetchall()
    conn.close()

    payload = [dict(row) for row in rows if row["change_pct"] is not None]
    gainers = sorted(payload, key=lambda item: item["change_pct"], reverse=True)[:limit]
    losers = sorted(payload, key=lambda item: item["change_pct"])[:limit]
    return {"gainers": gainers, "losers": losers}
