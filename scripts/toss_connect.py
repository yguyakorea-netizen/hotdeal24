"""출발지 IP를 등록한 서버에서 python3 scripts/toss_connect.py 실행."""
import getpass
import os
import sys
import warnings
from urllib.error import HTTPError, URLError
import toss

def main():
    warnings.simplefilter('error', getpass.GetPassWarning)
    for key in ('TOSS_ACCESS_KEY','TOSS_SECRET_KEY','TOSS_PUBLISHER_ID'):
        if not os.getenv(key):
            if not sys.stdin.isatty():
                raise SystemExit('서버 터미널 또는 서버의 비밀 환경변수가 필요합니다.')
            value = getpass.getpass(key+' (화면에 표시되지 않음): ').strip()
            if not value:
                raise SystemExit('입력값이 비어 있습니다.')
            os.environ[key] = value
    step = '인증 및 출발지 IP 확인'
    try:
        if toss.run('health').get('status') != 'ok':
            raise SystemExit('연결 상태 확인 실패')
        print('토스 연결 성공')
        step = '인기상품 조회'
        products = toss.run('best')
        print('조회 성공, 가격이 있는 판매 가능 상품',len(products),'건')
    except HTTPError as exc:
        raise SystemExit(f'{step} 실패 (HTTP {exc.code})')
    except (URLError, OSError, ValueError, KeyError, TypeError):
        raise SystemExit(step+' 실패. 네트워크 및 응답 형식을 확인하세요.')

if __name__ == '__main__':
    main()
