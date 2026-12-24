#!/usr/bin/env python3
"""핫딜24 새 딜 FCM 푸시 발송 — 무료(Spark) 설계용 스크립트.

  hotdeal24 저장소의 `deals.json`을 읽어, 아직 알리지 않은 새 딜을
  Firebase Cloud Messaging HTTP v1 API 로 토픽에 보낸다.

  · 모든 새 딜        → 토픽 `hotdeal_all`
  · 찜 키워드 일치 딜 → 토픽 `kw_<fnv1a32(소문자 키워드)>`
    (앱 www/index.html 의 keywordTopic() 과 같은 해시 — FCM 토픽 이름은 영문/숫자만 허용)

  비용: FCM 은 무료(Firebase Spark 요금제). GitHub Actions 도 공개 저장소면 무료.
  실행 위치: hotdeal24 저장소 (scripts/send_deal_push.py 로 복사해 .github/workflows/deal-push.yml 에서 호출)

  환경 변수
    FCM_SERVICE_ACCOUNT_FILE  서비스 계정 JSON 파일 경로 (GitHub Secret 을 파일로 저장한 것)
    FCM_SERVICE_ACCOUNT        또는 서비스 계정 JSON 문자열 자체
    DEALS_JSON                 deals.json 경로 (기본 deals.json)
    STATE_FILE                 발송 기록 JSON 경로 (기본 push-state.json)
    KEYWORDS                   키워드 목록 (쉼표 구분). 없으면 KEYWORDS_FILE 또는 기본 목록
    KEYWORDS_FILE              키워드 목록 JSON 파일 (문자열 배열)
    LOOKBACK_HOURS             이 시간 안에 등록된 딜만 발송 (기본 6)
    MAX_PER_RUN                한 번 실행에서 알릴 최대 딜 수 (기본 3)
    DRY_RUN=1                  발송하지 않고 무엇을 보낼지 출력만
    INITIAL_PUSH=1             첫 실행(기록 파일 없음)에도 새 딜을 발송 (기본은 기준선만 기록)
    SITE_URL                   딜 페이지 주소 (기본 https://hotdeal24.kr)

  서비스 계정 키(비공개 키)는 절대 저장소/로그/채팅에 남기지 말고 GitHub Secret 으로만 보관한다.
"""
import datetime
import hashlib
import json
import os
import sys

SITE = (os.environ.get("SITE_URL") or "https://hotdeal24.kr").rstrip("/")
CHANNEL_ID = "hotdeal24_deals"
TOPIC_ALL = "hotdeal_all"
DEFAULT_KEYWORDS = ["기저귀", "물티슈", "세탁세제", "휴지", "커피", "간식", "영양제", "주방"]
KST = datetime.timezone(datetime.timedelta(hours=9))


def keyword_topic(keyword: str) -> str:
    """JS 의 keywordTopic(k) = 'kw_' + fnv1a32(k.trim().toLowerCase()) 와 같아야 한다."""
    data = str(keyword).strip().lower().encode("utf-8")
    h = 0x811C9DC5
    for b in data:
        h ^= b
        h = (h + ((h << 1) + (h << 4) + (h << 7) + (h << 8) + (h << 24))) & 0xFFFFFFFF
    return "kw_%08x" % h


def deal_id(link: str) -> str:
    """hotdeal24.kr/d/{id}.html 의 id — scripts/build_pages.py 의 deal_id 와 같은 규칙."""
    norm = (link or "").strip().replace("http://", "https://", 1).rstrip("/")
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:10]


def won(n) -> str:
    try:
        return f"{int(round(float(n))):,}원"
    except Exception:
        return ""


def parse_when(s: str):
    try:
        dt = datetime.datetime.fromisoformat(str(s))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=KST)
        return dt
    except Exception:
        return None


def load_keywords():
    raw = os.environ.get("KEYWORDS")
    if raw:
        return [k.strip() for k in raw.split(",") if k.strip()]
    path = os.environ.get("KEYWORDS_FILE")
    if path and os.path.exists(path):
        data = json.load(open(path, encoding="utf-8"))
        if isinstance(data, list):
            return [str(k).strip() for k in data if str(k).strip()]
    return DEFAULT_KEYWORDS


def build_message(topic: str, deal: dict, keyword: str = None) -> dict:
    price = won(deal.get("price"))
    title_main = deal.get("title") or "핫딜24"
    if len(title_main) > 60:
        title_main = title_main[:59] + "…"
    body = title_main if not price else f"{title_main} · {price}"
    if len(body) > 140:
        body = body[:139] + "…"
    if keyword:
        title = f"★ {keyword} 일치 · {price or '핫딜'}"
    else:
        title = f"🔥 새 핫딜 · {price or '최저가'}"
    url = f"{SITE}/d/{deal_id(deal.get('link'))}.html"
    return {
        "message": {
            "topic": topic,
            "notification": {"title": title, "body": body},
            "data": {
                "url": url,
                "type": "keyword" if keyword else "deal",
                "mall": str(deal.get("mall") or ""),
                "price": str(int(deal.get("price") or 0)),
            },
            "android": {
                "priority": "high",
                "notification": {"channel_id": CHANNEL_ID, "sound": "default"},
            },
        }
    }


