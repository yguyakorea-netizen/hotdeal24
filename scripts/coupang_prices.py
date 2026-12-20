#!/usr/bin/env python3
"""쿠팡 파트너스 Open API로 골드박스·카테고리 베스트 가격을 가져와 prices.json에 기록해요.

깃허브 Actions(.github/workflows/coupang-prices.yml)가 매시간 실행해요.
키는 저장소 Secrets의 COUPANG_ACCESS_KEY / COUPANG_SECRET_KEY 에서만 읽어요(파일에 절대 적지 않기).
쿠팡은 호출이 많으면 계정을 정지할 수 있어서, 한 번 실행에 최대 4번만 호출해요(골드박스 1회 + 카테고리 3회).
가격이 내려간 상품은 coupang_drops.json 에 따로 모아 둬요(매시간 딜 추천 작업이 참고).

예약 실행이 지연돼도 빠지지 않게:
- 깃허브 Actions 예약 실행은 몇 분~몇 시간 늦게 시작될 수 있어요. 예전에는 '지금 몇 시인지(hour % 6 == 0)'로
  골드박스 호출 여부를 정하고 카테고리도 시각 순서로 돌려서, 실행이 시간 경계를 넘기면 골드박스를 거른 채
  지나가기 쉬웠어요(2026-12-12 이후 8일간 골드박스가 갱신되지 않음).
- 이제 coupang_state.json에 마지막 골드박스 조회 시각(goldbox_at)과 다음에 조회할 카테고리 위치(cat_cursor)를
  저장해 두고 판단해요. 골드박스는 마지막 조회에서 GOLDBOX_EVERY_HOURS(6시간) 이상 지났을 때만, 카테고리는
  저장된 위치부터 3개씩 차례로 조회해요. 실행이 늦거나 몇 번 거르더라도 빠지는 상품이 없어요.
"""
import hmac, hashlib, json, os, sys, time, datetime, zoneinfo, urllib.request, urllib.parse, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prices

AK, SK = os.environ.get('COUPANG_ACCESS_KEY', '').strip(), os.environ.get('COUPANG_SECRET_KEY', '').strip()
HOST = 'https://api-gateway.coupang.com'
BASE = '/v2/providers/affiliate_open_api/apis/openapi/v1/products'
SUB = 'hotdeal24'
KST = zoneinfo.ZoneInfo('Asia/Seoul')
STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'coupang_state.json')
GOLDBOX_EVERY_HOURS = 6                                        # 골드박스는 6시간마다(하루 4번) 갱신
# 카테고리 베스트: 한 번 실행에 3개씩, 저장된 위치(cat_cursor)부터 차례로 조회
# 생활·살림·육아·반려를 앞에 둬요 (쿠팡 카테고리 번호 → 사이트 카테고리)
CATS = [(1014, '생활'), (1013, '살림'), (1011, '육아'), (1029, '반려'), (1010, '뷰티'), (1001, '패션'),
        (1002, '패션'), (1015, '살림'), (1012, '식품'), (1016, '가전'), (1024, '건강'), (1017, '캠핑·스포츠')]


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


def load_state():
    try:
        s = json.load(open(STATE, encoding='utf-8'))
        return s if isinstance(s, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def save_state(s):
    with open(STATE, 'w', encoding='utf-8') as f:
        json.dump(s, f, ensure_ascii=False, indent=1)
        f.write('\n')


def last_goldbox_day(d):
    """state 파일이 없을 때를 대비해 prices.json에 기록된 마지막 골드박스 날짜(KST)를 찾아요.
    골드박스 상품은 카테고리(cat) 없이 제휴링크(aff)만 있어요."""
    days = [e['h'][-1][0] for e in d.values() if e.get('aff') and not e.get('cat') and e.get('h')]
    return max(days) if days else ''


def goldbox_due(state, d, now):
    if os.environ.get('FORCE_GOLDBOX'):
        return True
    last = state.get('goldbox_at', '')
    if last:
        try:
            t = datetime.datetime.fromisoformat(last)
            if t.tzinfo is None:
                t = t.replace(tzinfo=KST)
            return (now - t).total_seconds() >= GOLDBOX_EVERY_HOURS * 3600
        except ValueError:
            pass
    # state 파일이 없거나 값이 이상하면 prices.json 기록으로 판단 (오늘 이미 기록했으면 건너뜀)
    return last_goldbox_day(d) != now.date().isoformat()


def main():
    if not AK or not SK:
        raise SystemExit('COUPANG_ACCESS_KEY / COUPANG_SECRET_KEY 가 설정되지 않았어요(저장소 Settings → Secrets → Actions).')
    now = datetime.datetime.now(KST)
    d = prices.load()
    state = load_state()
    calls = 0
    got = []
    goldbox_called = False
    if goldbox_due(state, d, now):                              # 골드박스는 6시간마다 (시각이 아니라 지난 조회 시각 기준)
        got += items_of(call(BASE + '/goldbox', f'subId={SUB}'), '')
        calls += 1
        goldbox_called = True
        time.sleep(2)
    try:
        cursor = int(state.get('cat_cursor', 0)) % len(CATS)
    except (TypeError, ValueError):
        cursor = 0
    for i in range(3):
        cid, cat = CATS[(cursor + i) % len(CATS)]
        got += items_of(call(f'{BASE}/bestcategories/{cid}', f'limit=50&subId={SUB}'), cat)
        calls += 1
        time.sleep(2)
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
        if not isinstance(old, list):
            old = []
    except (FileNotFoundError, ValueError):
        old = []
    keep = {x['url']: x for x in old if x.get('확인', '') >= (datetime.date.fromisoformat(prices.today) - datetime.timedelta(days=2)).isoformat()}
    for x in drops:
        keep[x['url']] = x
    json.dump(sorted(keep.values(), key=lambda x: x['확인'], reverse=True), open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    state['cat_cursor'] = (cursor + 3) % len(CATS)
    if goldbox_called:
        state['goldbox_at'] = now.isoformat(timespec='seconds')
    save_state(state)
    print(f'쿠팡 상품 {n}개 가격 기록(호출 {calls}회{" + 골드박스" if goldbox_called else ""}), '
          f'가격 내려간 상품 {len(drops)}개, 다음 카테고리 위치 {state["cat_cursor"]}')


if __name__ == '__main__':
    main()
