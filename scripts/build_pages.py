#!/usr/bin/env python3
"""핫딜24 검색용 페이지 만들기.

deals.json·prices.json을 읽어 네이버·구글 검색에 잡히는 정적 페이지를 만들어요.
  d/<번호>.html   딜 하나마다 한 페이지 (가격 기록 표 포함)
  c/<이름>.html   카테고리별 모음 페이지
  sitemap.xml     위 페이지 목록 (검색엔진 제출용)

사용법: 저장소 루트에서  python3 scripts/build_pages.py
deals.json이 바뀔 때마다 깃허브 Actions(build-pages.yml)가 자동으로 실행해요.
"""
import json, os, hashlib, html, datetime, zoneinfo, shutil

SITE = 'https://hotdeal24.kr'
KST = zoneinfo.ZoneInfo('Asia/Seoul')
CATS = [('살림', 'salim'), ('생활', 'life'), ('육아', 'baby'), ('뷰티', 'beauty'), ('패션', 'fashion'),
        ('반려', 'pet'), ('디지털', 'digital'), ('가전', 'appliance'), ('식품', 'food'), ('건강', 'health'),
        ('여행', 'travel'), ('캠핑·스포츠', 'sports')]
SLUG = dict(CATS)
CAT_DESC = {
    '살림': '주방세제·쓰레기봉투·주방용품', '생활': '화장지·세제·욕실용품', '육아': '물티슈·기저귀·아기 내복',
    '뷰티': '샴푸·바디워시·수분크림·마스크팩', '패션': '패딩조끼·기모 레깅스·양말', '반려': '고양이 모래·강아지 사료·간식',
    '디지털': '이어폰·스마트워치·충전기', '가전': '전기요·히터·드라이기·밥솥', '식품': '생수·라면·과일·참치',
    '건강': '유산균·콜라겐·비타민', '여행': '입장권·여행용 파우치', '캠핑·스포츠': '발열조끼·등산양말·운동용품'}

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
@media (max-width:480px){.deal{grid-template-columns:1fr}.deal .tb{width:100%;height:auto;aspect-ratio:1}}"""


def page(title, desc, path, body, og_img='', ld=None):
    canon = f'{SITE}/{path}'
    lds = f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>' if ld else ''
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}"><link rel="canonical" href="{canon}">
<meta name="robots" content="index,follow"><meta property="og:type" content="website"><meta property="og:site_name" content="핫딜다모아24">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{canon}">
<meta property="og:image" content="{esc(og_img or SITE + '/icons/og-xmas.png')}"><link rel="icon" type="image/png" href="/icons/favicon-32.png">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/static/pretendard.min.css"><style>{CSS}</style>{lds}</head>
<body><header class="top"><div class="wrap"><a href="/">핫딜다모아<span>24</span></a></div></header>
<main class="wrap">{body}
<p class="note">가격·재고·배송비는 판매처 사정으로 바뀔 수 있으니 구매 전 꼭 확인해주세요. 이 사이트의 구매 링크는 쿠팡 파트너스·애드픽 등 제휴 링크로, 구매 시 운영자가 수수료를 받을 수 있어요. 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다. <a href="/privacy.html">개인정보처리방침</a></p>
</main></body></html>
"""


def thumb(d, cls=''):
    img = https_img(d.get('img'))
    im = f'<img src="{esc(img)}" alt="{esc(d["title"])}" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' if img else ''
    return f'<span class="tb"><span>{esc(str(d.get("cat", ""))[:2])}</span>{im}</span>'


def cat_links(cur=None):
    return '<nav class="cats" aria-label="카테고리">' + ''.join(
        f'<a href="/c/{s}.html"{" aria-current=page" if c == cur else ""}>{esc(c)}</a>' for c, s in CATS) + '</nav>'


def history(d, by_link):
    e = by_link.get(norm(d.get('link')))
    return e.get('h', []) if e else []


