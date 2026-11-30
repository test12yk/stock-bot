# -*- coding: utf-8 -*-
"""
모의투자(paper trading) 포트폴리오.
실제 주문은 나가지 않고, 가상의 현금/보유종목만 계산합니다.
"""
from dataclasses import dataclass, field
from pandas.tseries.offsets import BDay
from config import PORTFOLIO_CONFIG, PARK_CONFIG


@dataclass
class Position:
    ticker: str
    entry_date: object
    entry_price: float
    shares: float
    hold_days: int = 0
    peak_price: float = 0.0  # 진입 후 지금까지의 최고가 (트레일링 스톱 기준점)


class PaperPortfolio:
    def __init__(self, initial_cash: float = None):
        cfg = PORTFOLIO_CONFIG
        self.cash = initial_cash if initial_cash is not None else cfg["initial_cash"]
        self.positions: dict[str, Position] = {}
        self.trade_log = []          # 모든 매수/매도 기록
        self.equity_curve = []       # (date, total_value) 기록
        self.cooldown_until = {}     # {ticker: 이 날짜 이전에는 재매수 금지}
        # 노는 현금을 넣어 두는 ETF (PARK_CONFIG). 슬롯(max_positions)에는 포함하지 않는다.
        self.park_ticker = PARK_CONFIG["ticker"] if PARK_CONFIG.get("enabled") else None
        self.park_shares = 0.0
        self.park_price = None

    # ── 매수 ──
    def buy(self, ticker: str, date, price: float):
        cfg = PORTFOLIO_CONFIG
        if ticker in self.positions:
            return False  # 이미 보유중
        cooldown = self.cooldown_until.get(ticker)
        if cooldown is not None and date < cooldown:
            return False  # 재진입 쿨다운 중 (매도 직후 휩쏘 방지)
        if len(self.positions) >= cfg["max_positions"]:
            return False  # 슬롯 초과

        total_equity = self.total_value({ticker: price})
        budget = total_equity * cfg["position_size_pct"]
        self._raise_cash_from_park(budget, date)
        budget = min(budget, self.cash)
        if budget < price:
            return False  # 1주도 못 삼

        commission = budget * cfg["commission_pct"] / 100
        shares = (budget - commission) / price
        cost = shares * price + commission
        if cost > self.cash:
            shares = self.cash / (price * (1 + cfg["commission_pct"] / 100))
            cost = shares * price * (1 + cfg["commission_pct"] / 100)

        self.cash -= cost
        self.positions[ticker] = Position(
            ticker=ticker, entry_date=date, entry_price=price, shares=shares, peak_price=price
        )
        self.trade_log.append({
            "date": date, "ticker": ticker, "action": "BUY",
            "price": round(price, 2), "shares": round(shares, 4),
            "amount": round(cost, 0), "reason": "screen_signal",
        })
        return True

    # ── 매도 ──
    def sell(self, ticker: str, date, price: float, reason: str):
        cfg = PORTFOLIO_CONFIG
        pos = self.positions.get(ticker)
        if not pos:
            return False

        proceeds = pos.shares * price
        commission = proceeds * cfg["commission_pct"] / 100
        proceeds -= commission
        self.cash += proceeds

        pnl_pct = (price - pos.entry_price) / pos.entry_price * 100
        self.trade_log.append({
            "date": date, "ticker": ticker, "action": "SELL",
            "price": round(price, 2), "shares": round(pos.shares, 4),
            "amount": round(proceeds, 0), "reason": reason,
            "pnl_pct": round(pnl_pct, 2),
        })
        del self.positions[ticker]

        cooldown_days = cfg.get("reentry_cooldown_days", 0)
        if cooldown_days > 0:
            self.cooldown_until[ticker] = date + BDay(cooldown_days)
        return True

    # ── 매일 보유 종목 점검 (익절/손절/기간만료) ──
    def check_exit_conditions(self, date, ohlc_map: dict):
        """
        ohlc_map: {ticker: {"low": .., "high": .., "close": ..}}
        종가만 보면 하루 만에 손절선을 훌쩍 넘겨 급락(갭하락)한 경우를 놓치므로,
        그날의 저가/고가까지 확인해서 장중에 손절/익절선에 닿았는지 체크한다.
        (보수적 가정: 저가가 손절선 이하면 손절이 먼저 체결됐다고 간주)

        use_trailing_stop=True면 고정 익절 대신 트레일링 스톱을 사용한다:
        수익률이 trailing_activation_pct를 넘기 전까지는 손절선만 보호하고,
        넘은 뒤로는 그동안의 최고가 대비 trailing_stop_pct 하락 시 매도한다.
        """
        cfg = PORTFOLIO_CONFIG
        for ticker in list(self.positions.keys()):
            pos = self.positions[ticker]
            bar = ohlc_map.get(ticker)
            if bar is None:
                continue
            pos.hold_days += 1

            close = bar["close"]
            low = bar.get("low", close)
            high = bar.get("high", close)
            pos.peak_price = max(pos.peak_price, high)

            stop_price = pos.entry_price * (1 + cfg["stop_loss_pct"] / 100)

            # 1) 손절선은 항상 최우선으로 보호 (트레일링 활성화 여부와 무관)
            if low <= stop_price:
                exec_price = min(stop_price, close)
                self.sell(ticker, date, exec_price, reason="stop_loss")
                continue

            if cfg.get("use_trailing_stop"):
                peak_gain_pct = (pos.peak_price - pos.entry_price) / pos.entry_price * 100
                trailing_active = peak_gain_pct >= cfg["trailing_activation_pct"]
                if trailing_active:
                    trail_price = pos.peak_price * (1 - cfg["trailing_stop_pct"] / 100)
                    if low <= trail_price:
                        exec_price = min(trail_price, close) if close < trail_price else trail_price
                        exec_price = max(exec_price, stop_price)  # 손절선보다 낮게 팔지 않도록 보정
                        self.sell(ticker, date, exec_price, reason="trailing_stop")
                        continue
                    # 트레일링 활성화 중에는 max_hold_days 대신 더 넉넉한 절대 상한선을 적용
                    if pos.hold_days >= cfg.get("trailing_max_hold_days", cfg["max_hold_days"]):
                        self.sell(ticker, date, close, reason="trailing_max_hold_days")
                    continue
                # 트레일링 미활성 상태: 목표가 없이 보유하되, 일반 max_hold_days는 그대로 적용
            else:
                tp_price = pos.entry_price * (1 + cfg["take_profit_pct"] / 100)
                if high >= tp_price:
                    self.sell(ticker, date, tp_price, reason="take_profit")
                    continue

            if pos.hold_days >= cfg["max_hold_days"]:
                self.sell(ticker, date, close, reason="max_hold_days")

    # ── 노는 현금 ETF ──
    def _park_fee(self, amount: float) -> float:
        return amount * PORTFOLIO_CONFIG["commission_pct"] / 100

    def _raise_cash_from_park(self, need: float, date):
        """매수 자금이 모자라면 ETF를 필요한 만큼 판다."""
        if not self.park_ticker or self.park_shares <= 0 or not self.park_price or self.cash >= need:
            return
        amount = min((need - self.cash) * 1.001, self.park_shares * self.park_price)
        self.park_shares -= amount / self.park_price
        self.cash += amount - self._park_fee(amount)
        self.trade_log.append({
            "date": date, "ticker": self.park_ticker, "action": "PARK_SELL",
            "price": round(self.park_price, 2), "shares": round(amount / self.park_price, 4),
            "amount": round(amount, 0), "reason": "fund_buy",
        })

    def park_idle_cash(self, date):
        """노는 돈(현금+ETF)의 frac 비율이 ETF가 되도록 남는 현금을 ETF로 산다."""
        if not self.park_ticker or not self.park_price:
            return
        park_value = self.park_shares * self.park_price
        gap = PARK_CONFIG["frac"] * (self.cash + park_value) - park_value
        if gap <= 0 or gap < self.cash * 0.01:
            return
        amount = min(gap, self.cash)
        shares = (amount - self._park_fee(amount)) / self.park_price
        self.park_shares += shares
        self.cash -= amount
        self.trade_log.append({
            "date": date, "ticker": self.park_ticker, "action": "PARK_BUY",
            "price": round(self.park_price, 2), "shares": round(shares, 4),
            "amount": round(amount, 0), "reason": "idle_cash",
        })

    def total_value(self, price_map: dict) -> float:
        value = self.cash
        for ticker, pos in self.positions.items():
            price = price_map.get(ticker, pos.entry_price)
            value += pos.shares * price
        if self.park_shares:
            value += self.park_shares * price_map.get(self.park_ticker, self.park_price or 0)
        return value

    def record_equity(self, date, price_map: dict):
        self.equity_curve.append({"date": date, "total_value": self.total_value(price_map)})

    def summary(self):
        sells = [t for t in self.trade_log if t["action"] == "SELL"]
        wins = [t for t in sells if t["pnl_pct"] > 0]
        return {
            "final_cash": round(self.cash, 0),
            "open_positions": list(self.positions.keys()),
            "total_trades": len(sells),
            "win_trades": len(wins),
            "win_rate_pct": round(len(wins) / len(sells) * 100, 1) if sells else 0.0,
        }
