# stock-bot

전일 대비 **상승률**과 **거래량 급증**을 동시에 만족하는 종목을 매일 찾아내고, 가상의 자금으로 **모의투자(paper trading)** 하는 파이썬 프로그램입니다. 실제 증권사 주문은 나가지 않습니다 — 조건 충족 여부와 손익만 시뮬레이션합니다.

## 주요 기능

- **모멘텀 스크리닝**: 상승률·거래량 급증 조건 + 2단계(전조→확정) 신호 확인 구조로 룩어헤드 편향 방지
- **리스크 관리형 모의매매 엔진**: 손절선 우선 체결, 트레일링 스톱, 재진입 쿨다운, 수수료 반영
- **백테스터**: 과거 데이터로 전략 성과(승률·수익률) 검증, 코스피200/S&P500 벤치마크와 비교
- **카카오톡 알림 (선택사항)**: 매수/매도가 발생하면 카카오톡 "나에게 보내기"로 알려줌

## 설치

```bash
pip install yfinance pandas numpy requests
```

## 시작하기

```bash
python3 setup.py          # 카카오 알림 설정 (선택, 건너뛰어도 됨)
python3 backtester.py     # 전략 먼저 검증
python3 daily_run.py      # 매일 실행 (또는 cron 등록)
```

카카오톡 알림을 쓰려면 `setup.py` 실행 전에 [developers.kakao.com](https://developers.kakao.com)에서 앱을 만들고 REST API 키를 준비하세요. 자세한 절차는 아래 "카카오톡 알림 설정" 참고.

## 파일 구성

| 파일 | 역할 |
|---|---|
| `setup.py` | 최초 설정 마법사 (카카오 알림, 선택사항) |
| `config.py` | 매수 조건(상승률/거래량 배수), 리스크 관리(익절/손절/보유일), 대상 종목 리스트 |
| `data_fetcher.py` | yfinance로 한국(.KS/.KQ)/미국 종목 시세 조회 |
| `screener.py` | 조건에 맞는 종목 필터링 |
| `portfolio.py` | 모의 매수/매도, 익절·손절·기간만료 자동 청산, 손익 계산 |
| `backtester.py` | 과거 데이터로 전략을 재생하여 성과 확인 |
| `daily_run.py` | 매일 실행 → 오늘 후보 탐색 + 모의 매매 + 상태 저장 + 카톡 알림 |
| `kakao_notify.py` / `kakao_setup.py` | 카카오톡 "나에게 보내기" OAuth 연동 |
| `news_fetcher.py` | 매매 발생 종목의 관련 뉴스 헤드라인 조회 (구글 뉴스 RSS) |

## 사용법

### 1. 백테스트로 전략 먼저 검증
```bash
python3 backtester.py
```
과거 데이터로 시뮬레이션하고, 수익률/승률/거래내역을 출력합니다. `config.py`의 숫자를 바꿔가며 조건을 튜닝해 보세요.

### 2. 매일 실행 (모의투자 지속)
```bash
python3 daily_run.py
```
- 오늘 조건을 만족한 종목을 출력하고 모의로 매수합니다.
- 보유 종목은 손절/트레일링 스톱/최대 보유일 조건에 따라 자동 청산됩니다.
- 실행할 때마다 `portfolio_state.json`에 잔고/보유종목/거래내역이 저장되어 다음 실행 때 이어집니다.
- 매일 자동 실행하려면 cron(리눅스/맥) 또는 작업 스케줄러(윈도우)에 등록하세요.

```
0 16 * * 1-5 cd /path/to/stock-bot && python3 daily_run.py >> daily_log.txt 2>&1
```

## 카카오톡 알림 설정

1. [developers.kakao.com](https://developers.kakao.com)에서 앱 생성
2. [카카오 로그인] 활성화 → [동의항목]에서 "카카오톡 메시지 전송(talk_message)" 설정
3. [Redirect URI]에 `https://localhost:3000` 등록 (다른 값을 쓰려면 `config.py`의 `redirect_uri`도 맞춰서 수정)
4. `python3 setup.py` 실행 → REST API 키 입력
5. `python3 kakao_setup.py` 실행 → 안내되는 URL을 브라우저에서 열어 로그인/동의 → 리다이렉트된 URL을 붙여넣기

## 조건 커스터마이징 (`config.py`)

- `min_price_change_pct`: 전일 대비 최소 상승률
- `min_volume_ratio`: 최근 N일 평균 거래량 대비 오늘 거래량 배수
- `take_profit_pct` / `stop_loss_pct` / 트레일링 스톱 설정: 익절/손절 기준
- `max_hold_days`: 최대 보유일 (미도달 종목은 강제 청산)
- `WATCHLIST_KR` / `WATCHLIST_US`: 감시 대상 종목 (야후 파이낸스 티커 형식, 한국은 `.KS`/`.KQ` 필수)

## 중요한 주의사항

1. **실전 매매 아님**: 이 프로그램은 모의투자만 수행합니다. 실제 증권사 API와 연동하려면 별도의 주문 실행 모듈이 필요하며, 실거래 연동은 소액/모의계좌로 충분히 검증 후 신중하게 진행하시길 권합니다.
2. **데이터 지연/오차**: yfinance는 무료 데이터 소스라 실시간성이 완벽하지 않을 수 있습니다.
3. **전략의 한계**: 단순 모멘텀 추종 전략은 급등 후 급락(단기 과열)에 취약할 수 있습니다. 백테스트 결과는 과거 데이터 기준이며 미래 수익을 보장하지 않습니다. 실제 투자 판단과 최종 책임은 투자자 본인에게 있습니다.
4. 이 코드는 참고/학습용 프레임워크이며 금융 자문이 아닙니다.
5. `local_secrets.py`, `kakao_token.json`, `portfolio_state.json`은 `.gitignore`에 포함되어 있습니다. 이 저장소를 fork/clone해서 쓰실 때는 절대 git에 커밋하지 마세요.
