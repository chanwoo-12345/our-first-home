"""python -m collector.run : 모든 기관을 한 번 조회해 public/data 를 갱신합니다."""
import hashlib, json, os, re, sys, time, urllib.parse, urllib.request
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from . import build, geo, trades, verify
from .common import CALLS, DOWN, MEMO, iso_now, memo_load, memo_save, now
from .sources import SOURCES, NoKey

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public", "data")


def safe(e):
    """오류 문구에서 인증키와 주소를 지웁니다."""
    k = os.environ.get("DATA_GO_KR_KEY") or "\0"
    return re.sub(r"https?://\S+", "", str(e).replace(k, "***"))[:120] or type(e).__name__


SCREENS = {"gh", "ggportal", "hscity", "hug", "lhboard"}   # API가 없어 공개 화면을 읽는 기관: 서버에 부담을 주지 않도록 한 시간에 한 번만


def hourly(sid, fn, r):
    m, old = MEMO.get("기관3:" + sid), (now() - timedelta(minutes=55)).isoformat()
    if m and m["at"] > old:
        m["used"] = now().isoformat()
        r["at"] = m["at"][:16] + "+09:00"
        if m["sig"] == "실패":
            raise RuntimeError("사이트에 접속하지 못함 · 한 시간 뒤 다시 조회")
        return [dict(n) for n in m["data"][0]], m["data"][1], m["data"][2]
    try:
        got = fn()
    except Exception:
        MEMO["기관3:" + sid] = {"sig": "실패", "at": now().isoformat(), "used": now().isoformat(), "data": None}
        raise
    got = (got if isinstance(got, tuple) else (got, "", False)) + (False,)
    MEMO["기관3:" + sid] = {"sig": "성공", "at": now().isoformat(), "used": now().isoformat(), "data": json.loads(json.dumps(got[:3]))}
    return got[:3]


def ask(source):
    """기관 한 곳 조회. 실패해도 다른 기관에 영향을 주지 않습니다."""
    sid, name, url, fn = source
    t, items, r = time.time(), [], {"id": sid, "name": name, "url": url, "at": iso_now(), "count": None, "note": ""}
    try:
        got = hourly(sid, fn, r) if sid in SCREENS else fn()
        got = got if isinstance(got, tuple) else (got, "", False)
        items, r["note"], part = (got + (False,))[:3]
        bad = sum(bool(n["warn"]) for n in items)
        r.update(state="partial" if part or bad else "ok", count=len(items))
        if bad:
            r["note"] += f" · 세부 정보 {bad}건 미확인"
    except NoKey as e:
        r.update(state="nokey", note=safe(e))
    except Exception as e:
        items = []
        r.update(state="fail", note=safe(e))
    r["sec"] = round(time.time() - t, 1)
    print(f"{name}: {r['state']} {r['count']} {r['note']} ({r['sec']}s)", flush=True)
    return items, r


def collect(sources=SOURCES):
    """기관마다 서버가 달라 동시에 조회합니다. 한 기관 안에서는 간격을 두고 차례로 요청합니다."""
    with ThreadPoolExecutor(len(sources)) as ex:
        done = list(ex.map(ask, sources))
    return [n for items, _ in done for n in items], [r for _, r in done]


SITE = "https://chanwoo-12345.github.io/our-first-home/"


def worth(n, today):
    """알릴 공고: 동탄은 전부, 병점·화성·오산은 공가·추가 모집만. 끝났거나 날짜가 의심스러운 공고는 알리지 않습니다."""
    alive = not n["cancelled"] and not n["superseded"] and not n.get("doubt") and (n["end"] or "9")[:10] >= today
    return alive and (n["tier"] == "dongtan" or n["tier"] == "near" and n["vacancy"]["kind"] in ("left", "extra", "pick"))


def send(topic, title, body, link, high=False):
    msg = {"topic": topic, "title": title, "message": body, "click": link, "tags": ["house"], "priority": 5 if high else 3}
    urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/", data=json.dumps(msg).encode(), headers={"Content-Type": "application/json"}), timeout=20)


