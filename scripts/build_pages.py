#!/usr/bin/env python3
"""핫딜24 검색용 페이지 만들기.

deals.json·prices.json을 읽어 네이버·구글 검색에 잡히는 정적 페이지를 만들어요.
  d/<번호>.html   딜 하나마다 한 페이지 (설명·관련 딜·가격 기록 표 포함)
  c/<이름>.html   카테고리별 모음 페이지 (검색 착지 페이지)
  sitemap.xml     메인·카테고리·개인정보처리방침·최근 진행 중 딜만 (검색엔진 제출용)
  index.html      메인 정적 블록(카테고리·최근 딜 링크)을 마커 사이에서 갱신

색인 정책: 진행 중이면서 등록 INDEX_DAYS(기본 7)일 이내인 딜 상세만 index + 사이트맵 포함.
종료됐거나 7일이 지난 상세는 noindex,follow + 사이트맵 제외 (페이지는 유지).
7일 일괄 종료 같은 자동 정리로 진행 중인 딜이 갑자기 비어도 페이지가 빈 채로 남지 않도록,
카테고리 페이지와 메인 정적 블록은 진행 중인 딜이 MIN_* 보다 적으면 최근 종료된 딜을 함께 보여줘요.
(딜 종료는 scripts/expire_deals.py처럼 최소 유지·실행 상한 가드를 두고 하는 게 안전해요.)

사용법: 저장소 루트에서  python3 scripts/build_pages.py
deals.json이 바뀔 때마다 깃허브 Actions(build-pages.yml)가 자동으로 실행해요.
"""
import json, os, hashlib, html, datetime, zoneinfo, shutil, re, collections
from urllib.parse import urlsplit, parse_qs

SITE = 'https://hotdeal24.kr'
KST = zoneinfo.ZoneInfo('Asia/Seoul')
# 카테고리 순서: 생활·살림·육아·반려를 앞에 두고 뷰티·패션을 이어서 보여줘요.
CATS = [('생활', 'life'), ('살림', 'salim'), ('육아', 'baby'), ('반려', 'pet'), ('뷰티', 'beauty'),
        ('패션', 'fashion'), ('디지털', 'digital'), ('가전', 'appliance'), ('식품', 'food'), ('건강', 'health'),
        ('여행', 'travel'), ('캠핑·스포츠', 'sports')]
SLUG = dict(CATS)
CAT_DESC = {
    '살림': '주방세제·쓰레기봉투·주방용품', '생활': '화장지·세제·욕실용품', '육아': '물티슈·기저귀·아기 내복',
    '뷰티': '샴푸·바디워시·수분크림·마스크팩', '패션': '패딩조끼·기모 레깅스·양말', '반려': '고양이 모래·강아지 사료·간식',
    '디지털': '이어폰·스마트워치·충전기', '가전': '전기요·히터·드라이기·밥솥', '식품': '생수·라면·과일·참치',
    '건강': '유산균·콜라겐·비타민', '여행': '입장권·여행용 파우치', '캠핑·스포츠': '발열조끼·등산양말·운동용품'}
