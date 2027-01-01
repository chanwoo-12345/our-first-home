"""이미 지어진 공공임대 단지의 대기자 수·1년 퇴거 건수·임대료(국토교통부 마이홈 공식 API). 지금 신청할 수 있는 빈집 목록이 아니라,
어느 단지의 집이 자주 비고 줄이 짧은지 보는 자료입니다. 대기자 수는 두 시간마다, 잘 안 바뀌는 임대료는 하루 한 번 조회합니다."""
import re
from datetime import timedelta
from .common import MEMO, clean, get_json, now

API = "https://apis.data.go.kr/1613000/"
OPS = {"wait": "HWSPR03/moveWaitStsList", "info": "HWSPR04/rentalHouseGwList"}
REST = {"wait": 1.9, "info": 20}   # 쉬는 시간(시간). 대기자 수는 하루 약 130번 조회로, 정해진 한도 1,000번보다 훨씬 적습니다.
CODES = {"597": "dongtan", "595": "byeongjeom", "370": "osan", "593": "hwaseong", "591": "hwaseong"}   # 동탄구·병점구·오산시·효행구·만세구


def fetch(k, op, code):
    """한 지역을 끝까지 읽습니다. 중간에 끊기면 일부만 보여 주지 않도록 실패로 둡니다."""
    out, page = [], 1
    while page <= 20:
        r = get_json(API + OPS[op], {"serviceKey": k, "brtcCode": "41", "signguCode": code, "numOfRows": 100, "pageNo": page})["response"]
        if r["header"]["resultCode"] != "00":
            raise RuntimeError(r["header"].get("resultMsg") or "응답 오류")
        b = r["body"].get("item") or []
        out += [b] if isinstance(b, dict) else b
        total = int(r["body"].get("totalCount") or 0)
        if not b or len(out) >= total:
            break
        page += 1
    if not out or len(out) < total:
        raise RuntimeError(f"{total}건 중 {len(out)}건만 받음")
    return out


def count(v):
    """0은 0으로, 빈칸은 모름으로."""
    s = str(v if v is not None else "").replace(",", "").strip()
    return int(float(s)) if re.fullmatch(r"\d+(\.0+)?", s) else None


def area(v):
    try:
        return round(float(v), 2) or None
    except (TypeError, ValueError):
        return None


def named(r):
    """이름 없는 매입임대(개별 주택)는 뺍니다. 단지로 묶이지 않고, 집 한 채의 주소를 드러낼 이유가 없습니다."""
    n = clean(r.get("hsmpNm") or "")
    return bool(n) and "매입" not in (r.get("suplyTyNm") or "") and "전세임대" not in (r.get("suplyTyNm") or "") and not re.fullmatch(r"(경기도?\s*)?(화성시|오산시)?(\s*[가-힣]+구)?", n)


def pack(op, rows):
    """화면에 쓰는 항목만, 적힌 그대로."""
    g = {}
    for r in filter(named, rows):
        kind = clean(r.get("suplyTyNm") or "")
        x = g.setdefault(f"{r.get('hsmpSn')}|{kind}", {"n": clean(r["hsmpNm"]), "t": kind, "a": clean(r.get("rnAdres") or ""), "o": clean(r.get("insttNm") or r.get("rtsInsttNm") or ""), "u": []})
        if op == "wait":
            u = {"s": clean(str(r.get("styleNm") or "")), "q": clean(str(r.get("drwtUnit") or "")), "w": count(r.get("waitCo")), "x": count(r.get("trmnatCo"))}
        else:
            lot = re.fullmatch(r"\d{10}[12](\d{4})(\d{4})", str(r.get("pnu") or ""))
            if lot:
                x["j"] = str(int(lot[1])) + (f"-{int(lot[2])}" if int(lot[2]) else "")
            x["h"], x["y"] = count(r.get("hshldCo")) or x.get("h"), clean(str(r.get("competDe") or ""))[:4] or x.get("y")
            u = {"s": clean(str(r.get("styleNm") or "")), "m": area(r.get("suplyPrvuseAr")), "d": count(r.get("bassRentGtn")) or None, "r": count(r.get("bassMtRntchrg")) or None}
        if u not in x["u"]:
            x["u"].append(u)
    return g


def update(k, old):
    """(새 자료 또는 None, 안내). 성공한 조각은 REST만큼, 실패한 조각은 30분 쉬고 다시 묻습니다. 실패해도 지난 자료는 남깁니다."""
    parts = dict((old or {}).get("parts") or {})
    need = [(op, c) for op in OPS for c in CODES if MEMO.get(f"단지2:{op}{c}", {}).get("at", "") <= (now() - timedelta(hours=REST[op] if f"{op}{c}" in parts and MEMO.get(f"단지2:{op}{c}", {}).get("sig") == "성공" else 0.5)).isoformat()]
    if not need:
        return None, "건너뜀"
    good, bad = [], []
    for op, c in need:
        if len(bad) >= 2:   # 서버가 느린 날에는 새 공고 반영을 붙잡지 않고 다음 조회로 미룹니다.
            break
        at = now().isoformat()
        try:
            parts[op + c] = {"at": now().isoformat(timespec="minutes"), "rows": pack(op, fetch(k, op, c))}
            good.append(op + c)
        except Exception as e:
            bad.append(f"{op}{c}({type(e).__name__} {re.sub(r'https?://[^ ]+', '', str(e).replace(k, '***'))[:50]})")
        MEMO[f"단지2:{op}{c}"] = {"sig": "실패" if bad and bad[-1].startswith(op + c) else "성공", "at": at, "used": at, "data": None}
    note = f"{len(good)}개 지역 자료 새로 받음" + (", 실패 " + ", ".join(bad) if bad else "")
    return ({"parts": parts} if good else None), note


def rents(c):
    """단지별 공식 임대료 목록. 실거래가에 섞인 공공임대 계약을 가려내는 데 씁니다."""
    return [{"c": "오산" if name == "info370" else "화성", "j": x.get("j"), "m": u["m"], "d": u["d"], "r": u["r"]}
            for name, part in ((c or {}).get("parts") or {}).items() if name.startswith("info") for x in part["rows"].values() for u in x["u"] if u.get("m") and u.get("d") and u.get("r")]
