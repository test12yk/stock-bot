# -*- coding: utf-8 -*-
"""
한국투자증권 Open API - 모의투자(paper trading) 연동 클라이언트.
국내주식(KS/KQ) 매수/매도/잔고조회만 지원합니다. 해외주식은 미지원.

사용 전 준비:
  1. python3 setup.py 실행해서 KIS 앱키/시크릿/계좌번호를 local_secrets.py에 저장
  2. 반드시 "모의투자" 앱키/계좌인지 다시 한번 확인하세요.
     실전투자 앱키를 잘못 넣으면 실제 계좌로 주문이 나갈 수 있습니다.

주의: 이 모듈은 KIS 공식 문서 기준으로 작성했지만, API 스펙이 바뀌었을 수 있습니다.
      처음 사용할 때는 소량(1주)으로 먼저 테스트해보세요.
"""
import time

import requests

from config import KIS_CONFIG

BASE_URL = "https://openapivts.koreainvestment.com:29443"  # 모의투자 전용 도메인 (실전투자와 다름)

_token_cache = {"access_token": None, "expires_at": 0}


class KisApiError(RuntimeError):
    pass


def _require_config():
    if not KIS_CONFIG.get("enabled"):
        raise KisApiError(
            "KIS API 설정이 없습니다. python3 setup.py를 실행해서 앱키/계좌번호를 등록하세요."
        )


def _get_token() -> str:
    """접근토큰 발급. 하루(24h) 유효하므로 캐싱하고, 만료 5분 전에만 재발급."""
    _require_config()
    if _token_cache["access_token"] and time.time() < _token_cache["expires_at"] - 300:
        return _token_cache["access_token"]

    resp = requests.post(
        f"{BASE_URL}/oauth2/tokenP",
        json={
            "grant_type": "client_credentials",
            "appkey": KIS_CONFIG["app_key"],
            "appsecret": KIS_CONFIG["app_secret"],
        },
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    _token_cache["access_token"] = data["access_token"]
    _token_cache["expires_at"] = time.time() + int(data.get("expires_in", 86400))
    return _token_cache["access_token"]


def _headers(tr_id: str) -> dict:
    return {
        "Content-Type": "application/json; charset=utf-8",
        "authorization": f"Bearer {_get_token()}",
        "appkey": KIS_CONFIG["app_key"],
        "appsecret": KIS_CONFIG["app_secret"],
        "tr_id": tr_id,
        "custtype": "P",
    }


def _kr_code(ticker: str) -> str:
    """yfinance 티커('005930.KS')를 KIS 종목코드('005930')로 변환."""
    return ticker.split(".")[0]


def get_balance() -> dict:
    """모의투자 계좌 잔고 조회.
    반환: {"cash": 예수금, "positions": {종목코드: {"qty", "avg_price", "eval_amt"}}}
    """
    _require_config()
    params = {
        "CANO": KIS_CONFIG["account_no"],
        "ACNT_PRDT_CD": KIS_CONFIG["account_product_cd"],
        "AFHR_FLPR_YN": "N",
        "OFL_YN": "",
        "INQR_DVSN": "02",
        "UNPR_DVSN": "01",
        "FUND_STTL_ICLD_YN": "N",
        "FNCG_AMT_AUTO_RDPT_YN": "N",
        "PRCS_DVSN": "01",
        "CTX_AREA_FK100": "",
        "CTX_AREA_NK100": "",
    }
    resp = requests.get(
        f"{BASE_URL}/uapi/domestic-stock/v1/trading/inquire-balance",
        headers=_headers("VTTC8434R"),
        params=params,
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("rt_cd") != "0":
        raise KisApiError(f"잔고조회 실패: {data.get('msg1')}")

    positions = {}
    for row in data.get("output1", []):
        qty = int(row.get("hldg_qty", 0))
        if qty > 0:
            positions[row["pdno"]] = {
                "qty": qty,
                "avg_price": float(row.get("pchs_avg_pric", 0)),
                "eval_amt": float(row.get("evlu_amt", 0)),
            }

    cash = 0.0
    if data.get("output2"):
        cash = float(data["output2"][0].get("dnca_tot_amt", 0))

    return {"cash": cash, "positions": positions}


def buy_order(ticker: str, qty: int) -> dict:
    """시장가 매수 주문. ticker는 yfinance 형식('005930.KS'), qty는 정수(주식 수)."""
    return _order(ticker, qty, tr_id="VTTC0802U")


def sell_order(ticker: str, qty: int) -> dict:
    """시장가 매도 주문. ticker는 yfinance 형식('005930.KS'), qty는 정수(주식 수)."""
    return _order(ticker, qty, tr_id="VTTC0801U")


def _order(ticker: str, qty: int, tr_id: str) -> dict:
    _require_config()
    if qty <= 0:
        raise ValueError("주문 수량은 1주 이상이어야 합니다.")

    body = {
        "CANO": KIS_CONFIG["account_no"],
        "ACNT_PRDT_CD": KIS_CONFIG["account_product_cd"],
        "PDNO": _kr_code(ticker),
        "ORD_DVSN": "01",   # 시장가
        "ORD_QTY": str(qty),
        "ORD_UNPR": "0",    # 시장가 주문은 0
    }
    resp = requests.post(
        f"{BASE_URL}/uapi/domestic-stock/v1/trading/order-cash",
        headers=_headers(tr_id),
        json=body,
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("rt_cd") != "0":
        raise KisApiError(f"주문 실패({ticker}, {qty}주): {data.get('msg1')}")
    return data
