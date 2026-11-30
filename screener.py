# -*- coding: utf-8 -*-
"""
'전일 대비 상승률 N% 이상' + '거래량 급증' 조건으로 매수 후보를 추려내는 스크리너.
"""
import pandas as pd
from typing import Optional
from config import SCREEN_CONFIG
from data_fetcher import is_korean_ticker


def _day_metrics(hist: pd.DataFrame, idx: int, window: int):
    """hist.iloc[idx] 날짜의 상승률/거래량배수를 계산. 계산 불가하면 None."""
    if idx - 1 < 0 or idx - window < 0:
        return None
    today_row = hist.iloc[idx]
    yesterday_row = hist.iloc[idx - 1]
    price_change_pct = (today_row["Close"] - yesterday_row["Close"]) / yesterday_row["Close"] * 100
    avg_volume = hist["Volume"].iloc[idx - window: idx].mean()  # 해당일 제외 직전 N일 평균
    if avg_volume <= 0:
        return None
    volume_ratio = today_row["Volume"] / avg_volume
    return today_row, price_change_pct, volume_ratio


def evaluate_ticker_on_date(ticker: str, df: pd.DataFrame, as_of_date) -> Optional[dict]:
    """
    특정 날짜(as_of_date) 기준으로 스크리닝 조건을 만족하는지 평가.
    df: fetch_history()로 받은 OHLCV (일봉)

    '전조(precursor) → 확정(confirmation)' 2단계 구조:
      - 확정일(당일, offset=0): min_price_change_pct / min_volume_ratio를 만족해야 함 (본신호)
      - 전조일(하루 전, offset=1): 더 낮은 precursor_* 기준만 넘으면 됨 (예열 신호)
    confirmation_days가 1이면 전조 체크 없이 당일 신호만으로 판단(기존 방식과 동일).

    반환: 조건 충족 시 후보 정보 dict, 아니면 None
    """
    cfg = SCREEN_CONFIG
    window = cfg["volume_avg_window"]
    confirm_days = max(1, cfg.get("confirmation_days", 1))

    # as_of_date 이하 데이터만 사용 (미래 데이터 참조 방지 - 백테스트 룩어헤드 버그 방지)
    hist = df[df.index <= as_of_date]
    if len(hist) < window + confirm_days + 1:
        return None

    idx_today = len(hist) - 1
    m = _day_metrics(hist, idx_today, window)
    if m is None:
        return None
    today, price_change_pct, volume_ratio = m

    # ── 확정일(당일) 조건: 본신호 ──
    if price_change_pct < cfg["min_price_change_pct"]:
        return None
    if cfg["max_price_change_pct"] is not None and price_change_pct > cfg["max_price_change_pct"]:
        return None
    if volume_ratio < cfg["min_volume_ratio"]:
        return None

    # ── 전조일(하루 전) 조건: 더 낮은 예열 신호 ──
    if confirm_days >= 2:
        pm = _day_metrics(hist, idx_today - 1, window)
        if pm is None:
            return None
        _, pre_change_pct, pre_volume_ratio = pm
        if pre_change_pct < cfg["precursor_price_change_pct"]:
            return None
        if pre_volume_ratio < cfg["precursor_volume_ratio"]:
            return None

    avg_trading_value = (hist["Close"] * hist["Volume"]).iloc[-window:].mean()
    if avg_trading_value < cfg["min_avg_trading_value"]:
        return None

    min_price = cfg["min_price_kr"] if is_korean_ticker(ticker) else cfg["min_price_us"]
    if today["Close"] < min_price:
        return None

    return {
        "ticker": ticker,
        "date": hist.index[-1],
        "close": round(float(today["Close"]), 2),
        "price_change_pct": round(float(price_change_pct), 2),
        "volume_ratio": round(float(volume_ratio), 2),
        "avg_trading_value": round(float(avg_trading_value), 0),
    }


def screen_universe(data: dict, as_of_date) -> pd.DataFrame:
    """유니버스 전체를 스크리닝해서 조건 충족 후보 목록을 반환 (상승률순 정렬)."""
    results = []
    for ticker, df in data.items():
        res = evaluate_ticker_on_date(ticker, df, as_of_date)
        if res:
            results.append(res)

    if not results:
        return pd.DataFrame(columns=[
            "ticker", "date", "close", "price_change_pct", "volume_ratio", "avg_trading_value"
        ])

    out = pd.DataFrame(results).sort_values("price_change_pct", ascending=False).reset_index(drop=True)
    return out


def near_signal_universe(data: dict, as_of_date, limit: int = 5) -> pd.DataFrame:
    """'거의 신호' 종목: 오늘 전조(precursor) 조건은 넘었지만 본신호는 아닌 종목.
    내일 본신호 기준(상승률·거래량)을 넘으면 매수 신호로 확정될 수 있는 후보라 알림용으로만 쓴다.
    유동성·동전주 필터는 본신호와 같게 적용하고, 상승률순 상위 limit개만 반환."""
    cfg = SCREEN_CONFIG
    window = cfg["volume_avg_window"]
    results = []
    for ticker, df in data.items():
        hist = df[df.index <= as_of_date]
        if len(hist) < window + 1:
            continue
        m = _day_metrics(hist, len(hist) - 1, window)
        if m is None:
            continue
        today, price_change_pct, volume_ratio = m
        if price_change_pct < cfg["precursor_price_change_pct"] or volume_ratio < cfg["precursor_volume_ratio"]:
            continue
        if price_change_pct >= cfg["min_price_change_pct"] and volume_ratio >= cfg["min_volume_ratio"]:
            continue  # 이미 본신호 수준 (확정 후보 쪽에서 다룸)
        avg_trading_value = (hist["Close"] * hist["Volume"]).iloc[-window:].mean()
        if avg_trading_value < cfg["min_avg_trading_value"]:
            continue
        min_price = cfg["min_price_kr"] if is_korean_ticker(ticker) else cfg["min_price_us"]
        if today["Close"] < min_price:
            continue
        results.append({
            "ticker": ticker,
            "price_change_pct": round(float(price_change_pct), 2),
            "volume_ratio": round(float(volume_ratio), 2),
        })
    if not results:
        return pd.DataFrame(columns=["ticker", "price_change_pct", "volume_ratio"])
    out = pd.DataFrame(results).sort_values("price_change_pct", ascending=False).reset_index(drop=True)
    return out.head(limit)
