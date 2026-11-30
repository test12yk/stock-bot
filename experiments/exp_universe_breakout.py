# -*- coding: utf-8 -*-
"""
실험 2: 신호 기준은 그대로 두고 기회를 늘리는 방법 비교.
  A) 미국 유니버스를 30개 → S&P100 수준(약 100개)으로 확대
  B) 52주 신고가 + 거래량 돌파 신호 추가 (청산은 기존 모멘텀 규칙)
  C) '거의 신호'(오늘 전조 조건만 충족) 종목이 하루 몇 개나 나오는지 (알림 스팸 여부 확인용)
비용은 편도 0.15%(세금·슬리피지 포함 가정). exp_park_pullback.py의 시뮬레이터를 재사용한다.

실행: cd ~/stock-bot && python3 experiments/exp_universe_breakout.py
"""
import os, sys, pickle
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
from config import PORTFOLIO_CONFIG, SCREEN_CONFIG, WATCHLIST_US
from data_fetcher import fetch_universe
import exp_park_pullback as base

PORTFOLIO_CONFIG["commission_pct"] = 0.15

US_EXTRA = [
    "ABBV", "ABT", "ACN", "AIG", "AMGN", "AMT", "AXP", "BA", "BAC", "BK", "BKNG", "BLK",
    "BMY", "BRK-B", "C", "CAT", "CHTR", "CL", "CMCSA", "COF", "COP", "CSCO", "CVS", "CVX",
    "DE", "DHR", "DUK", "EMR", "F", "FDX", "GD", "GE", "GILD", "GM", "GS", "HON", "INTU",
    "ISRG", "LIN", "LLY", "LMT", "LOW", "MDLZ", "MDT", "MET", "MMM", "MO", "MRK", "MS",
    "NEE", "NKE", "NOW", "PFE", "PLTR", "PM", "RTX", "SBUX", "SCHW", "SO", "SPG", "T",
    "TMO", "TMUS", "UBER", "UNH", "UNP", "UPS", "USB", "VZ", "WFC", "XOM",
]
CACHE_EXTRA = os.path.join(HERE, "data_3y_us_extra.pkl")

BO = {"lookback": 252, "min_volume_ratio": 2.0, "min_change_pct": 2.0,
      "min_avg_trading_value": 10_000_000_000}


def load_extra():
    if os.path.exists(CACHE_EXTRA):
        return pickle.load(open(CACHE_EXTRA, "rb"))
    d = fetch_universe(US_EXTRA, period="3y")
    pickle.dump(d, open(CACHE_EXTRA, "wb"))
    return d


def add_bo(df):
    df = df.copy()
    df["hi_prev"] = df["High"].shift(1).rolling(BO["lookback"]).max()
    df["vr"] = df["Volume"] / df["Volume"].shift(1).rolling(20).mean()
    df["chg"] = df["Close"].pct_change() * 100
    df["tv20"] = (df["Close"] * df["Volume"]).rolling(20).mean()
    return df


def breakout_candidates(bo, date):
    out = []
    for t, df in bo.items():
        if t in base.PARK_TICKERS or date not in df.index:
            continue
        r = df.loc[date]
        if pd.isna(r["hi_prev"]):
            continue
        if (r["Close"] > r["hi_prev"] and r["vr"] >= BO["min_volume_ratio"]
                and r["chg"] >= BO["min_change_pct"] and r["tv20"] >= BO["min_avg_trading_value"]):
            out.append((-r["vr"], t, float(r["Close"])))
    return [(t, c) for _, t, c in sorted(out)]


def run(data, ind, bo, dates, use_bo=False):
    """base.run과 같되 돌파 신호를 끼워 넣는다 (모멘텀 우선, 슬롯 공유)."""
    pf = base.ExpPortfolio()
    universe = {t: df for t, df in data.items() if t not in base.PARK_TICKERS}
    for date in dates:
        ohlc, price = {}, {}
        for t, df in data.items():
            if date in df.index:
                r = df.loc[date]
                ohlc[t] = {"low": float(r["Low"]), "high": float(r["High"]), "close": float(r["Close"])}
                price[t] = float(r["Close"])
        pf.check_exit_conditions(date, ohlc, ind)
        for _, row in base.screen_universe(universe, as_of_date=date).iterrows():
            pf.try_buy(row["ticker"], date, row["close"], "mom", price)
        if use_bo:
            for t, c in breakout_candidates(bo, date):
                pf.try_buy(t, date, c, "bo", price)
        pf.record_equity(date, price)
    return pf


