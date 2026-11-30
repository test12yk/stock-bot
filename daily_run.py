# -*- coding: utf-8 -*-
"""
매일 실행하는 스크립트.
1) 오늘자 시세를 가져와서 조건(상승률+거래량 급증)을 만족하는 종목을 찾고
2) 저장된 모의 포트폴리오 상태를 불러와 매수/매도를 시뮬레이션한 뒤
3) 결과를 콘솔에 출력하고 JSON으로 저장합니다.

실제 증권사 주문은 나가지 않습니다 (모의투자 전용).
크론(cron)이나 작업 스케줄러에 등록해서 매일 장 마감 후 실행하면 됩니다.
"""
import json
import os
from datetime import datetime

from data_fetcher import fetch_universe, is_korean_ticker
from screener import screen_universe, near_signal_universe
from portfolio import PaperPortfolio
from config import WATCHLIST_KR, WATCHLIST_US, PORTFOLIO_CONFIG, PARK_CONFIG, KAKAO_CONFIG, KIS_CONFIG, display_name
from news_fetcher import fetch_news_headlines

STATE_FILE = "portfolio_state.json"


def load_portfolio() -> PaperPortfolio:
    pf = PaperPortfolio()
    pf.first_run_date = None
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)
        pf.cash = state["cash"]
        pf.trade_log = state.get("trade_log", [])
        pf.first_run_date = state.get("first_run_date")
        pf.park_shares = state.get("park_shares", 0.0)
        pf.park_price = state.get("park_price")
        from portfolio import Position
        pf.positions = {
            t: Position(**p) for t, p in state.get("positions", {}).items()
        }
    return pf


def save_portfolio(pf: PaperPortfolio):
    state = {
        "cash": pf.cash,
        "positions": {t: vars(p) for t, p in pf.positions.items()},
        "trade_log": pf.trade_log,
        "park_ticker": pf.park_ticker,
        "park_shares": pf.park_shares,
        "park_price": pf.park_price,
        "initial_cash": PORTFOLIO_CONFIG["initial_cash"],
        "first_run_date": pf.first_run_date or datetime.now().date().isoformat(),
        "last_run": datetime.now().isoformat(),
    }
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2, default=str)


def build_kakao_message(pf, price_map, candidates, bought, sold, latest_date, near=None) -> str:
    lines = [f"📊 스톡봇 일일 리포트 ({latest_date:%Y-%m-%d})"]

    total_value = pf.total_value(price_map)
    lines.append(f"💰 총자산: {total_value:,.0f} / 현금: {pf.cash:,.0f}")
    if pf.park_shares:
        park_value = pf.park_shares * price_map.get(pf.park_ticker, pf.park_price or 0)
        lines.append(f"🏦 대기자금 {display_name(pf.park_ticker)}: {park_value:,.0f}")

    if pf.positions:
        lines.append("\n📦 보유 종목:")
        for ticker, pos in pf.positions.items():
            price = price_map.get(ticker, pos.entry_price)
            pnl_pct = (price - pos.entry_price) / pos.entry_price * 100
            lines.append(f"  - {display_name(ticker)}: {pnl_pct:+.1f}% ({pos.entry_price:,.0f} → {price:,.0f})")
    else:
        lines.append("\n📦 보유 종목: 없음")

    if bought:
        lines.append("\n✅ 오늘 신규 매수: " + ", ".join(display_name(t) for t in bought))
    if sold:
        sold_desc = [f"{display_name(t['ticker'])}({t['reason']}, {t['pnl_pct']:+.1f}%)" for t in sold]
        lines.append("❌ 오늘 청산: " + ", ".join(sold_desc))

    if not candidates.empty:
        cand_names = [display_name(t) for t in candidates["ticker"].tolist()]
        lines.append("\n🔍 오늘 조건 충족 후보: " + ", ".join(cand_names))

    if near is not None and not near.empty:
        lines.append("\n👀 거의 신호 (내일 확정될 수도 있는 후보, 자동매수 아님):")
        for _, r in near.iterrows():
            lines.append(f"  - {display_name(r['ticker'])}: {r['price_change_pct']:+.1f}%, 거래량 {r['volume_ratio']:.1f}배")

    news_tickers = list(pf.positions.keys()) + bought
    if news_tickers:
        news_lines = []
        for ticker in dict.fromkeys(news_tickers):  # 중복 제거, 순서 유지
            headlines = fetch_news_headlines(display_name(ticker), KAKAO_CONFIG.get("news_per_ticker", 2))
            for h in headlines:
                news_lines.append(f"  · [{display_name(ticker)}] {h}")
        if news_lines:
            lines.append("\n📰 관련 뉴스:")
            lines.extend(news_lines)

    return "\n".join(lines)