# 카테고리 착지 페이지 소개 문단. 실제 상품군 기준으로 쓰고, 없는 정보는 넣지 않는다.
CAT_INTRO = {
    '살림': '주방세제, 쓰레기봉투, 수납용품처럼 집안에서 매일 쓰는 살림 상품의 할인 정보를 모았어요. 대용량·묶음 상품은 개당 단가를 함께 비교하면 실제로 싼지 판단하기 쉬워요.',
    '생활': '화장지, 세탁세제, 욕실용품처럼 떨어지기 전에 사두는 생활용품 핫딜을 모았어요. 자주 쓰는 소모품일수록 묶음 구성과 배송 조건까지 같이 확인하는 게 좋아요.',
    '육아': '물티슈, 기저귀, 아기 내복처럼 육아에 매일 필요한 상품의 특가를 모았어요. 사이즈와 개수가 상품마다 다르니 옵션과 수량을 먼저 확인하세요.',
    '뷰티': '샴푸, 바디워시, 수분크림, 마스크팩 등 뷰티 상품 할인 정보를 모았어요. 용량과 구성(본품·리필·증정품)에 따라 체감 가격이 달라지니 상세 구성을 확인하세요.',
    '패션': '패딩조끼, 기모 레깅스, 양말처럼 계절에 맞춰 입는 패션 상품 핫딜을 모았어요. 사이즈와 색상 옵션에 따라 가격이 달라질 수 있어요.',
    '반려': '고양이 모래, 강아지 사료와 간식, 반려동물 용품 특가를 모았어요. 사료와 모래는 중량당 가격을 비교하면 묶음 상품이 실제로 싼지 알 수 있어요.',
    '디지털': '이어폰, 스마트워치, 충전기 같은 디지털 기기 할인 정보를 모았어요. 모델명과 옵션을 정확히 확인해야 비슷한 제품과 헷갈리지 않아요.',
    '가전': '전기요, 히터, 드라이기, 밥솥처럼 집에서 쓰는 가전제품 핫딜을 모았어요. 소비전력과 크기, 설치 조건은 판매처 상세페이지에서 꼭 확인하세요.',
    '식품': '생수, 라면, 과일, 참치 같은 식품 특가를 모았어요. 중량과 개수가 상품마다 다르니 단위 가격을 비교하고, 신선식품은 배송 일정을 함께 확인하세요.',
    '건강': '유산균, 콜라겐, 비타민 등 건강식품 할인 정보를 모았어요. 섭취 기간과 1일 섭취량 기준으로 나눠 보면 실제 비용을 비교하기 쉬워요.',
    '여행': '입장권, 여행용 파우치, 차량·기내용 소품처럼 여행 준비에 쓰는 상품 핫딜을 모았어요. 사용 기간과 예약 조건이 있는 상품은 조건을 먼저 확인하세요.',
    '캠핑·스포츠': '발열조끼, 등산양말, 운동용품처럼 야외활동에 쓰는 상품 특가를 모았어요. 계절 상품은 사이즈와 방한·방수 사양을 함께 확인하는 게 좋아요.'}
INDEX_DAYS = int(os.environ.get('INDEX_DAYS', '7'))  # 등록 후 이 일수 이내 + 진행 중인 딜 상세만 색인·사이트맵 대상
# 7일 일괄 종료 같은 자동 정리로 진행 중인 딜이 갑자기 비어도 페이지가 빈 채로 남지 않게 하는 최소 개수.
MIN_LIVE_PER_CAT = 5   # 카테고리 페이지: 진행 중인 딜이 이보다 적으면 최근 종료된 딜도 함께 보여줌
MIN_RECENT_LINKS = 5   # 메인 정적 블록: 색인 대상 최근 딜이 이보다 적으면 최신 딜(종료 포함)로 채움

esc = lambda s: html.escape(str(s if s is not None else ''), quote=True)
won = lambda n: f'{int(n):,}원'
norm = lambda u: (u or '').strip().replace('http://', 'https://', 1).rstrip('/')
https_img = lambda u: (u or '').strip().replace('http://', 'https://', 1) if (u or '').strip().startswith(('http://', 'https://')) else ''
deal_id = lambda d: hashlib.sha1(norm(d.get('link')).encode()).hexdigest()[:10]

