# -*- coding: utf-8 -*-
"""
실험: (1) 노는 현금을 지수 ETF에 넣기, (2) 눌림목(상승 추세 중 단기 과매도) 전략 추가.
실제 봇 코드(config/portfolio/screener)는 건드리지 않고, 여기서만 변형해 비교한다.

실행: cd ~/stock-bot && python3 experiments/exp_park_pullback.py
"""
import os, sys, pickle
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import WATCHLIST_KR, WATCHLIST_US, PORTFOLIO_CONFIG
from data_fetcher import fetch_universe
from screener import screen_universe
from portfolio import PaperPortfolio

CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data_3y.pkl")
PARK_TICKERS = ["069500.KS", "SPY"]
TEST_YEARS = 2   # 앞 1년은 200일 이동평균 계산용, 뒤 2년만 성과 측정

# ── 눌림목 전략 파라미터 ──
PB = {
    "ma_long": 200,        # 장기 추세: 종가 > 200일선
    "rsi_len": 2,
    "rsi_max": 10.0,       # RSI(2) 10 미만 = 단기 과매도
    "exit_ma": 5,          # 종가가 5일선 위로 올라오면 청산
    "stop_loss_pct": -10.0,
    "max_hold_days": 10,
    "min_avg_trading_value": 10_000_000_000,  # 대형주 위주 (100억)
}


def load_data():
    if os.path.exists(CACHE):
        return pickle.load(open(CACHE, "rb"))
    tickers = list(dict.fromkeys(WATCHLIST_KR + WATCHLIST_US + PARK_TICKERS))
    data = fetch_universe(tickers, period="3y")
    pickle.dump(data, open(CACHE, "wb"))
    return data


def add_indicators(df):
    df = df.copy()
    df["ma_long"] = df["Close"].rolling(PB["ma_long"]).mean()
    df["ma_exit"] = df["Close"].rolling(PB["exit_ma"]).mean()
    delta = df["Close"].diff()
    up = delta.clip(lower=0).ewm(alpha=1 / PB["rsi_len"], adjust=False).mean()
    dn = (-delta.clip(upper=0)).ewm(alpha=1 / PB["rsi_len"], adjust=False).mean()
    df["rsi"] = 100 - 100 / (1 + up / dn.replace(0, 1e-12))
    df["tv20"] = (df["Close"] * df["Volume"]).rolling(20).mean()
    return df


def pullback_candidates(ind, date):
    out = []
    for t, df in ind.items():
        if t in PARK_TICKERS or date not in df.index:
            continue
        r = df.loc[date]
        if pd.isna(r["ma_long"]) or pd.isna(r["rsi"]):
            continue
        if r["Close"] > r["ma_long"] and r["rsi"] < PB["rsi_max"] and r["tv20"] >= PB["min_avg_trading_value"]:
            out.append((r["rsi"], t, float(r["Close"])))
    return [(t, c) for _, t, c in sorted(out)]  # 가장 과매도된 순


class ExpPortfolio(PaperPortfolio):
    def __init__(self, park=None):
        super().__init__()
        self.park_ticker = None   # 본체 park 기능은 끄고 이 실험용 구현만 쓴다
        self.park = park          # None이면 현금 그대로
        self.park_shares = 0.0
        self.park_price = None
        self.kind = {}            # ticker -> "mom" | "pb"

    def total_value(self, price_map):
        # 본체 PaperPortfolio의 park 기능과 겹치지 않게 직접 계산
        v = self.cash + sum(p.shares * price_map.get(t, p.entry_price) for t, p in self.positions.items())
        if self.park and self.park_shares:
            v += self.park_shares * price_map.get(self.park, self.park_price)
        return v

    def _fee(self, amt):
        return amt * PORTFOLIO_CONFIG["commission_pct"] / 100

    def raise_cash(self, need):
        """매수 자금이 모자라면 ETF를 필요한 만큼 판다."""
        if not self.park or self.park_shares <= 0 or self.cash >= need:
            return
        sell_amt = min((need - self.cash) * 1.001, self.park_shares * self.park_price)
        self.park_shares -= sell_amt / self.park_price
        self.cash += sell_amt - self._fee(sell_amt)

    def park_cash(self):
        if not self.park or self.park_price is None or self.cash <= 0:
            return
        amt = self.cash * 0.999
        self.park_shares += (amt - self._fee(amt)) / self.park_price
        self.cash -= amt

    def try_buy(self, ticker, date, price, kind, price_map):
        if ticker in self.positions or len(self.positions) >= PORTFOLIO_CONFIG["max_positions"]:
            return False
        budget = self.total_value(price_map) * PORTFOLIO_CONFIG["position_size_pct"]
        self.raise_cash(budget)
        if super().buy(ticker, date, price):
            self.kind[ticker] = kind
            return True
        return False

    def check_exit_conditions(self, date, ohlc_map, ind=None):
        pb = {t: p for t, p in self.positions.items() if self.kind.get(t) == "pb"}
        # 모멘텀 종목은 기존 청산 규칙 그대로
        saved = {t: self.positions.pop(t) for t in pb}
        super().check_exit_conditions(date, ohlc_map)
        self.positions.update(saved)
        for t, pos in pb.items():
            bar = ohlc_map.get(t)
            if bar is None:
                continue
            pos.hold_days += 1
            stop = pos.entry_price * (1 + PB["stop_loss_pct"] / 100)
            if bar["low"] <= stop:
                self.sell(t, date, min(stop, bar["close"]), "pb_stop_loss")
            elif ind and date in ind[t].index and bar["close"] > ind[t].loc[date, "ma_exit"]:
                self.sell(t, date, bar["close"], "pb_revert")
            elif pos.hold_days >= PB["max_hold_days"]:
                self.sell(t, date, bar["close"], "pb_max_hold")