def load_state(path: str) -> dict:
    try:
        data = json.load(open(path, encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("sent"), list):
            return {"sent": [str(x) for x in data["sent"]], "version": 1}
    except Exception:
        pass
    return None


def save_state(path: str, sent: list) -> None:
    sent = sent[-3000:]
    json.dump({"version": 1, "sent": sent, "updated_at": datetime.datetime.now(KST).isoformat(timespec="seconds")},
              open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


class FcmSender:
    def __init__(self):
        sa_file = os.environ.get("FCM_SERVICE_ACCOUNT_FILE")
        sa_json = os.environ.get("FCM_SERVICE_ACCOUNT")
        if not sa_file and sa_json:
            sa_file = os.path.join(os.environ.get("RUNNER_TEMP") or "/tmp", "fcm-sa.json")
            with open(sa_file, "w", encoding="utf-8") as f:
                f.write(sa_json)
        if not sa_file or not os.path.exists(sa_file):
            raise SystemExit("FCM 서비스 계정 키가 없습니다 (FCM_SERVICE_ACCOUNT_FILE / FCM_SERVICE_ACCOUNT)")
        self.sa_file = sa_file
        info = json.load(open(sa_file, encoding="utf-8"))
        self.project_id = info.get("project_id")
        if not self.project_id:
            raise SystemExit("서비스 계정 JSON 에 project_id 가 없습니다")
        self.creds = None

    def _token(self) -> str:
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request

        if self.creds is None:
            self.creds = service_account.Credentials.from_service_account_file(
                self.sa_file, scopes=["https://www.googleapis.com/auth/firebase.messaging"])
        if not self.creds.valid:
            self.creds.refresh(Request())
        return self.creds.token

    def send(self, message: dict) -> str:
        import requests

        url = f"https://fcm.googleapis.com/v1/projects/{self.project_id}/messages:send"
        res = requests.post(url, json=message, headers={"Authorization": "Bearer " + self._token()}, timeout=30)
        if res.status_code >= 300:
            raise RuntimeError(f"FCM {res.status_code}: {res.text[:300]}")
        return res.json().get("name", "ok")


def main() -> int:
    deals_path = os.environ.get("DEALS_JSON") or "deals.json"
    state_path = os.environ.get("STATE_FILE") or "push-state.json"
    lookback = float(os.environ.get("LOOKBACK_HOURS") or 6)
    max_per_run = int(os.environ.get("MAX_PER_RUN") or 3)
    dry = os.environ.get("DRY_RUN") == "1"
    initial_push = os.environ.get("INITIAL_PUSH") == "1"
    keywords = load_keywords()

    deals = json.load(open(deals_path, encoding="utf-8"))
    if not isinstance(deals, list):
        print("deals.json 형식이 배열이 아닙니다")
        return 1

    state = load_state(state_path)
    live = [d for d in deals if isinstance(d, dict) and d.get("link") and not d.get("ended") and d.get("title")]

    if state is None and not initial_push:
        ids = sorted({deal_id(d["link"]) for d in live})
        print(f"기준선 기록: 진행 중인 딜 {len(ids)}개를 '이미 알림'으로 저장하고 종료합니다 (다음 실행부터 새 딜만 발송)")
        if not dry:
            save_state(state_path, ids)
        return 0

    sent = list(state["sent"]) if state else []
    sent_set = set(sent)
    cutoff = datetime.datetime.now(KST) - datetime.timedelta(hours=lookback)

    fresh = []
    for d in live:
        did = deal_id(d["link"])
        if did in sent_set:
            continue
        when = parse_when(d.get("created_at", ""))
        if when is not None and when < cutoff:
            continue
        fresh.append((when or datetime.datetime.min.replace(tzinfo=KST), did, d))
    fresh.sort(key=lambda x: x[0])
    fresh = fresh[:max_per_run]

    if not fresh:
        print("새 딜 없음 — 발송할 알림이 없습니다")
        return 0

    sender = None if dry else FcmSender()
    ok_ids = []
    for _, did, d in fresh:
        targets = [(TOPIC_ALL, None)]
        title_l = (d.get("title") or "").lower()
        for kw in keywords:
            if kw.lower() in title_l:
                targets.append((keyword_topic(kw), kw))
        all_ok = True
        for topic, kw in targets:
            msg = build_message(topic, d, kw)
            if dry:
                print("[DRY]", topic, json.dumps(msg["message"]["notification"], ensure_ascii=False))
                continue
            try:
                name = sender.send(msg)
                print("발송 ok:", topic, "→", msg["message"]["notification"]["title"], "|", msg["message"]["data"]["url"], "|", name)
            except Exception as e:  # noqa
                all_ok = False
                print("발송 실패:", topic, "→", str(e)[:200])
        if all_ok:
            ok_ids.append(did)

    if not dry and ok_ids:
        sent_set.update(ok_ids)
        # 상태는 기존 순서 + 새 id (중복 제거)
        out = []
        for x in sent + [i for _, i, _ in fresh if i in ok_ids]:
            if x not in out:
                out.append(x)
        save_state(state_path, out)
    print(f"처리: 새 딜 {len(fresh)}개 · 발송 성공 {0 if dry else len(ok_ids)}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
