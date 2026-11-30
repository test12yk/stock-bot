# -*- coding: utf-8 -*-
"""
전략/리스크 파라미터 설정 파일
필요에 맞게 숫자만 조정하면 됩니다.
"""

# ── 스크리닝(매수 후보 탐색) 조건 ─────────────────────────────
SCREEN_CONFIG = {
    # 전일 대비 상승률(%) 최소 기준
    "min_price_change_pct": 8.0,

    # 거래량 급증 배수: 오늘 거래량 / 최근 N일 평균 거래량
    "min_volume_ratio": 2.5,
    "volume_avg_window": 20,       # 평균 거래량 계산 기간(일)

    # 너무 튄 종목(작전주 위험) 배제용 상한선. None이면 상한 없음
    "max_price_change_pct": 30.0,

    # 유동성 필터: 최근 평균 거래대금(원화/달러) 최소 기준
    "min_avg_trading_value": 1_000_000_000,  # 10억 (KRW 기준, US는 대략치로 사용)

    # 너무 싼 동전주 배제 (KR: 원, US: 달러)
    "min_price_kr": 1000,
    "min_price_us": 3.0,

    # 신호 확인 지연: '전조(약한 신호) → 확정(본신호)' 2단계 구조.
    # 확정일(당일)은 위 min_price_change_pct/min_volume_ratio를 그대로 써야 하고,
    # 그 직전 하루는 아래의 더 낮은 '전조' 기준만 넘으면 됨.
    # confirmation_days=1이면 전조 체크 없이 당일 신호만으로 매수(기존 방식).
    "confirmation_days": 2,
    "precursor_price_change_pct": 3.0,   # 전조일 최소 상승률 (확정 기준보다 낮게)
    "precursor_volume_ratio": 1.3,       # 전조일 최소 거래량 배수 (확정 기준보다 낮게)
}

# ── 모의투자 포트폴리오 / 리스크 관리 ─────────────────────────
PORTFOLIO_CONFIG = {
    "initial_cash": 10_000_000,     # 모의투자 시작 자금 (원화 기준. US 종목은 환산 없이 같은 계좌로 단순화)
    "max_positions": 5,             # 동시 보유 최대 종목 수
    "position_size_pct": 0.2,       # 종목당 투입 비중 (총자산의 20%)

    # 트레일링 스톱 사용 시에는 이 값이 무시되고 아래 트레일링 설정이 대신 적용됨
    "take_profit_pct": 12.0,
    "stop_loss_pct": -12.0,
    "max_hold_days": 7,

    # ── 트레일링 스톱 (추세가 강할 때 상승분을 더 먹기 위한 설정) ──
    # True면 고정 익절(take_profit_pct) 대신 트레일링 스톱을 사용한다.
    "use_trailing_stop": True,
    # 수익률이 이 값 이상 되어야 트레일링이 "활성화"됨 (그전까지는 손절선만 보호)
    "trailing_activation_pct": 10.0,
    # 활성화된 뒤, 그동안 찍은 최고가 대비 이 비율만큼 하락하면 매도
    "trailing_stop_pct": 6.0,
    # 트레일링이 활성화된 뒤에는 max_hold_days를 무시하고 추세를 더 타되,
    # 무한정 묶이지 않도록 이 값(영업일)을 절대 상한선으로 둔다.
    "trailing_max_hold_days": 30,

    "commission_pct": 0.015,        # 매매 수수료(%) - 매수/매도 각각 적용 (모의)

    # 매도 후 같은 종목 재매수 금지 기간(영업일). 0이면 쿨다운 없음.
    "reentry_cooldown_days": 5,
}