def run(data, ind, dates, use_mom=True, use_pb=False, park=None):
    pf = ExpPortfolio(park=park)
    universe = {t: df for t, df in data.items() if t not in PARK_TICKERS}
    for date in dates:
        ohlc, price = {}, {}
        for t, df in data.items():
            if date in df.index:
                r = df.loc[date]
                ohlc[t] = {"low": float(r["Low"]), "high": float(r["High"]), "close": float(r["Close"])}
                price[t] = float(r["Close"])
        if park and park in price:
            pf.park_price = price[park]
        pf.check_exit_conditions(date, ohlc, ind)
        if use_mom:
            for _, row in screen_universe(universe, as_of_date=date).iterrows():
                pf.try_buy(row["ticker"], date, row["close"], "mom", price)
        if use_pb:
            for t, c in pullback_candidates(ind, date):
                pf.try_buy(t, date, c, "pb", price)
        pf.park_cash()
        pf.record_equity(date, price)
    return pf


def stats(pf):
    eq = pd.Series([e["total_value"] for e in pf.equity_curve])
    ret = (eq.iloc[-1] / eq.iloc[0] - 1) * 100
    mdd = ((eq / eq.cummax()) - 1).min() * 100
    sells = [t for t in pf.trade_log if t["action"] == "SELL"]
    by = {}
    for k in ("mom", "pb"):
        s = [t for t in sells if (t["reason"].startswith("pb_")) == (k == "pb")]
        if s:
            by[k] = (len(s), sum(t["pnl_pct"] > 0 for t in s) / len(s) * 100)
    return ret, mdd, len(sells), by


def main():
    data = load_data()
    ind = {t: add_indicators(df) for t, df in data.items()}
    all_dates = sorted(set().union(*[df.index for df in data.values()]))
    start = all_dates[-1] - pd.DateOffset(years=TEST_YEARS)
    dates = [d for d in all_dates if d >= start]
    print(f"종목 {len(data)}개, 측정 기간 {dates[0].date()} ~ {dates[-1].date()} ({len(dates)}일)\n")

    for t in PARK_TICKERS:
        s = data[t]["Close"]; s = s[s.index >= start]
        e = pd.Series(s.values)
        print(f"  [기준] {t} 그냥 보유: {(s.iloc[-1]/s.iloc[0]-1)*100:+.1f}%  최대낙폭 {((e/e.cummax())-1).min()*100:.1f}%")
    print()

    cases = [
        ("현재 전략 (모멘텀만, 현금 대기)", dict()),
        ("1번: 모멘텀 + 현금→KODEX200", dict(park="069500.KS")),
        ("1번: 모멘텀 + 현금→SPY", dict(park="SPY")),
        ("2번: 눌림목만", dict(use_mom=False, use_pb=True)),
        ("2번: 모멘텀 + 눌림목", dict(use_pb=True)),
        ("1+2: 모멘텀 + 눌림목 + 현금→KODEX200", dict(use_pb=True, park="069500.KS")),
        ("1+2: 모멘텀 + 눌림목 + 현금→SPY", dict(use_pb=True, park="SPY")),
    ]
    print(f"{'전략':<38}{'수익률':>9}{'최대낙폭':>9}{'거래수':>7}  세부(거래수/승률)")
    for name, kw in cases:
        ret, mdd, n, by = stats(run(data, ind, dates, **kw))
        detail = ", ".join(f"{'모멘텀' if k=='mom' else '눌림목'} {c}건/{w:.0f}%" for k, (c, w) in by.items())
        print(f"{name:<38}{ret:>+8.1f}%{mdd:>8.1f}%{n:>7}  {detail}")


if __name__ == "__main__":
    main()
