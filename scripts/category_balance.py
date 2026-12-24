#!/usr/bin/env python3
"""hotdeal24 12개 카테고리 균형 보충 도우미.

매시간 딜을 추가하는 작업이 "이번에는 어느 카테고리부터 채울지" 정할 때 쓰는 계산기예요.
deals.json만 읽어서(쓰기·네트워크 없음) 다음에 채울 카테고리 순서를 알려줘요.

규칙
  1. 진행 중(ended가 아닌) 딜이 가장 적은 카테고리 먼저
  2. 개수가 같으면 그 카테고리에 딜이 마지막으로 들어온 시각이 가장 오래된(오래 굶은) 카테고리 먼저
  3. 그래도 같으면 사이트 카테고리 순서(생활·살림·육아·반려·뷰티·패션·디지털·가전·식품·건강·여행·캠핑·스포츠)

사용법 (저장소 루트에서)
  python3 scripts/category_balance.py              # 현황 + 다음 5개 추천
  python3 scripts/category_balance.py --n 3        # 추천 개수 바꾸기
  python3 scripts/category_balance.py --json       # 기계가 읽기 좋은 JSON
  python3 scripts/category_balance.py --selftest   # 규칙 자체 점검

다른 스크립트에서
  from category_balance import pick_categories
  cats = pick_categories(deals, 5)   # ['여행', '건강', ...]
"""
import argparse
import datetime
import json
import os
import sys

# 사이트 카테고리 순서 (scripts/build_pages.py의 CATS와 같아야 해요)
CATS = ['생활', '살림', '육아', '반려', '뷰티', '패션',
        '디지털', '가전', '식품', '건강', '여행', '캠핑·스포츠']
CAT_INDEX = {c: i for i, c in enumerate(CATS)}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DEALS = os.path.join(ROOT, 'deals.json')
_EPOCH = datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)


def _parse_time(value):
    """ISO 시각 문자열을 timezone 있는 datetime으로. 못 읽으면 가장 오래된 시각으로."""
    if not value:
        return _EPOCH
    try:
        t = datetime.datetime.fromisoformat(str(value))
    except ValueError:
        return _EPOCH
    if t.tzinfo is None:
        t = t.replace(tzinfo=datetime.timezone.utc)
    return t


def active_counts(deals):
    """12개 공식 카테고리별 진행 중(ended 아님) 딜 수."""
    counts = {c: 0 for c in CATS}
    for d in deals:
        if not isinstance(d, dict) or d.get('ended'):
            continue
        c = d.get('cat')
        if c in counts:
            counts[c] += 1
    return counts


def last_added(deals):
    """카테고리별로 딜이 마지막으로 들어온 시각 (종료된 딜도 '들어온 기록'으로 쳐요)."""
    last = {c: _EPOCH for c in CATS}
    for d in deals:
        if not isinstance(d, dict):
            continue
        c = d.get('cat')
        if c in last:
            t = _parse_time(d.get('created_at'))
            if t > last[c]:
                last[c] = t
    return last


def pick_categories(deals, n=5):
    """다음에 채울 카테고리 n개를 우선순위대로 돌려줘요 (최소 개수 → 오래 굶은 순 → 사이트 순)."""
    counts = active_counts(deals)
    last = last_added(deals)
    ranked = sorted(CATS, key=lambda c: (counts[c], last[c], CAT_INDEX[c]))
    return ranked[:max(0, n)]


def summarize(deals, n=5):
    counts = active_counts(deals)
    last = last_added(deals)
    return {
        'active_total': sum(counts.values()),
        'counts': counts,
        'last_added': {c: (last[c].isoformat() if last[c] > _EPOCH else None) for c in CATS},
        'next': pick_categories(deals, n),
    }


def _deal(cat, created_at, ended=False):
    return {'title': 't', 'mall': 'm', 'cat': cat, 'created_at': created_at, 'ended': ended}


def _selftest():
    base = '2026-12-20T00:00:00+09:00'
    # 1) 개수가 같으면 마지막 등록이 가장 오래된 카테고리부터
    deals = []
    for i, c in enumerate(CATS):
        for k in range(3):
            deals.append(_deal(c, base))                      # 진행 중 3개씩
        # 마지막 등록 시각: CATS 순서대로 점점 최신 → 가장 오래된 쪽이 CATS 앞쪽
        deals.append(_deal(c, f'2026-12-24T{i:02d}:00:00+09:00', ended=True))
    assert pick_categories(deals, 5) == CATS[:5], pick_categories(deals, 5)

    # 2) 개수가 적은 카테고리는 최근에 등록됐어도 먼저
    deals2 = [d for d in deals if not (d.get('cat') == '여행' and not d.get('ended'))]
    # 진행 중이 2개(다른 곳은 3개)인 '여행'에 가장 최신 기록을 넣어도 첫 번째여야 해요
    deals2.append(_deal('여행', '2026-12-25T00:00:00+09:00', ended=True))
    got = pick_categories(deals2, 5)
    assert got[0] == '여행' and got[1:] == CATS[:4], got

    # 3) 종료된 딜은 개수에 안 들어가지만 '마지막 등록'은 갱신
    deals3 = deals + [_deal('생활', '2026-12-25T00:00:00+09:00', ended=True)]
    # 생활의 진행 중 개수는 그대로 3이지만 마지막 등록이 가장 최신이 되어 맨 뒤로 밀려요
    got3 = pick_categories(deals3, 5)
    assert '생활' not in got3, got3

    # 4) 새로 들어온 적 없는 카테고리(created_at 없음)는 가장 오래된 것으로 취급
    deals4 = [d for d in deals if d.get('cat') != '건강']
    got4 = pick_categories(deals4, 1)
    assert got4 == ['건강'], got4                              # 진행 중 0개 → 맨 앞

    # 5) n이 12보다 커도 12개까지만, n=0이면 빈 목록
    assert len(pick_categories(deals, 99)) == 12
    assert pick_categories(deals, 0) == []

    # 6) 공식 12개 밖의 cat(기타 등)은 개수에서 무시
    deals5 = deals + [_deal('기타', base), _deal(None, base)]
    assert active_counts(deals5) == active_counts(deals)

    print('category_balance.py selftest OK')


def main(argv=None):
    ap = argparse.ArgumentParser(description='hotdeal24 카테고리 균형 보충 계산기')
    ap.add_argument('--n', type=int, default=5, help='추천할 카테고리 개수 (기본 5)')
    ap.add_argument('--path', default=DEFAULT_DEALS, help='deals.json 경로')
    ap.add_argument('--json', action='store_true', help='JSON으로 출력')
    ap.add_argument('--selftest', action='store_true', help='규칙 자체 점검만 하고 끝내기')
    args = ap.parse_args(argv)

    if args.selftest:
        _selftest()
        return 0

    with open(args.path, encoding='utf-8') as f:
        deals = json.load(f)
    if not isinstance(deals, list):
        raise SystemExit('deals.json 형식이 배열이 아니에요')

    info = summarize(deals, args.n)
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=1))
        return 0

    print(f"진행 중 딜 {info['active_total']}개 · 다음에 채울 카테고리 {len(info['next'])}개: {' → '.join(info['next'])}")
    print()
    print('카테고리            진행  마지막 등록')
    order = sorted(CATS, key=lambda c: (info['counts'][c], info['last_added'][c] or '', CAT_INDEX[c]))
    for c in order:
        mark = '  ← 다음' if c in info['next'] else ''
        when = info['last_added'][c]
        when = when[:16].replace('T', ' ') if when else '기록 없음'
        print(f'{c:<12}{info["counts"][c]:>5}  {when}{mark}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
