"""휴대폰 알림(웹 푸시). 앱 설치·가입·이름·전화번호 없이, 휴대폰이 만든 '알림 코드'만으로 보냅니다.
코드는 저장소 비밀값 PUSH_CODE에만 두고, 화면 기록과 공개 자료에는 주소를 되돌릴 수 없는 짧은 지문만 남깁니다."""
import base64, hashlib, json, os, re, urllib.parse
from datetime import date, timedelta
from .common import MEMO, memo_load, memo_path, memo_save, now

SITE = "https://chanwoo-12345.github.io/our-first-home/"
HOSTS = re.compile(r"^(fcm\.googleapis\.com|([a-z0-9-]+\.)*push\.apple\.com|updates\.push\.services\.mozilla\.com|([a-z0-9-]+\.)*notify\.windows\.com|([a-z0-9-]+\.)*push\.samsungosp\.com)$")
NOT_FOR = r"장애인|고령자|국가유공|창업"
NEAR_KINDS = ("left", "extra", "pick")


def phones(text):
    """비밀값에서 알림 코드를 꺼냅니다. 모양이 다르거나 알림 회사 주소가 아니면 버립니다."""
    out = {}
    for code in re.findall(r"HOME1\.([\w-]+)", text or ""):
        try:
            d = json.loads(base64.urlsafe_b64decode(code + "=" * (-len(code) % 4)))
            u = urllib.parse.urlsplit(d["e"])
            if u.scheme == "https" and HOSTS.match(u.hostname or "") and not u.port and all(isinstance(d[k], str) and d[k] for k in "pak"):
                out[hashlib.sha256(d["e"].encode()).hexdigest()[:12]] = d
        except Exception:
            continue
    return out


def first_come(n):
    return not n["end"] and bool(re.search("선착순|수의계약|수시모집|상시모집", " ".join(n["vacancy"].get("words") or [])))


def worth(n, today):
    """알릴 공고: 동탄은 전부, 병점·화성·오산은 공가·추가 모집만. 끝났거나 날짜가 의심스러운 공고는 알리지 않습니다."""
    dead = n["cancelled"] or n["superseded"] or n.get("doubt") or n.get("listed") is False or "접수마감" in (n.get("officialStatus") or "")
    if dead or (n["end"] or "9")[:10] < today or re.search(NOT_FOR, n["title"]):
        return False
    if not n["end"] and (n.get("posted") or "") < (date.fromisoformat(today) - timedelta(days=30)).isoformat():
        return False   # 마감일도 없고 오래된 글
    return n["tier"] == "dongtan" or n["tier"] == "near" and n["vacancy"]["kind"] in NEAR_KINDS


def say(d):
    t = date.fromisoformat(d[:10])
    return f"{t.month}월 {t.day}일({'월화수목금토일'[t.weekday()]})"


def messages(notices, today):
    """(기억할 이름, 제목, 내용, 공고 번호). 공가와 동탄을 먼저."""
    tomorrow, out = (date.fromisoformat(today) + timedelta(days=1)).isoformat(), []
    good = [n for n in notices if worth(n, today)]
    for n in sorted(good, key=lambda n: (n["tier"] != "dongtan", n["vacancy"]["kind"] not in NEAR_KINDS)):
        where, left = "동탄" if n["tier"] == "dongtan" else "병점·화성·오산", n["vacancy"]["kind"] in NEAR_KINDS
        when = "선착순이에요. 남았는지 먼저 전화해 보세요." if first_come(n) else "접수 " + " ~ ".join(say(x) for x in (n["start"], n["end"]) if x) if n["start"] and n["end"] else f"접수 마감 {say(n['end'])}" if n["end"] else "접수 기간은 공고문에서 확인하세요."
        out.append(("new|" + n["id"], f"{where} {'공가·남은 집' if left else '새 공고'}", f"{n['title']}\n{when}", n["id"]))
        if (n["start"] or "")[:10] == today:
            out.append((f"start|{n['id']}|{today}", "오늘 접수를 시작해요", f"{n['title']}\n{when}", n["id"]))
        if (n["end"] or "")[:10] == tomorrow:
            out.append((f"end|{n['id']}|{tomorrow}", "내일 접수를 마감해요", f"{n['title']}\n{when}", n["id"]))
    return out