def stats(pf):
    eq = pd.Series([e["total_value"] for e in pf.equity_curve])
    sells = [t for t in pf.trade_log if t["action"] == "SELL"]
    buys = [t for t in pf.trade_log if t["action"] == "BUY"]
    kinds = {}
    for b in buys:
        k = pf.kind.get(b["ticker"], "mom")
        kinds[k] = kinds.get(k, 0) + 1
    win = sum(t["pnl_pct"] > 0 for t in sells) / len(sells) * 100 if sells else 0
    avg = sum(t["pnl_pct"] for t in sells) / len(sells) if sells else 0
    return ((eq.iloc[-1] / eq.iloc[0] - 1) * 100, ((eq / eq.cummax()) - 1).min() * 100,
            len(buys), win, avg)


def near_signal_counts(data, dates):
    """오늘 전조 조건(상승률·거래량)만 넘고 본신호는 아닌 종목 수 / 일."""
    c = SCREEN_CONFIG
    per_day = []
    feats = {}
    for t, df in data.items():
        if t in base.PARK_TICKERS:
            continue
        chg = df["Close"].pct_change() * 100
        vr = df["Volume"] / df["Volume"].shift(1).rolling(c["volume_avg_window"]).mean()
        tv = (df["Close"] * df["Volume"]).rolling(c["volume_avg_window"]).mean()
        near = (chg >= c["precursor_price_change_pct"]) & (vr >= c["precursor_volume_ratio"]) \
            & (tv >= c["min_avg_trading_value"]) \
            & ~((chg >= c["min_price_change_pct"]) & (vr >= c["min_volume_ratio"]))
        feats[t] = near
    for d in dates:
        per_day.append(sum(bool(s.get(d, False)) for s in feats.values()))
    return pd.Series(per_day)


def main():
    data = base.load_data()
    extra = load_extra()
    all_dates = sorted(set().union(*[df.index for df in data.values()]))
    start = all_dates[-1] - pd.DateOffset(years=base.TEST_YEARS)

    cur = {t: df for t, df in data.items()}
    wide = {**cur, **extra}
    print(f"미국 확대분 {len(extra)}개 수집 (현재 미국 {len(WATCHLIST_US)}개 → {len(WATCHLIST_US) + len(extra)}개)\n")

    results = []
    for label, d, use_bo in [
        ("현재 (KR100 + US30)", cur, False),
        ("A) 미국 확대 (KR100 + US100)", wide, False),
        ("B) 현재 + 52주 신고가 돌파", cur, True),
        ("A+B) 미국 확대 + 신고가 돌파", wide, True),
    ]:
        ds = sorted(set().union(*[df.index for df in d.values()]))
        ds = [x for x in ds if x >= start]
        ind = {t: base.add_indicators(df) for t, df in d.items()}
        bo = {t: add_bo(df) for t, df in d.items()}
        results.append((label, *stats(run(d, ind, bo, ds, use_bo))))

    print(f"{'전략':<30}{'수익률':>9}{'최대낙폭':>9}{'매수건':>7}{'승률':>7}{'평균손익':>9}")
    for label, ret, mdd, n, win, avg in results:
        print(f"{label:<30}{ret:>+8.1f}%{mdd:>8.1f}%{n:>7}{win:>6.0f}%{avg:>+8.2f}%")

    ds = [x for x in all_dates if x >= start]
    s = near_signal_counts(wide, sorted(set().union(*[df.index for df in wide.values()]) & set(ds)))
    print(f"\nC) '거의 신호' 종목 수(달력 기준 하루, 한·미 합산): 평균 {s.mean():.1f}개, "
          f"중앙값 {s.median():.0f}개, 상위10% {s.quantile(0.9):.0f}개, 0개인 날 {(s == 0).mean() * 100:.0f}%")


if __name__ == "__main__":
    main()
