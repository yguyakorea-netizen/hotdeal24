"""등록 IP 서버 전용. TOSS_ACCESS_KEY, TOSS_SECRET_KEY, TOSS_PUBLISHER_ID를 환경변수로 설정.
python3 scripts/toss.py health 또는 best, 승인 후 issue 상품번호 --approved
"""
import argparse, hashlib, json, os, re, time
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

def request(url, body=None, headers=None):
    with build_opener(NoRedirect).open(Request(url, body, headers or {}), timeout=15) as response:
        return json.load(response)

def run(action, item=None):
    key = os.environ['TOSS_ACCESS_KEY']
    pub = os.environ['TOSS_PUBLISHER_ID']
    os.umask(0o077)
    folder = Path.home()/'.cache'/'hotdeal24'/hashlib.sha256((key+':'+pub).encode()).hexdigest()
    folder.mkdir(parents=True, exist_ok=True)
    def save(path, data):
        tmp = folder / str(os.getpid())
        tmp.write_text(json.dumps(data))
        tmp.replace(path)
    link = folder / ('link-'+str(item))
    if action == 'issue' and link.exists():
        return json.loads(link.read_text())
    cache = folder/'token'
    auth = json.loads(cache.read_text()) if cache.exists() else {}
    if auth.get('until',0) < time.time()+300:
        body = urlencode(dict(grant_type='client_credentials', client_id=key,
            client_secret=os.environ['TOSS_SECRET_KEY'], scope='sharelink:read sharelink:write')).encode()
        token = request('https://oauth2.cert.toss.im/token', body)
        auth = dict(value=token['access_token'], until=time.time()+int(token['expires_in']))
        save(cache, auth)
    headers = {'Authorization':'Bearer '+auth['value']}
    path = {'health':'health','best':'products/best-selling?size=10','issue':'links'}[action]
    body = None
    if action == 'issue':
        headers['Content-Type']='application/json'
        body = json.dumps(dict(tacaItemId=item,publisherId=pub)).encode()
    data = request('https://sharelink.toss.im/openapi/'+path,body,headers)
    if data.get('resultType') != 'SUCCESS':
        raise SystemExit('토스 요청 실패')
    result = data['success']
    if action == 'best':
        return [dict(title=p['displayName'],mall='토스쇼핑',price=p['displayPrice'],
            url=p['productUrl'],item=p['tacaItemId']) for p in result['items']
            if p.get('isSoldOut') is False and (p.get('displayPrice') or 0)>0]
    if action == 'issue':
        if str(result['tacaItemId'])!=str(item) or result['publisherId']!=pub or not re.fullmatch(
                r'https://toss\.(?:shopping|im)/_m/[\w-]+',result['shortUrl']):
            raise SystemExit('발급 결과 확인 필요')
        result = dict(item=item,link=result['shortUrl'])
        save(link,result)
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['health','best','issue'])
    parser.add_argument('item',nargs='?',type=int)
    parser.add_argument('--approved',action='store_true')
    a=parser.parse_args()
    if a.action=='issue' and not (a.approved and a.item and a.item>0):
        parser.error('승인한 상품번호와 --approved 필요')
    try:
        print(json.dumps(run(a.action,a.item),ensure_ascii=False))
    except HTTPError as e:
        raise SystemExit('토스 응답 오류 '+str(e.code))
    except (KeyError,URLError,ValueError,OSError):
        raise SystemExit('토스 인증 설정, 연결 및 응답 형식을 확인하세요.')
