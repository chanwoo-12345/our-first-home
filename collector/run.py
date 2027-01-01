"""python -m collector.run : 모든 기관을 한 번 조회해 public/data 를 갱신합니다."""
import json, os, re, sys, time, urllib.parse
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from . import alarm, build, complexes, geo, trades, verify
from .common import CALLS, DOWN, MEMO, iso_now, memo_load, memo_path, memo_save, now
from .sources import SOURCES, NoKey

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public", "data")


def safe(e):
    """오류 문구에서 인증키와 주소를 지웁니다."""
    k = os.environ.get("DATA_GO_KR_KEY") or "\0"
    return re.sub(r"https?://\S+", "", str(e).replace(k, "***"))[:120] or type(e).__name__


SCREENS = {"gh", "ggportal", "hscity", "hug", "lhboard"}   # API가 없어 공개 화면을 읽는 기관: 서버에 부담을 주지 않도록 한 시간에 한 번만


def hourly(sid, fn, r):
    m, old = MEMO.get("기관7:" + sid), (now() - timedelta(minutes=55)).isoformat()
    if m and m["at"] > old:
        m["used"] = now().isoformat()
        r["at"] = m["at"][:16] + "+09:00"
        if m["sig"] == "실패":
            raise RuntimeError("사이트에 접속하지 못함 · 한 시간 뒤 다시 조회")
        return [dict(n) for n in m["data"][0]], m["data"][1], m["data"][2]
    try:
        got = fn()
    except Exception:
        MEMO["기관7:" + sid] = {"sig": "실패", "at": now().isoformat(), "used": now().isoformat(), "data": None}
        raise
    got = (got if isinstance(got, tuple) else (got, "", False)) + (False,)
    MEMO["기관7:" + sid] = {"sig": "성공", "at": now().isoformat(), "used": now().isoformat(), "data": json.loads(json.dumps(got[:3]))}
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


def main():
    store = memo_path()
    memo_load(store)
    from .common import get_json as _g
    from .sources import LH_API as _L
    _k = urllib.parse.unquote((os.environ.get("DATA_GO_KR_KEY") or "").strip())
    for _p in ({"SCH_ST_DT": "2026.12.01", "SCH_ED_DT": "2027.01.02"}, {"SCH_ST_DT": "2026-12-01", "SCH_ED_DT": "2027-01-02"}, {"SCH_ST_DT": "2026.12.01", "SCH_ED_DT": "2027.01.02", "SL_BBS_KD_CD": "01"}, {"SL_BBS_KD_CD": "01"}, {}, {"SCH_ST_DT": "2026.12.01", "SCH_ED_DT": "2027.01.02", "SL_BBS_KD_CD": ""}):
        for _n in ("PAGE",):
            try: print("PROBE", _p, json.dumps(_g(_L + "lhNoticeInfo1/getNoticeInfo1", {"ServiceKey": _k, "PG_SZ": 2, _n: 1, **_p}), ensure_ascii=False)[:900], flush=True)
            except Exception as e: print("PROBE", _p, "ERR", safe(e), flush=True)
    for _i, _s in (("90000001", "01"), ("15058449", "02")):
        try: print("PROBE dtl", json.dumps(_g(_L + "lhNoticeDtlInfo1/getNoticeDtlInfo1", {"serviceKey": _k, "CCR_CNNT_SYS_DS_CD": _s, "BBS_SN": _i}), ensure_ascii=False)[:700], flush=True)
        except Exception as e: print("PROBE dtl ERR", safe(e), flush=True)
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
        c, note = complexes.update(k, build.load(f"{OUT}/complexes.json", {}))
        print("공공임대 단지:", note)
        if c:
            build.save(f"{OUT}/complexes.json", c)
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
    hist.append({"at": at, "state": state, "ok": len(live), "all": len(report), "new": len([n for n in fresh if n["id"] not in known]), "failed": [r["name"] for r in report if r not in live], "calls": dict(CALLS)})
    build.save(f"{OUT}/status.json", {"at": at, "lastSuccess": at if live else prev.get("lastSuccess"), "state": state, "sources": report, "alarm": alarm.state(prev), "history": hist[-240:]})
    cache = build.load(f"{OUT}/geo.json", {})
    geo.apply(notices, cache)
    build.save(f"{OUT}/geo.json", cache)
    if live:  # 전부 실패하면 지난 공고를 그대로 둡니다.
        build.save(f"{OUT}/notices.json", {"at": at, "notices": notices})
    memo_save(store)
    print(f"결과: {state}, 공고 {len(notices)}건, 처음 본 공고 {hist[-1]['new']}건")
    return 0 if live else 1


if __name__ == "__main__":
    sys.exit(main())