# ── 노는 현금 ETF 대기 ─────────────────────────────────────
# 신호가 없을 때 현금을 그냥 두지 않고 ETF에 넣어 두었다가, 매수 신호가 나오면 필요한 만큼 팔아서 쓴다.
# 백테스트(2024-12~2026-11, 비용 편도 0.15%): 현금 대기 +27.0%/낙폭 -23% → 고배당주 100% +62.9%/낙폭 -36%
# (experiments/exp_park_options.py)
PARK_CONFIG = {
    "enabled": True,
    "ticker": "161510.KS",   # PLUS 고배당주
    "frac": 1.0,             # 노는 돈(현금+ETF) 중 ETF로 둘 비율
}

# ── 대상 종목 유니버스 (원하는 종목으로 자유롭게 수정) ─────────
WATCHLIST_KR = [
    "005930.KS",  # 삼성전자
    "000660.KS",  # SK하이닉스
    "035420.KS",  # NAVER
    "035720.KS",  # 카카오
    "051910.KS",  # LG화학
    "006400.KS",  # 삼성SDI
    "068270.KS",  # 셀트리온
    "005380.KS",  # 현대차
    "207940.KS",  # 삼성바이오로직스
    "323410.KS",  # 카카오뱅크
    "005490.KS",  # POSCO홀딩스
    "000270.KS",  # 기아
    "066570.KS",  # LG전자
    "012330.KS",  # 현대모비스
    "096770.KS",  # SK이노베이션
    "105560.KS",  # KB금융
    "055550.KS",  # 신한지주
    "086790.KS",  # 하나금융지주
    "028260.KS",  # 삼성물산
    "373220.KS",  # LG에너지솔루션
    "034730.KS",  # SK
    "009830.KS",  # 한화솔루션
    "009150.KS",  # 삼성전기
    "034220.KS",  # LG디스플레이
    "090430.KS",  # 아모레퍼시픽
    "097950.KS",  # CJ제일제당
    "015760.KS",  # 한국전력
    "000810.KS",  # 삼성화재
    "259960.KS",  # 크래프톤
    "036570.KS",  # 엔씨소프트
    "326030.KS",  # SK바이오팜
    "086520.KQ",  # 에코프로
    "247540.KS",  # 에코프로비엠
    "003670.KS",  # 포스코퓨처엠
    "078930.KS",  # GS
    "086280.KS",  # 현대글로비스
    "003490.KS",  # 대한항공
    "352820.KS",  # 하이브
    "277810.KQ",  # 레인보우로보틱스
    "108860.KQ",  # 셀바스AI
    "263750.KQ",  # 펄어비스
    "005290.KQ",  # 동진쎄미켐
    "141080.KQ",  # 리가켐바이오
    "112040.KQ",  # 위메이드
    "196170.KQ",  # 알테오젠
    "240810.KQ",  # 원익IPS
]

# 국내 유니버스는 update_universe.py가 만든 universe_kr.py(코스피 시총 상위 100)를 우선 사용.
# 파일이 없으면 위의 수동 목록을 그대로 쓴다.
try:
    from universe_kr import UNIVERSE_KR, UNIVERSE_KR_NAMES
    WATCHLIST_KR = UNIVERSE_KR
except ImportError:
    UNIVERSE_KR_NAMES = {}

WATCHLIST_US = [
    "AAPL", "MSFT", "NVDA", "TSLA", "AMZN",
    "GOOGL", "META", "AMD", "NFLX", "AVGO",
    "JPM", "V", "MA", "JNJ", "PG",
    "KO", "PEP", "WMT", "HD", "DIS",
    "ADBE", "CRM", "INTC", "QCOM", "TXN",
    "ORCL", "IBM", "PYPL", "COST", "MCD",
]

# 단순 보유(buy & hold) 비교용 벤치마크 (코스피200 ETF, S&P500 ETF)
BENCHMARK_TICKERS = ["069500.KS", "SPY"]

