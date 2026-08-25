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

from data_fetcher import fetch_universe
from screener import screen_universe
from portfolio import PaperPortfolio
from config import WATCHLIST_KR, WATCHLIST_US, PORTFOLIO_CONFIG, KAKAO_CONFIG, display_name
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
        "initial_cash": PORTFOLIO_CONFIG["initial_cash"],
        "first_run_date": pf.first_run_date or datetime.now().date().isoformat(),
        "last_run": datetime.now().isoformat(),
    }
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2, default=str)


def build_kakao_message(pf, price_map, candidates, bought, sold, latest_date) -> str:
    lines = [f"📊 스톡봇 일일 리포트 ({latest_date:%Y-%m-%d})"]

    total_value = pf.total_value(price_map)
    lines.append(f"💰 총자산: {total_value:,.0f} / 현금: {pf.cash:,.0f}")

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


def run_daily(tickers=None):
    if tickers is None:
        tickers = WATCHLIST_KR + WATCHLIST_US

    print(f"[{datetime.now():%Y-%m-%d %H:%M}] 일일 스크리닝 시작")
    data = fetch_universe(tickers, period="2mo")
    if not data:
        print("데이터를 가져오지 못했습니다. 네트워크 상태를 확인하세요.")
        return

    latest_date = max(df.index.max() for df in data.values())
    candidates = screen_universe(data, as_of_date=latest_date)

    print(f"\n📌 조건 충족 후보 ({latest_date:%Y-%m-%d} 기준): {len(candidates)}개")
    if not candidates.empty:
        print(candidates.to_string(index=False))
    else:
        print("오늘은 조건을 만족하는 종목이 없습니다.")

    pf = load_portfolio()
    price_map = {t: float(df["Close"].iloc[-1]) for t, df in data.items()}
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

    pf.record_equity(latest_date, price_map)
    save_portfolio(pf)

    print(f"\n✅ 오늘 모의 매수 실행: {bought if bought else '없음'}")
    print(f"💰 현재 현금: {pf.cash:,.0f} / 총 평가자산: {pf.total_value(price_map):,.0f}")
    print(f"📦 보유 종목: {list(pf.positions.keys())}")
    print(f"\n상태 저장 완료 → {STATE_FILE}")

    if KAKAO_CONFIG.get("enabled"):
        message = build_kakao_message(pf, price_map, candidates, bought, sold, latest_date)
        try:
            from kakao_notify import send_kakao_message
            ok = send_kakao_message(message)
            print(f"📩 카카오톡 알림 발송: {'성공' if ok else '실패'}")
        except Exception as e:
            print(f"⚠ 카카오톡 알림 발송 중 오류: {e}")


if __name__ == "__main__":
    run_daily()
