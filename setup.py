# -*- coding: utf-8 -*-
"""
최초 설정 마법사. 카카오톡 '나에게 보내기' 알림(선택사항)을 대화형으로 설정합니다.
반드시 실제 터미널(대화형 입력이 되는 환경)에서 실행하세요.
    python3 setup.py

감시 종목(WATCHLIST_KR/US)이나 매매 조건은 config.py를 직접 열어서 수정하면 됩니다.
"""


def main():
    print("=" * 60)
    print("카카오톡 '나에게 보내기' 알림 설정 (건너뛰려면 그냥 엔터)")
    print("  - developers.kakao.com 에서 앱을 만들고 REST API 키를 발급받으세요.")
    print("=" * 60)
    kakao_key = input("카카오 REST API 키: ").strip()

    print()
    print("=" * 60)
    print("한국투자증권 Open API 모의투자 연동 설정 (건너뛰려면 그냥 엔터)")
    print("  - MTS 앱 'Open API 서비스 신청 > KIS Developers 서비스 신청'에서 발급")
    print("  - 반드시 '모의투자' 계좌로 신청한 앱키/계좌번호를 입력하세요.")
    print("=" * 60)
    kis_app_key = input("KIS APP Key (건너뛰려면 엔터): ").strip()
    kis_app_secret = ""
    kis_account_no = ""
    kis_account_prdt_cd = "01"
    if kis_app_key:
        kis_app_secret = input("KIS APP Secret: ").strip()
        kis_account_no = input("모의투자 계좌번호 8자리 (예: 12345678): ").strip()
        kis_account_prdt_cd = input("계좌 상품코드 (보통 01, 엔터 시 기본값 01): ").strip() or "01"

    with open("local_secrets.py", "w", encoding="utf-8") as f:
        f.write("# -*- coding: utf-8 -*-\n")
        if kakao_key:
            f.write(f'KAKAO_REST_API_KEY = "{kakao_key}"\n')
        else:
            f.write("KAKAO_REST_API_KEY = None  # 카카오 알림을 쓰지 않음\n")

        if kis_app_key:
            f.write(f'KIS_APP_KEY = "{kis_app_key}"\n')
            f.write(f'KIS_APP_SECRET = "{kis_app_secret}"\n')
            f.write(f'KIS_ACCOUNT_NO = "{kis_account_no}"\n')
            f.write(f'KIS_ACCOUNT_PRODUCT_CD = "{kis_account_prdt_cd}"\n')
        else:
            f.write("KIS_APP_KEY = None  # KIS 모의투자 연동을 쓰지 않음\n")
            f.write("KIS_APP_SECRET = None\n")
            f.write("KIS_ACCOUNT_NO = None\n")
            f.write("KIS_ACCOUNT_PRODUCT_CD = None\n")

    print()
    print("✅ local_secrets.py 생성 완료.")
    print("다음 단계:")
    if kakao_key:
        print("  1) python3 kakao_setup.py   (카카오 로그인 인증, 최초 1회)")
    print("  - python3 backtester.py    (전략 먼저 검증)")
    print("  - python3 daily_run.py     (매일 실행)")
    if kis_app_key:
        print("  - daily_run.py 실행 시 매수/매도가 발생하면 KIS 모의투자 계좌에도 실제 주문이 나갑니다.")
    print()
    print("감시 종목이나 매매 조건을 바꾸고 싶으면 config.py를 직접 수정하세요.")


if __name__ == "__main__":
    main()