def push(new, today):
    """휴대폰 알림(ntfy). 주제 이름은 비밀번호와 같아 저장소 비밀값으로만 둡니다. 공고 내용 말고는 아무것도 보내지 않습니다."""
    topic = (os.environ.get("NTFY_TOPIC") or "").strip()
    if not topic:
        return
    done = lambda k: MEMO.__setitem__(k, {"sig": "보냄", "at": now().isoformat(), "used": now().isoformat(), "data": None})
    hello = "알림 연결:" + hashlib.sha256(topic.encode()).hexdigest()[:12]
    try:
        if hello not in MEMO:
            send(topic, "우리의 첫 집 알림이 연결됐어요", "동탄에 새 공고가 뜨면 여기로 알려드려요.", SITE)
        done(hello)
        for n in [n for n in new if worth(n, today) and "알림:" + n["id"] not in MEMO][:6]:
            when = " ~ ".join(x[:10] for x in (n["start"], n["end"]) if x) or "접수 기간은 공고문 확인"
            send(topic, ("동탄 새 공고" if n["tier"] == "dongtan" else "병점·화성·오산 공가"), f"{n['title']}\n접수 {when}", SITE + "#/n/" + urllib.parse.quote(n["id"]), n["tier"] == "dongtan")
            done("알림:" + n["id"])
    except Exception as e:
        print("알림 실패:", type(e).__name__)   # 주제 이름이 기록에 남지 않게 종류만 적습니다.


def main():
    store = os.environ.get("MEMO") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".cache", "api.json")
    memo_load(store)
    CALLS.clear()
    DOWN.clear()
    raw, report = collect()
    at = iso_now()
    k = urllib.parse.unquote((os.environ.get("DATA_GO_KR_KEY") or "").strip())
    if k:
        t, note = trades.update(k, build.load(f"{OUT}/trades.json", {}).get("rows"))
        print("전월세 실거래가:", note)
        if note != "건너뜀":
            build.save(f"{OUT}/trades-status.json", {"at": at, "note": note})
        if t:
            build.save(f"{OUT}/trades.json", t)
    live = [r for r in report if r["state"] in ("ok", "partial")]
    fresh = [n for n in map(build.finish, build.merge(raw)) if n]
    build.corrections(fresh)
    verify.originals(fresh, at[:10])
    memo_save(store)
    old = build.load(f"{OUT}/notices.json", {"notices": []})["notices"]
    known = {n["id"] for n in old}
    notices = build.combine(old, fresh, {r["name"] for r in live if r["state"] == "ok"}, at)
    saved_back = build.guard(old, notices, at)
    if saved_back:
        print("이유 없이 빠진 공고를 되돌림:", ", ".join(saved_back))
    verify.mark(notices)
    state = "ok" if len(live) == len(report) else "partial" if live else "fail"
    prev = build.load(f"{OUT}/status.json", {})
    hist = prev.get("history", [])
    new = [n for n in fresh if n["id"] not in known and not n["baseline"]]
    hist.append({"at": at, "state": state, "ok": len(live), "all": len(report), "new": len([n for n in fresh if n["id"] not in known]), "failed": [r["name"] for r in report if r not in live], "calls": dict(CALLS)})
    build.save(f"{OUT}/status.json", {"at": at, "lastSuccess": at if live else prev.get("lastSuccess"), "state": state, "sources": report, "history": hist[-240:]})
    cache = build.load(f"{OUT}/geo.json", {})
    geo.apply(notices, cache)
    build.save(f"{OUT}/geo.json", cache)
    if live:  # 전부 실패하면 지난 공고를 그대로 둡니다.
        build.save(f"{OUT}/notices.json", {"at": at, "notices": notices})
    push(new, at[:10])
    memo_save(store)
    print(f"결과: {state}, 공고 {len(notices)}건, 처음 본 공고 {hist[-1]['new']}건")
    return 0 if live else 1


if __name__ == "__main__":
    sys.exit(main())