CSS = """:root{color-scheme:light dark;--bg:#f6f6f4;--card:#fff;--ink:#16181d;--mute:#6b6e76;--line:#e6e6e2;--red:#e5251c;--tint:#fff0ee}
@media (prefers-color-scheme:dark){:root{--bg:#111214;--card:#1b1c20;--ink:#f1f1ef;--mute:#9a9da5;--line:#2a2c31;--red:#ff5a4f;--tint:#2a1615}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 Pretendard,"Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif}
a{color:inherit}.top{background:var(--red);color:#fff}.top a{text-decoration:none;font-weight:900;font-size:20px}.top span{opacity:.85}
.wrap{max-width:760px;margin:0 auto;padding:0 16px}.top .wrap{display:flex;align-items:center;gap:12px;height:56px}
.crumb{font-size:13px;color:var(--mute);margin:16px 0 8px}.crumb a{text-decoration:none}
h1{font-size:22px;line-height:1.4;margin:6px 0 12px}h2{font-size:18px;margin:28px 0 10px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px}
.tb{position:relative;display:grid;place-items:center;border-radius:12px;overflow:hidden;background:var(--tint);color:var(--red);font-weight:900}
.tb img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.deal{display:grid;grid-template-columns:120px 1fr;gap:16px}.deal .tb{width:120px;height:120px}
.meta{font-size:13px;color:var(--mute)}.price{font-size:26px;font-weight:900;color:var(--red)}.orig{color:var(--mute);text-decoration:line-through;font-size:14px;margin-left:6px}
.badge{display:inline-block;background:var(--tint);color:var(--red);font-weight:800;font-size:13px;border-radius:8px;padding:2px 8px;margin:4px 4px 0 0}
.go{display:block;text-align:center;background:var(--red);color:#fff;text-decoration:none;font-weight:800;border-radius:12px;padding:14px;margin-top:16px}
.end{opacity:.6}.end .go{background:var(--mute)}
table{width:100%;border-collapse:collapse;font-size:14px}td,th{border-bottom:1px solid var(--line);padding:8px 4px;text-align:left}th{color:var(--mute);font-weight:600}
.list{display:grid;gap:10px}.item{display:grid;grid-template-columns:72px 1fr;gap:12px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:10px;text-decoration:none}
.item .tb{width:72px;height:72px;border-radius:10px}.item b{display:block;font-size:15px;line-height:1.45}.item .p{color:var(--red);font-weight:900}
.cats{display:flex;flex-wrap:wrap;gap:8px}.cats a{text-decoration:none;border:1px solid var(--line);background:var(--card);border-radius:999px;padding:6px 12px;font-size:14px}
.note{font-size:12px;color:var(--mute);margin:28px 0 40px}
.intro{margin:12px 0}.desc{margin:16px 0 0}.howto{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 16px;margin:16px 0;font-size:14px}
.howto ul{margin:6px 0;padding-left:18px}
@media (max-width:480px){.deal{grid-template-columns:1fr}.deal .tb{width:100%;height:auto;aspect-ratio:1}}"""


