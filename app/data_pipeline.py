from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import yfinance as yf

from app.config import DEFAULT_SYMBOLS
from app.db import upsert_company, upsert_stock_data


def _to_yahoo_symbol(symbol: str) -> str:
    return f"{symbol.upper()}.NS"


def fetch_from_yfinance(symbol: str, period_days: int = 400) -> pd.DataFrame:
    end = datetime.utcnow().date()
    start = end - timedelta(days=period_days)
    ticker = _to_yahoo_symbol(symbol)

    frame = yf.download(
        ticker,
        start=start.isoformat(),
        end=end.isoformat(),
        progress=False,
        auto_adjust=False,
    )

    if frame is None or frame.empty:
        return pd.DataFrame(columns=["date", "open", "high", "low", "close", "volume"])

    frame = frame.reset_index()
    columns = {
        "Date": "date",
        "Open": "open",
        "High": "high",
        "Low": "low",
        "Close": "close",
        "Volume": "volume",
    }
    frame = frame.rename(columns=columns)

    keep = ["date", "open", "high", "low", "close", "volume"]
    frame = frame[[c for c in keep if c in frame.columns]]
    return frame


def generate_mock_data(symbol: str, period_days: int = 400) -> pd.DataFrame:
    end = datetime.utcnow().date()
    dates = pd.bdate_range(end=end, periods=period_days)

    seed = abs(hash(symbol.upper())) % (2**32)
    rng = np.random.default_rng(seed)

    drift = 0.0006
    vol = 0.015
    returns = rng.normal(drift, vol, len(dates))
    close = 100 * np.exp(np.cumsum(returns))

    open_prices = close * (1 + rng.normal(0, 0.0025, len(dates)))
    high = np.maximum(open_prices, close) * (1 + rng.uniform(0.0, 0.01, len(dates)))
    low = np.minimum(open_prices, close) * (1 - rng.uniform(0.0, 0.01, len(dates)))
    volume = rng.integers(150000, 2500000, len(dates))

    frame = pd.DataFrame(
        {
            "date": dates,
            "open": open_prices,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
        }
    )
    return frame


def clean_and_enrich(data: pd.DataFrame) -> pd.DataFrame:
    if data.empty:
        return data

    frame = data.copy()

    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame = frame.dropna(subset=["date"])

    numeric_cols = ["open", "high", "low", "close", "volume"]
    for col in numeric_cols:
        frame[col] = pd.to_numeric(frame[col], errors="coerce")

    frame = frame.sort_values("date").reset_index(drop=True)

    frame[numeric_cols] = frame[numeric_cols].ffill().bfill()
    frame = frame.dropna(subset=["open", "close"])

    frame["daily_return"] = np.where(
        frame["open"] != 0,
        (frame["close"] - frame["open"]) / frame["open"],
        np.nan,
    )

    frame["ma_7"] = frame["close"].rolling(7, min_periods=1).mean()
    frame["high_52w"] = frame["high"].rolling(252, min_periods=1).max()
    frame["low_52w"] = frame["low"].rolling(252, min_periods=1).min()

    # Custom metric: annualized 14-day volatility.
    frame["volatility_14"] = frame["daily_return"].rolling(
        14, min_periods=5
    ).std() * np.sqrt(252)

    frame = frame.replace([np.inf, -np.inf], np.nan)
    frame = frame.ffill().bfill()

    frame["date"] = frame["date"].dt.strftime("%Y-%m-%d")
    return frame


def ingest_symbol(symbol: str, name: str, period_days: int = 400) -> dict:
    raw = fetch_from_yfinance(symbol, period_days=period_days)
    source = "yfinance"

    if raw.empty:
        raw = generate_mock_data(symbol, period_days=period_days)
        source = "mock"

    transformed = clean_and_enrich(raw)
    upsert_company(symbol, name)
    upsert_stock_data(symbol, transformed)

    return {
        "symbol": symbol.upper(),
        "name": name,
        "rows": int(len(transformed)),
        "source": source,
    }


def bootstrap_default_data() -> list[dict]:
    results = []
    for symbol, name in DEFAULT_SYMBOLS.items():
        results.append(ingest_symbol(symbol, name))
    return results
