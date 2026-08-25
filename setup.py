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
    key = input("카카오 REST API 키: ").strip()

    with open("local_secrets.py", "w", encoding="utf-8") as f:
        f.write("# -*- coding: utf-8 -*-\n")
        if key:
            f.write(f'KAKAO_REST_API_KEY = "{key}"\n')
        else:
            f.write("KAKAO_REST_API_KEY = None  # 카카오 알림을 쓰지 않음\n")

    print()
    if key:
        print("✅ local_secrets.py 생성 완료.")
        print("다음 단계:")
        print("  1) python3 kakao_setup.py   (카카오 로그인 인증, 최초 1회)")
        print("  2) python3 backtester.py    (전략 먼저 검증)")
        print("  3) python3 daily_run.py     (매일 실행)")
    else:
        print("⚠ 카카오 API 키를 입력하지 않았습니다. 알림 없이 콘솔 출력만 사용됩니다.")
        print("다음 단계:")
        print("  1) python3 backtester.py    (전략 먼저 검증)")
        print("  2) python3 daily_run.py     (매일 실행)")
    print()
    print("감시 종목이나 매매 조건을 바꾸고 싶으면 config.py를 직접 수정하세요.")


if __name__ == "__main__":
    main()