def page(title, desc, path, body, og_img='', ld=None, robots='index,follow'):
    canon = f'{SITE}/{path}'
    lds = f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>' if ld else ''
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="google-adsense-account" content="ca-pub-9415453869852267"><script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-9415453869852267" crossorigin="anonymous"></script>
<script async src="https://www.googletagmanager.com/gtag/js?id=G-D5FLYDZBJT"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}gtag('js',new Date());gtag('config','G-D5FLYDZBJT');</script>
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}"><link rel="canonical" href="{canon}">
<meta name="robots" content="{robots}"><meta property="og:type" content="website"><meta property="og:site_name" content="핫딜다모아24">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{canon}">
<meta property="og:image" content="{esc(og_img or SITE + '/icons/icon-512.png')}"><link rel="icon" type="image/png" href="/icons/favicon-32.png">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/static/pretendard.min.css"><style>{CSS}</style>{lds}</head>
<body><header class="top"><div class="wrap"><a href="/">핫딜다모아<span>24</span></a></div></header>
<main class="wrap">{body}
<p class="note">가격·재고·배송비는 판매처 사정으로 바뀔 수 있으니 구매 전 꼭 확인해주세요. 이 사이트의 구매 링크는 쿠팡 파트너스·애드픽 등 제휴 링크로, 구매 시 운영자가 수수료를 받을 수 있어요. 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다. <a href="/privacy.html">개인정보처리방침</a></p>
</main></body></html>
"""


def clean_title(value):
    # Remove generated, mutable price claims, retaining actual product options.
    def part(match):
        pieces = [p.strip() for p in match.group(1).split(', ')]
        pieces = [p for p in pieces if not re.search(r'핫딜24 기록 최저가|이전 최저\s*[\d,]+원', p)]
        return ' (' + ', '.join(pieces) + ')' if pieces else ''
    return re.sub(r'\s*\(([^()]*핫딜24 기록 최저가[^()]*)\)', part, str(value or '')).strip()


def offer_id(link):
    u = urlsplit(link or '')
    q = parse_qs(u.query)
    if u.hostname == 'link.coupang.com':
        ids = tuple(q.get(k, [''])[0] for k in ('pageKey', 'itemId', 'vendorItemId'))
        return ('coupang', *ids) if all(ids) else None
    return ('url', norm(link)) if link else None


def observations(d, by_link, today_date):
    entry = by_link.get(norm(d.get('link')))
    if not entry:
        return []
    link = d.get('link')
    key = offer_id(link)
    # The collector can keep l unchanged while changing the vendor in aff.
    # Legacy daily samples are product-level reference observations, not verified checkout quotes.
    if not key or (key[0] == 'coupang' and not entry.get('aff')) or (
            entry.get('aff') and offer_id(entry['aff']) != key):
        return []
    rows = {}
    for row in entry.get('h', []):
        if not isinstance(row, list) or len(row) != 2:
            continue
        day, amount = row
        try:
            if datetime.date.fromisoformat(day) <= today_date and isinstance(amount, int) and not isinstance(amount, bool) and amount > 0:
                rows[day] = amount
        except (ValueError, TypeError):
            continue
    return sorted(rows.items())


def display_deal(d, by_link, today_date):
    d = dict(d)
    d['title'] = clean_title(d.get('title'))
    d['_registered'] = int(d.get('price') or 0)
    value = str(d.get('created_at', ''))
    try:
        t = datetime.datetime.fromisoformat(value)
        d['_registered_day'] = (t.astimezone(KST) if t.tzinfo else t).date().isoformat()
    except ValueError:
        d['_registered_day'] = value[:10]
    d['_history'] = observations(d, by_link, today_date)
    d['_price_day'] = d['_registered_day']
    d['_price_label'] = '등록가'
    h = d['_history']
    # Prefer a newer reference observation for a matching link/offer, but never call it a current checkout price.
    if h and h[-1][0] >= d['_registered_day'] and not d.get('ended'):
        day, amount = h[-1]
        d['price'] = amount
        d['_price_day'] = day
        d['_price_label'] = '최근 기록가'
        # An old list price/coupon is not evidence for this observation.
        if amount != d['_registered'] or day != d['_registered_day']:
            d['orig'] = None
        if amount != d['_registered']:
            d['title'] = re.sub(r'\s*\(\s*1[^()]+?약\s*[\d,]+원(?:, )?([^()]*)\)', lambda m: ' (' + m.group(1) + ')' if m.group(1) else '', d['title'])
    return d


def price_caption(d):
    return f'{d["_price_label"]} · {d["_price_day"] or "날짜 미확인"}' if d.get('price') else '가격 확인'


def thumb(d, cls=''):
    img = https_img(d.get('img'))
    im = f'<img src="{esc(img)}" alt="{esc(d["title"])}" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' if img else ''
    return f'<span class="tb"><span>{esc(str(d.get("cat", ""))[:2])}</span>{im}</span>'


def cat_links(cur=None):
    return '<nav class="cats" aria-label="카테고리">' + ''.join(
        f'<a href="/c/{s}.html"{" aria-current=page" if c == cur else ""}>{esc(c)}</a>' for c, s in CATS) + '</nav>'


def history(d, by_link):
    return d.get('_history', [])


def item_link(k, d):
    return (f'<a class="item" href="/d/{k}.html">{thumb(d)}<span><b>{esc(d["title"])}</b>'
            f'<span class="p">{won(d["price"]) if d.get("price") else "가격 확인"}</span> '
            f'<span class="meta">· {esc(price_caption(d))} · {esc(d.get("mall", ""))}</span></span></a>')


def indexable(d, today_date):
    """진행 중 + 등록 INDEX_DAYS일 이내인 딜 상세만 색인 대상."""
    if d.get('ended'):
        return False
    try:
        created = datetime.date.fromisoformat(str(d.get('created_at', ''))[:10])
    except ValueError:
        return False
    return 0 <= (today_date - created).days <= INDEX_DAYS


def update_index_static(items, today_date):
    """메인 index.html의 정적 블록을 갱신한다. 자바스크립트 없이도
    카테고리 12개와 최근 딜 링크가 크롤러에게 보이게 하는 것이 목적."""
    recent = [(k, d) for k, d in items if indexable(d, today_date)][:20]
    if len(recent) < MIN_RECENT_LINKS:
        # 일괄 종료 등으로 색인 대상이 너무 적으면 최신 딜(종료 포함)로 채워요.
        have = {k for k, _ in recent}
        for k, d in items:
            if len(recent) >= min(MIN_RECENT_LINKS, len(items)):
                break
            if k not in have:
                recent.append((k, d))
                have.add(k)
    cat_nav = ''.join(f'<a href="c/{s}.html">{esc(c)} 핫딜</a>' for c, s in CATS)
    deal_li = ''.join(
        f'<li><a href="d/{k}.html">{esc(d["title"])}</a> '
        f'<span>{won(d["price"]) + " (" + esc(price_caption(d)) + ")" if d.get("price") else "가격 확인"} · {esc(d.get("mall", ""))} · '
        f'{esc(d["cat"])} · {esc(str(d.get("created_at", ""))[:10])} 등록'
        f'{" · 종료된 딜" if d.get("ended") else ""}</span></li>'
        for k, d in recent)
    block = (f'<!-- SEO-STATIC:START (scripts/build_pages.py가 자동 갱신, 직접 고치지 마세요) -->\n'
             f'<section class="wrap" aria-label="카테고리별 핫딜과 최근 등록 딜" '
             f'style="padding:8px 16px 20px;font-size:14px;line-height:1.7">'
             f'<h2 style="font-size:17px;margin:16px 0 8px">🏠 살림·생활·육아·반려 카테고리별 핫딜 모음</h2>'
             f'<nav aria-label="카테고리별 핫딜" style="display:flex;flex-wrap:wrap;gap:6px 12px">{cat_nav}</nav>'
             f'<h2 style="font-size:17px;margin:20px 0 8px">최근 등록된 핫딜</h2>'
             f'<ul style="margin:0;padding-left:18px">{deal_li}</ul></section>\n'
             f'<!-- SEO-STATIC:END -->')
    src = open('index.html', encoding='utf-8').read()
    if '<!-- SEO-STATIC:START' in src:
        new = re.sub(r'<!-- SEO-STATIC:START.*?<!-- SEO-STATIC:END -->', block, src, flags=re.S)
    elif '<footer' in src:
        new = src.replace('<footer', block + '\n<footer', 1)
    else:
        return False
    if new != src:
        open('index.html', 'w', encoding='utf-8').write(new)
    return True


def main():
    deals = json.load(open('deals.json', encoding='utf-8'))
    prices = json.load(open('prices.json', encoding='utf-8'))
    by_link = {norm(v.get('l')): v for v in prices.values() if v.get('l')}
    today_date = datetime.datetime.now(KST).date()
    today = today_date.isoformat()

    # 같은 링크가 여러 번 있으면 가장 최근 것만
    uniq = {}
    for d in deals:
        if not str(d.get('link', '')).startswith('https://') or d.get('cat') not in SLUG:
            continue
        k = deal_id(d)
        if k not in uniq or str(d.get('created_at', '')) >= str(uniq[k].get('created_at', '')):
            uniq[k] = d
    items = [(k, display_deal(d, by_link, today_date)) for k, d in
             sorted(uniq.items(), key=lambda kv: str(kv[1].get('created_at', '')), reverse=True)]

    for folder in ('d', 'c'):
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)

    urls = [(f'{SITE}/', today, '1.0')]
    urls.append((f'{SITE}/privacy.html', today, '0.3'))
    for k, d in items:
        price, orig = int(d.get('price') or 0), d.get('orig')
        h = history(d, by_link)
        badges = []
        if price and orig and orig > price:
            badges.append(f'{round((1 - price / orig) * 100)}% 할인')
        # Daily history has no per-sample seller/option/checkout evidence, so do not assert a record low.
        if 0 < price <= 10000:
            badges.append('💸 1만원 이하')
        ended = bool(d.get('ended'))
        cat, slug = d['cat'], SLUG[d['cat']]
        title = f'{d["title"]} 핫딜'.strip()
        desc = f'{d.get("mall", "")} · {cat} 핫딜.'
        if price:
            desc += f' {price_caption(d)} {won(price)}.'
        if h:
            desc += f' 참고 가격 기록 {len(h)}회.'
        desc += ' 가격 추이와 구매 링크를 확인하세요.'
        rows = ''.join(f'<tr><td>{esc(day)}</td><td>{won(p)}</td></tr>' for day, p in reversed(h[-30:]))
        hist = (f'<h2>핫딜24 참고 가격 기록</h2><p class="meta">과거 기록은 옵션·판매자·배송비·쿠폰 조건이 다를 수 있어요. 결제가는 판매처에서 확인하세요.</p><div class="card"><table><tr><th>날짜</th><th>기록 가격</th></tr>{rows}</table></div>'
                if rows else '')
        when = str(d.get('created_at', ''))[:10]
        # 데이터에 있는 필드만으로 2~3줄 설명을 만든다. 배송비·마감일·최저가 주장은 넣지 않는다.
        desc_lines = [f'{esc(d["title"])} 상품의 {esc(cat)} 핫딜 정보예요.']
        if price:
            desc_lines.append(f'{esc(price_caption(d))} {won(price)}으로 기록됐어요.')
        if d['_registered'] and (price != d['_registered'] or d['_price_day'] != d['_registered_day']):
            desc_lines.append(f'등록가 {won(d["_registered"])} ({esc(d["_registered_day"])}).')
        if price and orig and orig > price:
            desc_lines.append(f'등록 당시 정가 {won(orig)}에서 {round((1 - price / orig) * 100)}% 할인된 가격으로 기록됐어요.')
        if h:
            desc_lines.append(f'핫딜24에 상품 참고 가격 기록이 {len(h)}회 있어요.')
        desc_lines.append(f'{esc(when)}에 등록된 딜이며, 가격과 재고는 판매처 사정에 따라 바뀔 수 있으니 구매 전에 최종 가격을 확인하세요.'
                          if not ended else
                          f'{esc(when)}에 등록됐던 딜로 지금은 종료로 표시돼 있어요. 같은 상품이 다시 할인 중인지 판매처에서 확인하세요.')
        related = [(rk, rd) for rk, rd in items
                   if rk != k and rd['cat'] == cat and not rd.get('ended')][:5]
        rel = (f'<h2>같은 {esc(cat)} 카테고리 관련 딜</h2><div class="list">'
               + ''.join(item_link(rk, rd) for rk, rd in related) + '</div>') if related else ''
        body = f"""<p class="crumb"><a href="/">핫딜24</a> › <a href="/c/{slug}.html">{esc(cat)} 핫딜</a></p>
