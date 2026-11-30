# -*- coding: utf-8 -*-
"""
실험 3: 노는 현금을 어디에(어떤 ETF), 얼마나(비중) 넣을지 비교.
모멘텀 전략은 그대로, 비용 편도 0.15%. exp_park_pullback.py의 시뮬레이터 재사용.
실행: cd ~/stock-bot && python3 experiments/exp_park_options.py
"""
import os, sys, pickle
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
from config import PORTFOLIO_CONFIG
from data_fetcher import fetch_universe
import exp_park_pullback as base

PORTFOLIO_CONFIG["commission_pct"] = 0.15
ETFS = {
    "069500.KS": "KODEX 200",
    "379800.KS": "KODEX 미국S&P500",
    "133690.KS": "TIGER 미국나스닥100",
    "161510.KS": "PLUS 고배당주",
    "459580.KS": "KODEX CD금리액티브",
}
CACHE = os.path.join(HERE, "data_3y_etf.pkl")


class FracPortfolio(base.ExpPortfolio):
    """노는 돈(현금+ETF)의 frac 비율만 ETF로 유지."""
    def __init__(self, park, frac):
        super().__init__(park=park)
        self.frac = frac

    def park_cash(self):
        if not self.park or self.park_price is None:
            return
        park_val = self.park_shares * self.park_price
        gap = self.frac * (self.cash + park_val) - park_val
        if gap > self.cash * 0.01 and gap > 0:   # 너무 잦은 소액 매수는 생략
            amt = min(gap, self.cash)
            self.park_shares += (amt - self._fee(amt)) / self.park_price
            self.cash -= amt


def main():
    data = base.load_data()
    if os.path.exists(CACHE):
        etf = pickle.load(open(CACHE, "rb"))
    else:
        etf = fetch_universe(list(ETFS), period="3y"); pickle.dump(etf, open(CACHE, "wb"))
    data = {**data, **etf}
    ind = {t: base.add_indicators(df) for t, df in data.items()}
    all_dates = sorted(set().union(*[df.index for df in data.values()]))
    start = all_dates[-1] - pd.DateOffset(years=base.TEST_YEARS)
    dates = [d for d in all_dates if d >= start]
    universe = {t: df for t, df in data.items() if t not in base.PARK_TICKERS and t not in ETFS}

    def sim(park, frac):
        pf = FracPortfolio(park, frac)
        for date in dates:
            ohlc, price = {}, {}
            for t, df in data.items():
                if date in df.index:
                    r = df.loc[date]
                    ohlc[t] = {"low": float(r["Low"]), "high": float(r["High"]), "close": float(r["Close"])}
                    price[t] = float(r["Close"])
            if park in price:
                pf.park_price = price[park]
            pf.check_exit_conditions(date, ohlc, ind)
            for _, row in base.screen_universe(universe, as_of_date=date).iterrows():
                pf.try_buy(row["ticker"], date, row["close"], "mom", price)
            pf.park_cash()
            pf.record_equity(date, price)
        eq = pd.Series([e["total_value"] for e in pf.equity_curve])
        return (eq.iloc[-1] / eq.iloc[0] - 1) * 100, ((eq / eq.cummax()) - 1).min() * 100

    print(f"측정 기간 {dates[0].date()} ~ {dates[-1].date()}\n")
    print(f"{'ETF':<20}{'그냥보유':>9}{'낙폭':>8} |{'30%':>8}{'낙폭':>7} |{'50%':>8}{'낙폭':>7} |{'100%':>8}{'낙폭':>7}")
    r0, m0 = sim(None, 0)
    print(f"{'(현금 대기)':<20}{'':>17} | 전략 {r0:+.1f}% / 낙폭 {m0:.1f}%")
    for t, name in ETFS.items():
        if t not in etf:
            print(f"{name:<20} 데이터 없음"); continue
        s = etf[t]["Close"]; s = s[s.index >= start]
        first = s.index[0].date()
        hold = (s.iloc[-1] / s.iloc[0] - 1) * 100
        hmdd = ((s / s.cummax()) - 1).min() * 100
        row = f"{name:<20}{hold:>+8.1f}%{hmdd:>7.1f}% |"
        for f in (0.3, 0.5, 1.0):
            r, m = sim(t, f)
            row += f"{r:>+7.1f}%{m:>6.1f}% |"
        print(row + (f"  (데이터 {first}부터)" if first > dates[0].date() + pd.Timedelta(days=10) else ""))


if __name__ == "__main__":
    main()