def sync_to_kis(pf: PaperPortfolio, bought: list, sold: list):
    """내부 시뮬레이션에서 발생한 매수/매도를 실제 KIS 모의투자 계좌에도 반영.
    국내주식(KS/KQ)만 지원하며, 종목별로 실패해도 나머지 처리는 계속 진행한다.
    (지금은 쓰지 않음: 이 스크립트는 장 마감 뒤에 돌아서 주문이 '장종료'로 거절된다.
     모의계좌 반영은 다음 날 장중에 kis_sync.py가 잔고를 맞추는 방식으로 한다.)
    """
    if not KIS_CONFIG.get("enabled"):
        return
    from kis_api import buy_order, sell_order

    for ticker in bought:
        if not is_korean_ticker(ticker):
            continue
        qty = int(pf.positions[ticker].shares)
        if qty < 1:
            print(f"  ⚠ KIS 매수 스킵({ticker}): 시뮬레이션 수량이 1주 미만")
            continue
        try:
            buy_order(ticker, qty)
            print(f"  ✅ KIS 모의투자 매수 주문 전송: {ticker} {qty}주")
        except Exception as e:
            print(f"  ⚠ KIS 매수 주문 실패({ticker}): {e}")

    for t in sold:
        ticker = t["ticker"]
        if not is_korean_ticker(ticker):
            continue
        qty = int(t["shares"])
        if qty < 1:
            print(f"  ⚠ KIS 매도 스킵({ticker}): 시뮬레이션 수량이 1주 미만")
            continue
        try:
            sell_order(ticker, qty)
            print(f"  ✅ KIS 모의투자 매도 주문 전송: {ticker} {qty}주")
        except Exception as e:
            print(f"  ⚠ KIS 매도 주문 실패({ticker}): {e}")


def run_daily(tickers=None):
    if tickers is None:
        tickers = WATCHLIST_KR + WATCHLIST_US

    print(f"[{datetime.now():%Y-%m-%d %H:%M}] 일일 스크리닝 시작")
    park_ticker = PARK_CONFIG["ticker"] if PARK_CONFIG.get("enabled") else None
    data = fetch_universe(tickers, period="2mo")
    if not data:
        print("데이터를 가져오지 못했습니다. 네트워크 상태를 확인하세요.")
        return
    # 대기자금 ETF 시세는 평가용으로만 받고, 매수 후보 스크리닝 대상에는 넣지 않는다
    park_data = fetch_universe([park_ticker], period="5d") if park_ticker else {}

    latest_date = max(df.index.max() for df in data.values())
    candidates = screen_universe(data, as_of_date=latest_date)
    near = near_signal_universe(data, as_of_date=latest_date)

    print(f"\n📌 조건 충족 후보 ({latest_date:%Y-%m-%d} 기준): {len(candidates)}개")
    if not candidates.empty:
        print(candidates.to_string(index=False))
    else:
        print("오늘은 조건을 만족하는 종목이 없습니다.")

    pf = load_portfolio()
    price_map = {t: float(df["Close"].iloc[-1]) for t, df in data.items()}
    if park_ticker in park_data:
        pf.park_price = float(park_data[park_ticker]["Close"].iloc[-1])
        price_map[park_ticker] = pf.park_price
    ohlc_map = {
        t: {"low": float(df["Low"].iloc[-1]), "high": float(df["High"].iloc[-1]), "close": float(df["Close"].iloc[-1])}
        for t, df in data.items()
    }

    # 보유 종목 청산 조건 체크 (오늘 발생한 매도만 따로 추적)
    trades_before = len(pf.trade_log)
    pf.check_exit_conditions(latest_date, ohlc_map)
    sold = [t for t in pf.trade_log[trades_before:] if t["action"] == "SELL"]

    # 신규 후보 모의 매수
    bought = []
    for _, row in candidates.iterrows():
        if pf.buy(row["ticker"], latest_date, row["close"]):
            bought.append(row["ticker"])

    # 남는 현금은 대기자금 ETF로 (매수에 필요한 돈은 pf.buy()가 ETF를 팔아 마련함)
    pf.park_idle_cash(latest_date)

    pf.record_equity(latest_date, price_map)
    save_portfolio(pf)
    # KIS 모의계좌 반영은 다음 날 장중(14:00) kis_sync.py가 한다

    print(f"\n✅ 오늘 모의 매수 실행: {bought if bought else '없음'}")
    print(f"💰 현재 현금: {pf.cash:,.0f} / 총 평가자산: {pf.total_value(price_map):,.0f}")
    print(f"📦 보유 종목: {list(pf.positions.keys())}")
    print(f"\n상태 저장 완료 → {STATE_FILE}")

    if KAKAO_CONFIG.get("enabled"):
        message = build_kakao_message(pf, price_map, candidates, bought, sold, latest_date, near)
        try:
            from kakao_notify import send_kakao_message
            ok = send_kakao_message(message)
            print(f"📩 카카오톡 알림 발송: {'성공' if ok else '실패'}")
        except Exception as e:
            print(f"⚠ 카카오톡 알림 발송 중 오류: {e}")


if __name__ == "__main__":
    run_daily()
