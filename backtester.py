# -*- coding: utf-8 -*-
"""
과거 데이터를 날짜순으로 재생하며 전략을 시뮬레이션하는 백테스터.
"""
import json
import pandas as pd
from data_fetcher import fetch_universe
from screener import screen_universe
from portfolio import PaperPortfolio
from config import WATCHLIST_KR, WATCHLIST_US, BENCHMARK_TICKERS

BACKTEST_REFERENCE_FILE = "backtest_reference.json"


def run_backtest(tickers=None, period="6mo", initial_cash=None, verbose=True):
    if tickers is None:
        tickers = WATCHLIST_KR + WATCHLIST_US

    if verbose:
        print(f"데이터 수집 중... ({len(tickers)}개 종목, period={period})")
    data = fetch_universe(tickers, period=period)
    if not data:
        raise RuntimeError("수집된 데이터가 없습니다. 네트워크 연결 및 티커를 확인하세요.")

    # 전체 종목의 거래일을 합집합으로 모아서 날짜순 시뮬레이션
    all_dates = sorted(set().union(*[df.index for df in data.values()]))
    portfolio = PaperPortfolio(initial_cash=initial_cash)

    for date in all_dates:
        # 오늘자 OHLC 맵 구성 (보유 종목 평가/청산용 - 저가/고가까지 포함해야 갭하락 손절을 놓치지 않음)
        ohlc_map = {}
        price_map = {}
        for t, df in data.items():
            if date in df.index:
                row = df.loc[date]
                ohlc_map[t] = {
                    "low": float(row["Low"]),
                    "high": float(row["High"]),
                    "close": float(row["Close"]),
                }
                price_map[t] = float(row["Close"])

        # 1) 보유 종목 청산 조건 체크 (익절/손절/기간만료)
        portfolio.check_exit_conditions(date, ohlc_map)

        # 2) 신규 매수 후보 스크리닝
        candidates = screen_universe(data, as_of_date=date)
        for _, row in candidates.iterrows():
            # 슬롯(max_positions)/중복보유 체크는 portfolio.buy() 내부에서 처리됨
            portfolio.buy(row["ticker"], date, row["close"])

        # 3) 자산가치 기록
        portfolio.record_equity(date, price_map)

    return portfolio, data


def compute_buy_and_hold(benchmark_tickers=None, period="2y") -> dict:
    """
    벤치마크(코스피200/S&P500 등)를 그냥 매수 후 보유했을 때의 수익률(%).
    첫날 시세가 데이터 오류로 튀는 경우를 대비해, 시작가는 초반 5거래일의
    중앙값(median)을 사용한다 (단일 이상치에 흔들리지 않도록).
    """
    if benchmark_tickers is None:
        benchmark_tickers = BENCHMARK_TICKERS
    data = fetch_universe(benchmark_tickers, period=period)
    results = {}
    for t, df in data.items():
        if len(df) < 5:
            continue
        start = float(df["Close"].iloc[:5].median())
        end = float(df["Close"].iloc[-1])
        results[t] = {
            "return_pct": (end - start) / start * 100,
            "start_date": df.index[0].date(),
            "end_date": df.index[-1].date(),
            "start_price": round(start, 2),
            "end_price": round(end, 2),
        }
    return results


def print_backtest_report(portfolio: PaperPortfolio, benchmark_returns: dict = None):
    summary = portfolio.summary()
    equity_df = pd.DataFrame(portfolio.equity_curve)

    print("\n" + "=" * 50)
    print("📊 백테스트 결과 요약")
    print("=" * 50)
    if not equity_df.empty:
        start_val = equity_df["total_value"].iloc[0]
        end_val = equity_df["total_value"].iloc[-1]
        ret_pct = (end_val - start_val) / start_val * 100
        print(f"시작 자산: {start_val:,.0f}")
        print(f"최종 자산: {end_val:,.0f}")
        print(f"총 수익률: {ret_pct:+.2f}%")
    print(f"총 청산 거래 수: {summary['total_trades']}")
    print(f"승률: {summary['win_rate_pct']}%")
    print(f"현재 보유중: {summary['open_positions']}")
    print("=" * 50)

    if benchmark_returns:
        print("\n📈 단순 보유(Buy & Hold) 비교 (같은 기간)")
        strategy_ret = None
        if not equity_df.empty:
            strategy_ret = (equity_df["total_value"].iloc[-1] - equity_df["total_value"].iloc[0]) \
                / equity_df["total_value"].iloc[0] * 100
        if strategy_ret is not None:
            print(f"  이 전략              : {strategy_ret:+.2f}%")
        for t, info in benchmark_returns.items():
            print(f"  {t:>10} (그냥 보유만) : {info['return_pct']:+.2f}%  "
                  f"[{info['start_date']} {info['start_price']:,.0f} → "
                  f"{info['end_date']} {info['end_price']:,.0f}]")
            if abs(info["return_pct"]) > 100:
                print(f"    ⚠ 지수/ETF치고 변동폭이 비정상적으로 큽니다. "
                      f"위 시작/종료 가격을 직접 확인해보세요 (데이터 오류 가능성).")

    if portfolio.trade_log:
        print("\n최근 거래 내역:")
        log_df = pd.DataFrame(portfolio.trade_log)
        print(log_df.tail(10).to_string(index=False))


def save_reference(portfolio: PaperPortfolio, period: str):
    """
    백테스트 결과를 backtest_reference.json으로 저장.
    live_tracker.py가 실제 라이브 실행 성과와 이 값을 비교하는 데 사용한다.
    """
    summary = portfolio.summary()
    equity_df = pd.DataFrame(portfolio.equity_curve)
    return_pct = None
    if not equity_df.empty:
        return_pct = (equity_df["total_value"].iloc[-1] - equity_df["total_value"].iloc[0]) \
            / equity_df["total_value"].iloc[0] * 100

    ref = {
        "period": period,
        "total_trades": summary["total_trades"],
        "win_rate_pct": summary["win_rate_pct"],
        "return_pct": round(return_pct, 2) if return_pct is not None else None,
        "generated_at": pd.Timestamp.now().isoformat(),
    }
    with open(BACKTEST_REFERENCE_FILE, "w", encoding="utf-8") as f:
        json.dump(ref, f, ensure_ascii=False, indent=2)
    return ref


if __name__ == "__main__":
    period = "2y"
    pf, data = run_backtest(period=period)
    bench = compute_buy_and_hold(period=period)
    print_backtest_report(pf, bench)
    ref = save_reference(pf, period)
    print(f"\n📁 기준값 저장 완료 → {BACKTEST_REFERENCE_FILE} (live_tracker.py에서 비교용으로 사용)")
