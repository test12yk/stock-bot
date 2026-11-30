# -*- coding: utf-8 -*-
"""
KIS 모의투자 계좌를 봇 포트폴리오(portfolio_state.json)에 맞춘다.
daily_run.py는 장 마감 뒤(16:00)에 돌아서 그 자리에서 주문하면 '장종료'로 거절되므로,
다음 날 장중(평일 14:00, launchd)에 이 스크립트가 잔고 차이만큼 시장가 주문을 넣는다.
- 국내 종목만 대상 (미국 종목은 KIS 모의 미지원)
- 봇 포트폴리오의 주식 수는 소수점이라 정수 부분만 맞춘다
- 매도를 먼저 내서 매수 자금을 확보한다
- 주문을 냈거나 실패가 있으면 카톡으로 결과를 알린다
"""
import json
import time
from datetime import datetime

import kis_api
from config import display_name
from data_fetcher import is_korean_ticker

STATE_FILE = "portfolio_state.json"


def target_holdings(state: dict) -> dict:
    """{종목코드(6자리): (티커, 목표 주식 수)}"""
    targets = {}
    for ticker, pos in state.get("positions", {}).items():
        if is_korean_ticker(ticker):
            targets[kis_api._kr_code(ticker)] = (ticker, int(pos["shares"]))
    park = state.get("park_ticker")
    if park and state.get("park_shares"):
        targets[kis_api._kr_code(park)] = (park, int(state["park_shares"]))
    return targets


def main():
    print(f"[{datetime.now():%Y-%m-%d %H:%M}] KIS 모의계좌 맞추기 시작")
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        state = json.load(f)
    targets = target_holdings(state)
    held = kis_api.get_balance()["positions"]

    orders = []  # (code, ticker, diff)
    for code, info in held.items():
        if code not in targets:
            orders.append((code, code + ".KS", -info["qty"]))
    for code, (ticker, qty) in targets.items():
        diff = qty - held.get(code, {}).get("qty", 0)
        if diff:
            orders.append((code, ticker, diff))
    orders.sort(key=lambda o: o[2])  # 매도(음수) 먼저

    done, failed = [], []
    for code, ticker, diff in orders:
        try:
            if diff < 0:
                kis_api.sell_order(ticker, -diff)
            else:
                kis_api.buy_order(ticker, diff)
            done.append(f"{display_name(ticker)} {'매도' if diff < 0 else '매수'} {abs(diff)}주")
            time.sleep(0.5)  # 모의투자 API 초당 호출 제한 여유
        except Exception as e:
            failed.append(f"{display_name(ticker)} {abs(diff)}주: {e}")

    for line in done:
        print("  ✅ " + line)
    for line in failed:
        print("  ⚠ " + line)
    if not orders:
        print("  차이 없음")
        return

    time.sleep(2)
    bal = kis_api.get_balance()
    msg = ["🔗 스톡봇 모의계좌 맞추기"]
    msg += ["✅ " + x for x in done] + ["⚠ " + x for x in failed]
    msg.append(f"💰 모의계좌 현금 {bal['cash']:,.0f}원, 보유 {len(bal['positions'])}종목")
    try:
        from kakao_notify import send_kakao_message
        send_kakao_message("\n".join(msg))
    except Exception as e:
        print(f"⚠ 카카오톡 알림 발송 중 오류: {e}")


if __name__ == "__main__":
    main()