def send(phone, title, body, path, tag):
    """성공하면 2xx, 끊긴 휴대폰이면 404·410. 오류 문구에는 주소가 들어 있어 번호만 돌려줍니다."""
    from pywebpush import WebPushException, webpush
    try:
        r = webpush({"endpoint": phone["e"], "keys": {"p256dh": phone["p"], "auth": phone["a"]}}, json.dumps({"t": title, "b": body, "u": path, "g": tag}, ensure_ascii=False),
                    vapid_private_key=phone["k"], vapid_claims={"sub": "https://" + urllib.parse.urlsplit(SITE).netloc}, ttl=86400, headers={"Urgency": "high"}, timeout=20)
        return r.status_code
    except WebPushException as e:
        return getattr(e.response, "status_code", 0) or 0
    except Exception:
        return 0


def state(status):
    """보낸 기록. 저장소에 남은 것과 직전 실행이 남긴 것을 합쳐, 어느 한쪽이 없어져도 같은 알림을 두 번 보내지 않습니다."""
    both = [status.get("alarm") or {}, (MEMO.get("알림") or {}).get("data") or {}]
    out = {k: sorted({x for b in both for x in b.get(k) or []}) for k in ("on", "off", "sent")}
    out["on"] = [h for h in out["on"] if h not in out["off"]]
    return out


def run(notices, prev, limit=5):
    """보낼 것이 있으면 보내고 {on, off, sent}를 돌려줍니다. 보내지 못한 알림은 다음 조회 때 다시 보냅니다."""
    t = now()
    awake = 7 <= t.hour < 22   # 밤에 찾은 공고는 아침 7시 이후에 알립니다.
    have, off, sent, todo = phones(os.environ.get("PUSH_CODE")), set(prev.get("off") or []), set(prev.get("sent") or []), messages(notices, t.date().isoformat())
    on = []
    for h, phone in have.items():
        if h in off:
            continue
        key, ok = (lambda k: h + "|" + k), True

        def give(k, *msg):
            code = send(phone, *msg)
            if 200 <= code < 300:
                sent.add(key(k))
                return True
            if code in (400, 401, 403, 404, 410):
                off.add(h)
            return False

        if key("hello") not in sent:
            news = [m for m in todo if m[0].startswith("new|")]
            dong = sum(m[1].startswith("동탄") for m in news)
            ok = give("hello", "알림이 연결됐어요", f"지금 동탄 {dong}건, 병점·화성·오산 공가 {len(news) - dong}건이 모집 중이에요. 새로 뜨면 여기로 알려드릴게요.", "#/vac", "hello")
            if ok:
                sent |= {key(m[0]) for m in todo}   # 지금 있는 공고는 앱에서 보면 되므로 한꺼번에 울리지 않습니다.
        elif awake:
            for k, title, body, nid in [m for m in todo if key(m[0]) not in sent][:limit]:
                if not (ok := give(k, title, body, "#/n/" + urllib.parse.quote(nid, safe=""), k)):
                    break
                if k.startswith("new|"):   # 새 공고 알림에 날짜가 이미 들어 있어 같은 날 두 번 울리지 않습니다.
                    sent |= {key(m[0]) for m in todo if m[3] == nid}
        if h not in off and key("hello") in sent:
            on.append(h)
        if not ok:
            print("알림을 보내지 못한 휴대폰 1대:", "연결 끊김" if h in off else "다음 조회 때 다시 시도")
    ids = {n["id"] for n in notices}
    keep = sorted(s for s in sent if s.split("|")[0] in have and (s.endswith("|hello") or s.split("|")[2] in ids))
    return {"on": sorted(on), "off": sorted(off & set(have)), "sent": keep}


def main():
    """화면 배포가 끝난 뒤에 실행합니다. 알림을 눌렀을 때 그 공고가 이미 화면에 있어야 하기 때문입니다."""
    data = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public", "data")
    load = lambda name: json.load(open(f"{data}/{name}.json", encoding="utf-8"))
    memo_load(memo_path())
    got = run(load("notices")["notices"], state(load("status")))
    MEMO["알림"] = {"sig": "", "at": now().isoformat(), "used": now().isoformat(), "data": got}
    memo_save(memo_path())
    print(f"알림: 연결된 휴대폰 {len(got['on'])}대, 끊긴 휴대폰 {len(got['off'])}대")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:   # 알림 문제로 공고 수집까지 실패로 표시되지 않게, 종류만 남깁니다.
        print("::warning::알림을 보내지 못함:", type(e).__name__)
