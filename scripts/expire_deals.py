#!/usr/bin/env python3
"""7일 지난 딜을 안전하게 '종료(ended)' 처리하는 도구 (deals.json).

예전처럼 "7일 지난 딜 전부"를 한 번에 종료하면, 등록이 몰린 날(예: 12-18 등록 160건)의 딜이
7일 뒤 한꺼번에 사라져 사이트가 비어 보일 수 있어요. 이 도구는 아래 가드를 지켜요.

  - 등록한 지 --days(기본 7)일이 지난 진행 중 딜만 후보로 삼아요. (오래된 것부터)
  - 한 번 실행에 --max(기본 60)건까지만 종료해요. 나머지는 다음 실행으로 넘어가요.
  - 카테고리마다 최소 --min-per-cat(기본 6)건은 진행 중으로 남겨요.
    생활·살림·육아·반려는 --min-core-per-cat(기본 10)건을 남겨요.
  - 기본은 미리보기(dry-run)예요. 실제로 deals.json을 바꾸려면 --apply를 붙이세요.

사용법:
  python3 scripts/expire_deals.py                 # 미리보기
  python3 scripts/expire_deals.py --apply         # deals.json에 반영
  python3 scripts/expire_deals.py --days 10 --max 40 --apply
"""
import argparse, datetime, json, os, zoneinfo

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
P = os.path.join(ROOT, 'deals.json')
KST = zoneinfo.ZoneInfo('Asia/Seoul')
CORE = ('생활', '살림', '육아', '반려')


def parse_dt(s):
    try:
        t = datetime.datetime.fromisoformat(str(s))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=KST)


def plan(deals, now, days=7, max_end=60, min_per_cat=6, min_core_per_cat=10):
    """종료할 딜과 보류한 딜을 정해요. deals는 바꾸지 않아요."""
    cutoff = now - datetime.timedelta(days=days)
    live_by_cat, candidates = {}, []
    for i, d in enumerate(deals):
        if d.get('ended'):
            continue
        cat = d.get('cat') or ''
        live_by_cat[cat] = live_by_cat.get(cat, 0) + 1
        t = parse_dt(d.get('created_at'))
        if t is not None and t <= cutoff:
            candidates.append((t, i, d))
    candidates.sort(key=lambda x: (x[0], x[1]))
    end, guard, cap = [], [], []
    for t, i, d in candidates:
        if len(end) >= max_end:
            cap.append(d)
            continue
        cat = d.get('cat') or ''
        floor = min_core_per_cat if cat in CORE else min_per_cat
        if live_by_cat.get(cat, 0) <= floor:
            guard.append(d)
            continue
        live_by_cat[cat] -= 1
        end.append(d)
    return end, guard, cap, live_by_cat


def main():
    ap = argparse.ArgumentParser(description='7일 지난 딜을 가드를 지켜 종료 처리해요.')
    ap.add_argument('--days', type=float, default=7, help='이 일수보다 오래된 딜만 종료 후보 (기본 7)')
    ap.add_argument('--max', dest='max_end', type=int, default=60, help='한 번 실행에 종료할 최대 건수 (기본 60)')
    ap.add_argument('--min-per-cat', type=int, default=6, help='카테고리별 최소 유지 건수 (기본 6)')
    ap.add_argument('--min-core-per-cat', type=int, default=10, help='생활·살림·육아·반려 카테고리별 최소 유지 건수 (기본 10)')
    ap.add_argument('--apply', action='store_true', help='deals.json에 실제로 반영')
    a = ap.parse_args()
    deals = json.load(open(P, encoding='utf-8'))
    now = datetime.datetime.now(KST)
    end, guard, cap, remaining = plan(deals, now, a.days, a.max_end, a.min_per_cat, a.min_core_per_cat)
    live_before = sum(1 for d in deals if not d.get('ended'))
    print(f'기준 시각 {now.isoformat(timespec="seconds")} · {a.days:g}일 이전 등록 = 종료 후보')
    print(f'진행 중 {live_before}건 → 종료 {len(end)}건 / 최소 유지로 보류 {len(guard)}건 / 실행 상한({a.max_end}건)으로 다음 실행에 넘김 {len(cap)}건')
    for d in end[:30]:
        print(f'  종료  {str(d.get("created_at", ""))[:16]} · {d.get("cat", "")} · {(d.get("title") or "")[:40]}')
    if len(end) > 30:
        print(f'  ... 외 {len(end) - 30}건')
    if guard:
        cats = {}
        for d in guard:
            c = d.get('cat') or ''
            cats[c] = cats.get(c, 0) + 1
        print('  보류한 카테고리: ' + ', '.join(f'{c or "기타"} {n}건' for c, n in sorted(cats.items())))
    if not a.apply:
        print('미리보기예요. 반영하려면 --apply를 붙여 다시 실행하세요.')
        return
    if not end:
        print('바뀐 것이 없어요.')
        return
    for d in end:
        d['ended'] = True
    with open(P, 'w', encoding='utf-8') as f:
        json.dump(deals, f, ensure_ascii=False, indent=1)
        f.write('\n')
    print(f'deals.json에 {len(end)}건 종료 반영 완료 (진행 중 {live_before - len(end)}건)')


if __name__ == '__main__':
    main()
