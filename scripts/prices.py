#!/usr/bin/env python3
"""핫딜24 가격 기록 도구 (prices.json 관리).

prices.json 형식: {"원본 상품 URL": {"t": 상품명, "m": 쇼핑몰, "l": 수익링크 또는 null, "h": [["YYYY-MM-DD", 가격], ...]}}
하루에 한 기록만 남기고, 같은 날 다시 보면 더 낮은 가격으로 덮어써요.

사용법
  python3 scripts/prices.py add < items.json        # 검색 결과 기록. items.json = [{"url","title","mall","price"}, ...]
  python3 scripts/prices.py link URL 수익링크         # 사이트에 올린 상품의 수익링크 연결
  python3 scripts/prices.py check URL 가격            # 이전 기록과 비교 (지난번 가격·최저가·하락폭 출력)
"""
import json, sys, os, datetime, zoneinfo

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'prices.json')
today = datetime.datetime.now(zoneinfo.ZoneInfo('Asia/Seoul')).date().isoformat()
norm = lambda u: (u or '').strip().replace('http://', 'https://', 1).rstrip('/')

def load():
    try:
        return json.load(open(P, encoding='utf-8'))
    except FileNotFoundError:
        return {}

def save(d):
    with open(P, 'w', encoding='utf-8') as f:
        f.write('{\n' + ',\n'.join(json.dumps(k, ensure_ascii=False) + ':' + json.dumps(v, ensure_ascii=False) for k, v in sorted(d.items())) + '\n}\n')

def record(d, items):
    """items: [{"url","title","mall","price", 선택: "img","aff","cat"}] → 기록한 개수"""
    n = 0
    for it in items:
        u, p = norm(it.get('url')), it.get('price')
        if not u or not isinstance(p, (int, float)) or p <= 0:
            continue
        e = d.setdefault(u, {'t': it.get('title', ''), 'm': it.get('mall', ''), 'l': None, 'h': []})
        e['t'] = (it.get('title') or e['t'])[:120]; e['m'] = it.get('mall') or e['m']
        for k in ('img', 'aff', 'cat'):
            if it.get(k):
                e[k] = it[k]
        if e['h'] and e['h'][-1][0] == today:
            e['h'][-1][1] = min(e['h'][-1][1], int(p))
        else:
            e['h'].append([today, int(p)])
        e['h'] = e['h'][-60:]
        n += 1
    return n

def check(d, url, price):
    e = d.get(norm(url))
    old = [p for day, p in (e or {}).get('h', []) if day < today]
    if not old:
        return {'기록': 0, '판정': '첫 기록'}
    last, low = old[-1], min(old)
    r = {'기록': len(old), '지난번': last, '최저': low}
    if price < low:
        r['판정'] = f'최저가 갱신 (이전 최저 {low:,}원 → {price:,}원)'
    elif price < last:
        r['판정'] = f'지난번보다 {last - price:,}원 내림'
    else:
        r['판정'] = '내리지 않음'
    return r

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    d = load()
    if cmd == 'add':
        n = record(d, json.load(sys.stdin))
        save(d); print(f'{n}개 가격 기록')
    elif cmd == 'link':
        e = d.get(norm(sys.argv[2]))
        if not e:
            sys.exit('기록에 없는 URL이에요. 먼저 add로 기록하세요.')
        e['l'] = sys.argv[3]; save(d); print('연결 완료')
    elif cmd == 'check':
        print(json.dumps(check(d, sys.argv[2], int(float(sys.argv[3]))), ensure_ascii=False))
    else:
        print(__doc__)