<article class="card{' end' if ended else ''}"><div class="deal">{thumb(d)}<div>
<p class="meta">{esc(d.get('mall', ''))} · {esc(cat)} · {esc(when)} 등록{' · 종료된 딜' if ended else ''}</p>
<h1>{esc(d['title'])}</h1>
<p><span class="meta">{esc(price_caption(d))}</span><br><span class="price">{won(price) if price else '가격은 링크에서 확인'}</span>{f'<span class="orig">{won(orig)}</span>' if orig and price and orig > price else ''}</p>
<p>{''.join(f'<span class="badge">{esc(b)}</span>' for b in badges)}</p></div></div>
<p class="desc">{' '.join(desc_lines)}</p>
<a class="go" href="{esc(d['link'])}" target="_blank" rel="nofollow sponsored noopener">{'종료된 딜 · 판매처에서 확인' if ended else '판매처에서 보기'}</a></article>
{hist}
{rel}
<p><a href="/c/{slug}.html">{esc(cat)} 핫딜 전체 보기 →</a> · <a href="/">핫딜다모아24 메인으로 →</a></p>
<h2>다른 카테고리 핫딜</h2>{cat_links(cat)}"""
        # 제휴 정보 페이지라 판매자용 Product 구조화 데이터를 쓰지 않는다.
        # offers·배송·반품 정보가 없어 Search Console 상품 정보 오류가 발생했다.
        ld = {'@context': 'https://schema.org', '@type': 'WebPage', 'name': title,
              'url': f'{SITE}/d/{k}.html', 'description': desc,
              **({'image': https_img(d.get('img'))} if https_img(d.get('img')) else {})}
        can_index = indexable(d, today_date)
        open(f'd/{k}.html', 'w', encoding='utf-8').write(
            page(f'{title} | 핫딜다모아24', desc, f'd/{k}.html', body, https_img(d.get('img')), ld,
                 robots='index,follow' if can_index else 'noindex,follow'))
        if can_index:
            urls.append((f'{SITE}/d/{k}.html', when or today, '0.8'))

    for cat, slug in CATS:
        live = [(k, d) for k, d in items if d['cat'] == cat and not d.get('ended')]
        ended_recent = [(k, d) for k, d in items if d['cat'] == cat and d.get('ended')][:10]
        li = ''.join(item_link(k, d) for k, d in live)
        prices_live = [int(d['price']) for _, d in live if d.get('price')]
        malls = [m for m, _ in collections.Counter(d.get('mall', '') for _, d in live if d.get('mall')).most_common(5)]
        latest = max((str(d.get('created_at', ''))[:10] for _, d in live), default='')
        facts = f'지금 진행 중인 {esc(cat)} 딜은 {len(live)}개예요.'
        if prices_live:
            facts += f' 표시된 기록가는 {won(min(prices_live))}부터 {won(max(prices_live))}까지예요.'
        if malls:
            facts += f' 주로 {esc(", ".join(malls))} 등에서 올라온 딜이에요.'
        if latest:
            facts += f' 가장 최근 딜은 {esc(latest)}에 등록됐어요.'
        ended_block = ''
        if len(live) < MIN_LIVE_PER_CAT and ended_recent:
            facts += f' 최근 종료된 딜 {len(ended_recent)}개도 아래에 함께 보여드려요.'
            ended_block = (f'<h2>최근 종료된 {esc(cat)} 딜</h2>'
                           f'<p class="intro">지금 진행 중인 딜이 적어 최근에 종료된 딜도 함께 보여드려요. 판매처에서 다시 할인 중인지 확인해 보세요.</p>'
                           f'<div class="list">{"".join(item_link(k, d) for k, d in ended_recent)}</div>')
        body = f"""<p class="crumb"><a href="/">핫딜다모아24 메인</a> › {esc(cat)} 핫딜</p>
