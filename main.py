from datetime import timedelta

import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.data_pipeline import bootstrap_default_data, ingest_symbol
from app.db import (
    get_close_series,
    get_companies,
    get_last_days,
    get_top_movers,
    get_summary,
    has_stock_data,
    init_db,
)

app = FastAPI(
    title="Mini Financial Data Platform",
    description="Stock data ingestion, analytics, and dashboard APIs",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.on_event("startup")
def startup() -> None:
    init_db()
    if not has_stock_data():
        bootstrap_default_data()


@app.get("/")
def root() -> dict:
    return {
        "message": "Mini Financial Data Platform is running.",
        "docs": "/docs",
        "dashboard": "/dashboard",
    }


@app.get("/dashboard")
def dashboard() -> FileResponse:
    return FileResponse("static/index.html")


@app.get("/companies")
def companies() -> list[dict]:
    return get_companies()


@app.get("/data/{symbol}")
def stock_data(symbol: str, days: int = Query(30, ge=1, le=365)) -> list[dict]:
    rows = get_last_days(symbol, days)
    if not rows:
        raise HTTPException(
            status_code=404, detail=f"No data found for symbol: {symbol}"
        )
    return rows


@app.get("/summary/{symbol}")
def summary(symbol: str) -> dict:
    payload = get_summary(symbol)
    if payload is None:
        raise HTTPException(
            status_code=404, detail=f"No summary found for symbol: {symbol}"
        )
    return payload


@app.get("/compare")
def compare(
    symbol1: str = Query(..., min_length=1),
    symbol2: str = Query(..., min_length=1),
    days: int = Query(90, ge=30, le=365),
) -> dict:
    series_1 = get_close_series(symbol1, days)
    series_2 = get_close_series(symbol2, days)

    if series_1.empty or series_2.empty:
        raise HTTPException(
            status_code=404, detail="Missing data for one or both symbols"
        )

    merged = series_1.merge(series_2, on="date", how="inner", suffixes=("_1", "_2"))
    if merged.empty:
        raise HTTPException(
            status_code=404, detail="No overlapping dates between symbols"
        )

    merged["norm_1"] = merged["close_1"] / merged["close_1"].iloc[0]
    merged["norm_2"] = merged["close_2"] / merged["close_2"].iloc[0]

    perf_1 = float((merged["norm_1"].iloc[-1] - 1.0) * 100)
    perf_2 = float((merged["norm_2"].iloc[-1] - 1.0) * 100)
    correlation = float(merged["close_1"].corr(merged["close_2"]))

    return {
        "symbol1": symbol1.upper(),
        "symbol2": symbol2.upper(),
        "days": days,
        "correlation": correlation,
        "performance_pct": {
            symbol1.upper(): perf_1,
            symbol2.upper(): perf_2,
        },
        "series": [
            {
                "date": row["date"].strftime("%Y-%m-%d"),
                symbol1.upper(): row["norm_1"],
                symbol2.upper(): row["norm_2"],
            }
            for _, row in merged.iterrows()
        ],
    }


@app.get("/movers")
def movers(limit: int = Query(3, ge=1, le=10)) -> dict:
    return get_top_movers(limit)


@app.get("/predict/{symbol}")
def predict(
    symbol: str,
    days: int = Query(90, ge=30, le=365),
    future: int = Query(7, ge=1, le=30),
) -> dict:
    series = get_close_series(symbol, days)
    if len(series) < 2:
        raise HTTPException(
            status_code=404, detail=f"Not enough data to predict for symbol: {symbol}"
        )

    y = series["close"].to_numpy(dtype=float)
    x = np.arange(len(y), dtype=float)
    slope, intercept = np.polyfit(x, y, 1)

    x_future = np.arange(len(y), len(y) + future, dtype=float)
    y_future = slope * x_future + intercept

    last_date = series["date"].iloc[-1].to_pydatetime().date()
    prediction_points = [
        {
            "date": (last_date + timedelta(days=i + 1)).strftime("%Y-%m-%d"),
            "predicted_close": float(max(0.0, value)),
        }
        for i, value in enumerate(y_future)
    ]

    return {
        "symbol": symbol.upper(),
        "model": "linear_trend",
        "window_days": days,
        "future_days": future,
        "prediction": prediction_points,
    }


@app.post("/refresh/{symbol}")
def refresh_symbol(symbol: str, name: str = Query("Unknown Company")) -> dict:
    result = ingest_symbol(symbol, name)
    return {"status": "ok", "ingestion": result}