def main():
    deals = json.load(open('deals.json', encoding='utf-8'))
    prices = json.load(open('prices.json', encoding='utf-8'))
    by_link = {norm(v.get('l')): v for v in prices.values() if v.get('l')}
    today = datetime.datetime.now(KST).date().isoformat()

    # 같은 링크가 여러 번 있으면 가장 최근 것만
    uniq = {}
    for d in deals:
        if not str(d.get('link', '')).startswith('https://') or d.get('cat') not in SLUG:
            continue
        k = deal_id(d)
        if k not in uniq or str(d.get('created_at', '')) >= str(uniq[k].get('created_at', '')):
            uniq[k] = d
    items = sorted(uniq.items(), key=lambda kv: str(kv[1].get('created_at', '')), reverse=True)

    for folder in ('d', 'c'):
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)

    urls = [(f'{SITE}/', today, '1.0')]
    urls.append((f'{SITE}/privacy.html', today, '0.3'))
    for k, d in items:
        price, orig = int(d.get('price') or 0), d.get('orig')
        h = history(d, by_link)
        low = min((p for _, p in h), default=None)
        badges = []
        if price and orig and orig > price:
            badges.append(f'{round((1 - price / orig) * 100)}% 할인')
        if len(h) >= 2 and low is not None and h[-1][1] == low and any(p > low for _, p in h[:-1]):
            badges.append('📉 핫딜24 기록 최저가')
        if 0 < price <= 10000:
            badges.append('💸 1만원 이하')
        ended = bool(d.get('ended'))
        cat, slug = d['cat'], SLUG[d['cat']]
        title = f'{d["title"]} {won(price) if price else ""} 핫딜'.strip()
        desc = f'{d.get("mall", "")} {won(price) if price else ""} · {cat} 핫딜.'
        if h:
            desc += f' 핫딜24 가격 기록 {len(h)}회, 기록 최저 {won(low)}.'
        desc += ' 가격 추이와 구매 링크를 확인하세요.'
        rows = ''.join(f'<tr><td>{esc(day)}</td><td>{won(p)}</td></tr>' for day, p in reversed(h[-30:]))
        hist = (f'<h2>핫딜24 가격 기록</h2><div class="card"><table><tr><th>날짜</th><th>기록 가격</th></tr>{rows}</table></div>'
                if rows else '')
        when = str(d.get('created_at', ''))[:10]
        body = f"""<p class="crumb"><a href="/">핫딜24</a> › <a href="/c/{slug}.html">{esc(cat)}</a></p>
<article class="card{' end' if ended else ''}"><div class="deal">{thumb(d)}<div>
<p class="meta">{esc(d.get('mall', ''))} · {esc(cat)} · {esc(when)} 등록{' · 종료된 딜' if ended else ''}</p>
<h1>{esc(d['title'])}</h1>
<p><span class="price">{won(price) if price else '가격은 링크에서 확인'}</span>{f'<span class="orig">{won(orig)}</span>' if orig and price and orig > price else ''}</p>
<p>{''.join(f'<span class="badge">{esc(b)}</span>' for b in badges)}</p></div></div>
<a class="go" href="{esc(d['link'])}" target="_blank" rel="nofollow sponsored noopener">{'종료된 딜 · 판매처에서 확인' if ended else '판매처에서 보기'}</a></article>
{hist}
<h2>다른 {esc(cat)} 핫딜</h2>{cat_links(cat)}
<p><a href="/c/{slug}.html">{esc(cat)} 핫딜 전체 보기 →</a></p>"""
        ld = {'@context': 'https://schema.org', '@type': 'Product', 'name': d['title'],
              **({'image': https_img(d.get('img'))} if https_img(d.get('img')) else {}),
              **({'offers': {'@type': 'Offer', 'price': price, 'priceCurrency': 'KRW', 'url': d['link'],
                             'availability': 'https://schema.org/' + ('Discontinued' if ended else 'InStock'),
                             'seller': {'@type': 'Organization', 'name': d.get('mall', '')}}} if price else {})}
        open(f'd/{k}.html', 'w', encoding='utf-8').write(
            page(f'{title} | 핫딜다모아24', desc, f'd/{k}.html', body, https_img(d.get('img')), ld))
        urls.append((f'{SITE}/d/{k}.html', when or today, '0.6' if ended else '0.8'))

    for cat, slug in CATS:
        live = [(k, d) for k, d in items if d['cat'] == cat and not d.get('ended')]
        li = ''.join(
            f'<a class="item" href="/d/{k}.html">{thumb(d)}<span><b>{esc(d["title"])}</b>'
            f'<span class="p">{won(d["price"]) if d.get("price") else "가격 확인"}</span> '
            f'<span class="meta">· {esc(d.get("mall", ""))} · {esc(str(d.get("created_at", ""))[:10])}</span></span></a>'
            for k, d in live)
        body = f"""<p class="crumb"><a href="/">핫딜24</a> › {esc(cat)}</p>
<h1>{esc(cat)} 핫딜 · 최저가 모음</h1>
<p class="meta">{esc(CAT_DESC[cat])} 등 {esc(cat)} 상품을 핫딜24가 매일 가격을 기록해 실제로 싼 순간만 모았어요. 지금 진행 중인 딜 {len(live)}개.</p>
{cat_links(cat)}<h2>진행 중인 {esc(cat)} 핫딜</h2><div class="list">{li or '<p>지금 진행 중인 딜이 없어요.</p>'}</div>"""
        ld = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': f'{cat} 핫딜 최저가 모음',
              'url': f'{SITE}/c/{slug}.html'}
        open(f'c/{slug}.html', 'w', encoding='utf-8').write(
            page(f'{cat} 핫딜 최저가 모음 ({CAT_DESC[cat]}) | 핫딜다모아24',
                 f'{cat} 핫딜 {len(live)}개 · {CAT_DESC[cat]} 할인 상품을 핫딜24가 가격을 기록해 진짜 싼 순간만 모았어요.',
                 f'c/{slug}.html', body, '', ld))
        urls.insert(1, (f'{SITE}/c/{slug}.html', today, '0.9'))

    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f'  <url><loc>{u}</loc><lastmod>{m}</lastmod><priority>{p}</priority></url>' for u, m, p in urls]
    sm.append('</urlset>')
    open('sitemap.xml', 'w', encoding='utf-8').write('\n'.join(sm) + '\n')
    print(f'딜 페이지 {len(items)}개, 카테고리 페이지 {len(CATS)}개, sitemap {len(urls)}줄')


if __name__ == '__main__':
    main()