# ── 티커 → 종목명 매핑 (카톡 알림 표시 / 뉴스 검색어용) ─────────
TICKER_NAMES = {
    "005930.KS": "삼성전자", "000660.KS": "SK하이닉스", "035420.KS": "NAVER",
    "035720.KS": "카카오", "051910.KS": "LG화학", "006400.KS": "삼성SDI",
    "068270.KS": "셀트리온", "005380.KS": "현대차", "207940.KS": "삼성바이오로직스",
    "323410.KS": "카카오뱅크", "005490.KS": "POSCO홀딩스", "000270.KS": "기아",
    "066570.KS": "LG전자", "012330.KS": "현대모비스", "096770.KS": "SK이노베이션",
    "105560.KS": "KB금융", "055550.KS": "신한지주", "086790.KS": "하나금융지주",
    "028260.KS": "삼성물산", "373220.KS": "LG에너지솔루션", "034730.KS": "SK",
    "009830.KS": "한화솔루션", "009150.KS": "삼성전기", "034220.KS": "LG디스플레이",
    "090430.KS": "아모레퍼시픽", "097950.KS": "CJ제일제당", "015760.KS": "한국전력",
    "000810.KS": "삼성화재", "259960.KS": "크래프톤", "036570.KS": "엔씨소프트",
    "326030.KS": "SK바이오팜", "086520.KQ": "에코프로", "247540.KS": "에코프로비엠",
    "003670.KS": "포스코퓨처엠", "078930.KS": "GS", "086280.KS": "현대글로비스",
    "003490.KS": "대한항공", "352820.KS": "하이브", "161510.KS": "PLUS 고배당주",
    "277810.KQ": "레인보우로보틱스", "108860.KQ": "셀바스AI", "263750.KQ": "펄어비스",
    "005290.KQ": "동진쎄미켐", "141080.KQ": "리가켐바이오", "112040.KQ": "위메이드",
    "196170.KQ": "알테오젠", "240810.KQ": "원익IPS",
}
TICKER_NAMES.update(UNIVERSE_KR_NAMES)


def display_name(ticker: str) -> str:
    """카톡 알림/뉴스 검색어에 쓸 종목 표시명 (한국은 한글명, 미국은 티커 그대로)."""
    return TICKER_NAMES.get(ticker, ticker)


# ── 카카오톡 '나에게 보내기' 알림 설정 (선택사항) ────────────────
# 매수/매도가 발생하면 카톡으로 알려줍니다. 원치 않으면 enabled를 False로 두세요.
# 설정 방법은 README의 "카카오톡 알림 설정" 참고 (setup.py 실행).
try:
    from local_secrets import KAKAO_REST_API_KEY
except ImportError:
    KAKAO_REST_API_KEY = None

KAKAO_CONFIG = {
    "enabled": bool(KAKAO_REST_API_KEY),        # local_secrets.py가 없으면 자동으로 꺼짐
    "rest_api_key": KAKAO_REST_API_KEY,
    "redirect_uri": "https://localhost:3000",   # 카카오 로그인 설정에 등록한 Redirect URI와 동일해야 함
    "news_per_ticker": 2,                       # 보유 종목당 첨부할 뉴스 헤드라인 개수
}


# ── 한국투자증권 Open API 모의투자 연동 (선택사항) ────────────────
# 설정하면 daily_run.py가 내부 시뮬레이션 매수/매도 시 실제 KIS 모의투자 계좌에도
# 동일한 주문을 넣습니다 (국내주식만 해당, 미국주식은 미지원).
# 설정 방법은 README 참고 (setup.py 실행).
try:
    from local_secrets import KIS_APP_KEY, KIS_APP_SECRET, KIS_ACCOUNT_NO, KIS_ACCOUNT_PRODUCT_CD
except ImportError:
    KIS_APP_KEY = KIS_APP_SECRET = KIS_ACCOUNT_NO = KIS_ACCOUNT_PRODUCT_CD = None

KIS_CONFIG = {
    "enabled": bool(KIS_APP_KEY and KIS_APP_SECRET and KIS_ACCOUNT_NO),
    "app_key": KIS_APP_KEY,
    "app_secret": KIS_APP_SECRET,
    "account_no": KIS_ACCOUNT_NO,
    "account_product_cd": KIS_ACCOUNT_PRODUCT_CD or "01",
}
