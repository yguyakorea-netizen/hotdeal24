#!/usr/bin/env python3
"""쿠팡 파트너스 Open API로 골드박스·카테고리 베스트 가격을 가져와 prices.json에 기록해요.

깃허브 Actions(.github/workflows/coupang-prices.yml)가 매시간 실행해요.
키는 저장소 Secrets의 COUPANG_ACCESS_KEY / COUPANG_SECRET_KEY 에서만 읽어요(파일에 절대 적지 않기).
쿠팡은 호출이 많으면 계정을 정지할 수 있어서, 한 번 실행에 최대 4번만 호출해요(시간당 4회).
가격이 내려간 상품은 coupang_drops.json 에 따로 모아 둬요(매시간 딜 추천 작업이 참고).
"""
import hmac, hashlib, json, os, sys, time, datetime, urllib.request, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prices

AK, SK = os.environ.get('COUPANG_ACCESS_KEY', '').strip(), os.environ.get('COUPANG_SECRET_KEY', '').strip()
HOST = 'https://api-gateway.coupang.com'
BASE = '/v2/providers/affiliate_open_api/apis/openapi/v1/products'
SUB = 'hotdeal24'
# 카테고리 베스트: 매시간 3개씩 돌아가며 조회 (쿠팡 카테고리 번호 → 사이트 카테고리)
CATS = [(1014, '생활'), (1013, '살림'), (1011, '육아'), (1010, '뷰티'), (1012, '식품'), (1029, '반려'),
        (1016, '가전'), (1024, '건강'), (1017, '캠핑·스포츠'), (1001, '패션'), (1002, '패션'), (1015, '살림')]

def call(path, query):
    signed = time.strftime('%y%m%dT%H%M%SZ', time.gmtime())
    sig = hmac.new(SK.encode(), (signed + 'GET' + path + query).encode(), hashlib.sha256).hexdigest()
    auth = f'CEA algorithm=HmacSHA256, access-key={AK}, signed-date={signed}, signature={sig}'
    req = urllib.request.Request(HOST + path + ('?' + query if query else ''), headers={'Authorization': auth, 'Content-Type': 'application/json;charset=UTF-8'})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f'쿠팡 API 오류 {e.code}: {e.read()[:300]!r}')
    if str(body.get('rCode', '0')) != '0':
        raise SystemExit(f"쿠팡 API 거절: {body.get('rCode')} {body.get('rMessage')}")
    return body.get('data')

def items_of(data, cat):
    rows = data.get('productData', []) if isinstance(data, dict) else (data or [])
    out = []
    for r in rows:
        pid, price = r.get('productId'), r.get('productPrice')
        if not pid or not price:
            continue
        img = r.get('productImage') or ''
        out.append({'url': f'https://www.coupang.com/vp/products/{pid}', 'title': r.get('productName', ''), 'mall': '쿠팡',
                    'price': int(price), 'img': img.replace('http://', 'https://', 1) if img else None,
                    'aff': r.get('productUrl'), 'cat': cat, 'rocket': bool(r.get('isRocket'))})
    return out

def main():
    if not AK or not SK:
        raise SystemExit('COUPANG_ACCESS_KEY / COUPANG_SECRET_KEY 가 설정되지 않았어요(저장소 Settings → Secrets → Actions).')
    hour = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).hour
    got = []
    if hour % 6 == 0 or os.environ.get('FORCE_GOLDBOX'):          # 골드박스는 하루 1번 갱신이라 6시간마다
        got += items_of(call(BASE + '/goldbox', f'subId={SUB}'), '')
        time.sleep(2)
    for i in range(3):
        cid, cat = CATS[(hour * 3 + i) % len(CATS)]
        got += items_of(call(f'{BASE}/bestcategories/{cid}', f'limit=50&subId={SUB}'), cat)
        time.sleep(2)
    d = prices.load()
    drops = []
    for it in got:                                              # 기록 전에 이전 가격과 비교
        r = prices.check(d, it['url'], it['price'])
        if r.get('판정', '').startswith(('최저가', '지난번')):
            drops.append({**it, '판정': r['판정'], '이전최저': r.get('최저'), '지난번': r.get('지난번'), '확인': prices.today})
    n = prices.record(d, [{k: v for k, v in it.items() if k != 'rocket'} for it in got])
    prices.save(d)
    path = os.path.join(os.path.dirname(prices.P), 'coupang_drops.json')
    try:
        old = json.load(open(path, encoding='utf-8'))
    except FileNotFoundError:
        old = []
    keep = {x['url']: x for x in old if x.get('확인', '') >= (datetime.date.fromisoformat(prices.today) - datetime.timedelta(days=2)).isoformat()}
    for x in drops:
        keep[x['url']] = x
    json.dump(sorted(keep.values(), key=lambda x: x['확인'], reverse=True), open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(f'쿠팡 상품 {n}개 가격 기록, 가격 내려간 상품 {len(drops)}개')

if __name__ == '__main__':
    main()
