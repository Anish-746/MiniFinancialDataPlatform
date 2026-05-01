# Mini Financial Data Platform

A compact stock analytics platform built with **FastAPI + SQLite + Pandas**.
It ingests stock data (real via Yahoo Finance or deterministic mock fallback), cleans it, computes metrics, exposes REST APIs, and provides a lightweight dashboard.

## Features

- Data ingestion for sample NSE symbols (`INFY`, `TCS`, `RELIANCE`, `HDFCBANK`, `ICICIBANK`)
- Robust data cleaning and type normalization with Pandas
- Calculated metrics:
  - Daily Return = (CLOSE - OPEN) / OPEN
  - 7-day Moving Average (`ma_7`)
  - 52-week rolling High/Low (`high_52w`, `low_52w`)
  - Custom metric: annualized 14-day volatility (`volatility_14`)
- REST APIs with automatic Swagger docs at `/docs`
- Browser dashboard at `/dashboard` with Chart.js charts
- Top Gainers / Losers daily momentum widget
- Basic linear-trend prediction for next 7 days
- Docker and docker-compose setup

## Project Structure

- `main.py`: FastAPI app and REST endpoints
- `app/config.py`: configuration values
- `app/data_pipeline.py`: data fetch, clean, feature engineering
- `app/db.py`: SQLite schema and query layer
- `static/index.html`: dashboard page
- `static/app.js`: dashboard interactions and API integration
- `static/styles.css`: dashboard styling
- `requirements.txt`: dependencies

## Setup

1. Create and activate a virtual environment (optional if already active):

```bash
python -m venv .venv
.venv\Scripts\activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Run the app:

```bash
uvicorn main:app --reload
```

4. Open:

- API docs: `http://127.0.0.1:8000/docs`
- Dashboard: `http://127.0.0.1:8000/dashboard`

## API Endpoints

- `GET /companies` - List available companies
- `GET /data/{symbol}?days=30` - Last N days of stock data
- `GET /summary/{symbol}` - 52-week high, low, average close
- `GET /compare?symbol1=INFY&symbol2=TCS&days=90` - Compare performance and correlation
- `GET /movers?limit=3` - Top gainers and losers by latest day change
- `GET /predict/{symbol}?days=90&future=7` - Simple trend-based close price forecast
- `POST /refresh/{symbol}?name=Company` - Refresh/add a symbol

## Docker Run

Build and run via Docker Compose:

```bash
docker compose up --build
```

Then open:

- API docs: `http://127.0.0.1:8000/docs`
- Dashboard: `http://127.0.0.1:8000/dashboard`