<h1>{esc(cat)} 핫딜 · 가격 기록 모음</h1>
<p class="intro">{esc(CAT_INTRO[cat])}</p>
<p class="intro">{facts} 각 딜을 누르면 등록가·최근 기록가와 가격 기록, 판매처 링크를 확인할 수 있어요.</p>
<div class="howto"><b>{esc(cat)} 핫딜 보는 법</b><ul>
<li>기록 날짜와 가격을 함께 보세요. 오래된 딜은 가격이 바뀌었을 수 있어요.</li>
<li>정가가 함께 표시된 딜은 할인율이 계산돼 있어요. 옵션에 따라 최종 가격이 달라질 수 있어요.</li>
<li>구매 전 판매처에서 최종 가격과 배송 조건을 확인하세요.</li></ul></div>
<h2>다른 카테고리 핫딜</h2>{cat_links(cat)}
<h2>진행 중인 {esc(cat)} 핫딜</h2><div class="list">{li or '<p>지금 진행 중인 딜이 없어요.</p>'}</div>
{ended_block}
<p><a href="/">핫딜다모아24 메인에서 전체 핫딜 보기 →</a></p>"""
        ld = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': f'{cat} 핫딜 가격 기록 모음',
              'url': f'{SITE}/c/{slug}.html', 'description': CAT_INTRO[cat],
              'mainEntity': {'@type': 'ItemList', 'numberOfItems': len(live),
                             'itemListElement': [
                                 {'@type': 'ListItem', 'position': i + 1, 'name': d['title'],
                                  'url': f'{SITE}/d/{k}.html'} for i, (k, d) in enumerate(live[:20])]}}
        open(f'c/{slug}.html', 'w', encoding='utf-8').write(
            page(f'{cat} 핫딜 가격 기록 모음 ({CAT_DESC[cat]}) | 핫딜다모아24',
                 f'{cat} 핫딜 {len(live)}개 모음. {CAT_INTRO[cat]}',
                 f'c/{slug}.html', body, '', ld))
        urls.insert(1, (f'{SITE}/c/{slug}.html', today, '0.9'))

    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f'  <url><loc>{u}</loc><lastmod>{m}</lastmod><priority>{p}</priority></url>' for u, m, p in urls]
    sm.append('</urlset>')
    open('sitemap.xml', 'w', encoding='utf-8').write('\n'.join(sm) + '\n')
    ok = update_index_static(items, today_date)
    n_index = sum(1 for _, d in items if indexable(d, today_date))
    print(f'딜 페이지 {len(items)}개(색인 대상 {n_index}개, noindex {len(items) - n_index}개), '
          f'카테고리 페이지 {len(CATS)}개, sitemap {len(urls)}줄, 메인 정적 블록 {"갱신" if ok else "실패"}')


if __name__ == '__main__':
    main()
