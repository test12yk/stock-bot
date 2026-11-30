# -*- coding: utf-8 -*-
"""
국내 감시 종목(유니버스)을 '코스피 시가총액 상위 N개'로 갱신해 universe_kr.py에 저장.

- 우선주/스팩/리츠 제외, 보통주만
- 코스닥은 넣지 않음: 백테스트(2년)에서 코스닥 중소형주를 넣으면 손절이 급증해
  수익률이 크게 나빠졌음 (코스피 상위100+미국30: +30.4% vs 코스피200+코스닥150+미국30: -61.6%)
- 시총 순위는 계속 바뀌므로 한 달에 한 번 정도 다시 실행하면 됨

사용법: python3 update_universe.py [N]   (기본 N=100)
"""
import sys
from datetime import datetime

import FinanceDataReader as fdr

TOP_N = int(sys.argv[1]) if len(sys.argv) > 1 else 100
OUT_FILE = "universe_kr.py"


def main():
    df = fdr.StockListing("KRX")
    df = df[(df.Market == "KOSPI") & df.Code.str.match(r"^\d{5}0$") & ~df.Name.str.contains("스팩|리츠")]
    top = df.nlargest(TOP_N, "Marcap")

    lines = [
        "# -*- coding: utf-8 -*-",
        f"# update_universe.py가 자동 생성 ({datetime.now():%Y-%m-%d}, 코스피 시총 상위 {TOP_N}). 직접 수정하지 마세요.",
        "UNIVERSE_KR = [",
    ]
    lines += [f'    "{c}.KS",  # {n}' for c, n in zip(top.Code, top.Name)]
    lines += ["]", "", "UNIVERSE_KR_NAMES = {"]
    lines += [f'    "{c}.KS": "{n}",' for c, n in zip(top.Code, top.Name)]
    lines += ["}", ""]
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"{OUT_FILE} 저장 완료: {len(top)}종목 (1위 {top.Name.iloc[0]} ~ {TOP_N}위 {top.Name.iloc[-1]})")


if __name__ == "__main__":
    main()
