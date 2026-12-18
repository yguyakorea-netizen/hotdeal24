"""토스 쉐어링크 상품 가격·링크 조회. 환경변수 TOSS_ACCESS_KEY, TOSS_SECRET_KEY, TOSS_PUBLISHER_ID 필요.
사용: python3 scripts/toss_fetch.py 상품번호1 상품번호2 ...  -> toss_deals.json 저장"""
import json, sys
import toss

items = [int(x) for x in sys.argv[1:]]
# 인기상품에서 가격 정보 확보 시도
prices = {}
try:
    for p in toss.run('best'):
        prices[p['item']] = p
except Exception as e:
    print('best 조회 실패', e)
out = []
for item in items:
    link = toss.run('issue', item)
    info = prices.get(item, {})
    out.append(dict(item=item, link=link.get('link'), title=info.get('title'),
                    price=info.get('price'), url=info.get('url')))
    print(out[-1])
json.dump(out, open('toss_deals.json', 'w'), ensure_ascii=False, indent=1)
