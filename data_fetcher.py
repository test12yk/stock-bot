# -*- coding: utf-8 -*-
"""
yfinance를 이용한 시세 데이터 수집.
한국 종목은 티커 뒤에 .KS(코스피) / .KQ(코스닥)를 붙여서 조회합니다.
"""
import pandas as pd
import yfinance as yf
import time


def fetch_history(ticker: str, period: str = "3mo", interval: str = "1d",
                   retries: int = 3, pause: float = 1.5) -> pd.DataFrame:
    """단일 종목의 OHLCV 히스토리를 가져온다. 실패 시 재시도."""
    last_err = None
    for attempt in range(retries):
        try:
            df = yf.Ticker(ticker).history(period=period, interval=interval)
            if df is None or df.empty:
                raise ValueError(f"빈 데이터: {ticker}")
            df = df.dropna(subset=["Close", "Volume"])
            df.index.name = "Date"
            return df
        except Exception as e:
            last_err = e
            time.sleep(pause)
    raise RuntimeError(f"[{ticker}] 데이터 조회 실패: {last_err}")


def fetch_universe(tickers: list, period: str = "3mo", interval: str = "1d") -> dict:
    """여러 종목을 조회해 {ticker: DataFrame} 딕셔너리로 반환. 실패한 종목은 건너뜀."""
    data = {}
    for t in tickers:
        try:
            data[t] = fetch_history(t, period=period, interval=interval)
        except RuntimeError as e:
            print(f"  ⚠ {e}")
    return data


def is_korean_ticker(ticker: str) -> bool:
    return ticker.endswith(".KS") or ticker.endswith(".KQ")
