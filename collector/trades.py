"""국토교통부 전월세 실거래가(신고된 계약). 지금 나온 매물이 아니라 '얼마에 계약됐는지'를 보는 자료입니다. 하루 한 번만 조회합니다."""
import re, statistics, urllib.error, urllib.parse
import xml.etree.ElementTree as ET
from datetime import timedelta
from .common import CALLS, MEMO, each, get, now
from .rules import DT_DONG

API = "https://apis.data.go.kr/1613000/"
KINDS = {"apt": ("RTMSDataSvcAptRent/getRTMSDataSvcAptRent", "aptNm"), "offi": ("RTMSDataSvcOffiRent/getRTMSDataSvcOffiRent", "offiNm"), "villa": ("RTMSDataSvcRHRent/getRTMSDataSvcRHRent", "mhouseNm")}
# 화성시는 구가 생기며 코드가 나뉘었습니다. 옛 코드와 새 코드를 함께 묻고, 같은 계약은 한 번만 셉니다.
CODES = {"41590": "화성", "41591": "화성", "41593": "화성", "41595": "화성", "41597": "화성", "41370": "오산"}


def parse(text):
    """XML → 계약 목록. 오류 응답이면 이유를 담아 실패로 알립니다."""
    root = ET.fromstring(text)
    code = root.findtext(".//resultCode") or root.findtext(".//returnReasonCode") or ""
    if code.strip("0"):
        raise RuntimeError("실거래가 API: " + (root.findtext(".//resultMsg") or root.findtext(".//returnAuthMsg") or code)[:60])
    return [{c.tag: (c.text or "").strip() for c in it} for it in root.iter("item")], int(root.findtext(".//totalCount") or 0)


def num(s):
    s = re.sub(r"[^\d.]", "", s or "")
    return float(s) if s else 0


def region(code, dong):
    """동탄구 코드로 온 계약은 동 이름이 새로 바뀌어도 동탄입니다. 옛 화성시 코드(41590)일 때만 동 이름으로 가립니다."""
    return "osan" if CODES[code] == "오산" else "dongtan" if code == "41597" or code == "41590" and re.fullmatch(DT_DONG, dong) else "hwaseong"


PUBLIC = r"행복주택|국민임대|영구임대|공공임대|통합공공"
MAKER = r"LH|엘에이치|휴먼시아"


def is_public(name, jibun, area, dep, rent, homes, city):
    """공공임대 계약인지. 시세보다 훨씬 싸서 섞이면 시세가 낮아 보입니다. 마이홈의 공식 임대료와 견주어 판단하고, 같은 단지라도 시세대로 한 계약은 남깁니다."""
    if re.search(PUBLIC, name):
        return True
    worth = lambda d, r: d + r * 200   # 월세를 연 6%로 보증금에 더한 값
    here = [h for h in homes or [] if h["c"] == city and abs(h["m"] - area) < 0.6]
    if any(h["j"] == jibun and worth(dep, rent) <= worth(h["d"], h["r"]) * 1.3 for h in here if h["j"]):
        return True
    if re.search(MAKER, name, re.I) and any(worth(dep, rent) <= worth(h["d"], h["r"]) * 1.15 for h in here):
        return True
    if not dep % 5_000_000 and not rent % 50_000:   # 5,000만/50만처럼 딱 떨어지는 금액은 민간 계약입니다. 공식 임대료는 천 원 단위까지 적힙니다.
        return False
    return any(abs(dep / h["d"] - 1) < 0.15 and abs(rent / h["r"] - 1) < 0.15 for h in here)

def call(url):
    try:
        return get(url, timeout=30, tries=3)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        m = re.search(r"<(?:returnAuthMsg|errMsg|resultMsg)>([^<]+)", body)
        raise RuntimeError(f"HTTP {e.code} {m[1] if m else re.sub(r'<[^>]+>', ' ', body)[:60]}".strip()) from None


def fetch(k, errors, kinds=None):
    d, months = now(), []
    for _ in range(4):
        months.append(d.strftime("%Y%m"))
        d = d.replace(day=1) - timedelta(days=1)

    def one(q):
        kind, code, ym = q
        path, name = KINDS[kind]
        out, page = [], 1
        while page <= 10:
            CALLS["실거래가"] = CALLS.get("실거래가", 0) + 1
            rows, total = parse(call(API + path + "?" + urllib.parse.urlencode({"serviceKey": k, "LAWD_CD": code, "DEAL_YMD": ym, "numOfRows": 1000, "pageNo": page})))
            out += [(kind, code, r, r.get(name) or "") for r in rows]
            if not rows or len(out) >= total:
                break
            page += 1
        return out

    got = []
    for kind in kinds or KINDS:
        try:
            one((kind, "41370", months[1]))   # 한 번 물어보고 답이 오는 종류만 이어서 조회
            got += [x for part in each(one, [(kind, c, m) for c in CODES for m in months], 2) for x in part]
        except Exception as e:
            errors[kind] = re.sub(r"https?://\S+", "", str(e).replace(k, "***"))[:90] or type(e).__name__
            if isinstance(e, OSError):   # 서버가 응답하지 않으면 나머지는 다음 조회로 미룹니다. 새 공고 반영이 먼저입니다.
                break
    return got


def group(rows, homes=None):
    g, seen = {}, set()
    for kind, code, r, name in rows:
        dep, rent, area, dong = num(r.get("deposit")) * 1e4, num(r.get("monthlyRent")) * 1e4, num(r.get("excluUseAr")), (r.get("umdNm") or "").split(" ")[-1]
        try:
            day = f"{int(r['dealYear'])}-{int(r['dealMonth']):02d}-{int(r['dealDay']):02d}"
        except (KeyError, ValueError):
            continue
        sign = (kind, name, dong, r.get("jibun"), area, r.get("floor"), day, dep, rent)
        if not name or not area or not dep and not rent or sign in seen or "갱신" in (r.get("contractType") or ""):
            continue   # 갱신 계약은 인상 제한 때문에 시세보다 낮아 새로 구하는 사람에게 맞지 않습니다.
        seen.add(sign)
        p = is_public(name, r.get("jibun"), area, dep, rent, homes, CODES[code])
        x = g.setdefault((kind, name, dong, round(area), p), {"k": kind, "n": name, "d": dong, "r": region(code, dong), "a": round(area), "p": p, "y": int(num(r.get("buildYear"))) or None, "j": [], "w": []})
        (x["w"] if rent else x["j"]).append((day, int(dep), int(rent)))
    out = []
    for x in g.values():
        o = {k: x[k] for k in "kndray"}
        if x["p"]:
            o["p"] = 1
        for t in "jw":
            v = sorted(x[t], reverse=True)
            if v:
                o[t] = {"c": len(v), "last": v[0][0], "dep": [min(a[1] for a in v), int(statistics.median(a[1] for a in v)), max(a[1] for a in v)], "deals": v[:3]}
                if t == "w":
                    o[t]["rent"] = [min(a[2] for a in v), int(statistics.median(a[2] for a in v)), max(a[2] for a in v)]
        out.append(o)
    return sorted(out, key=lambda o: (o["r"], o["n"], o["a"]))


def update(k, old, homes=None, ats=None):
    """(새 자료 또는 None, 안내). 종류별로 성공하면 20시간 동안 쉬고, 실패한 종류만 다음 회차에 다시 묻습니다. 실패해도 지난 자료는 남깁니다."""
    fresh = (now() - timedelta(hours=20)).isoformat()
    need = [x for x in KINDS if not (MEMO.get("시세2:" + x, {}).get("at", "") > fresh and any(o["k"] == x for o in old or []))]
    if not need:
        return None, "건너뜀"
    errors = {}
    try:
        rows = group(fetch(k, errors, need), homes)
    except Exception as e:
        return None, type(e).__name__ + " " + str(e).replace(k, "***")[:100]
    good = {o["k"] for o in rows} - set(errors)
    for x in good:
        MEMO["시세2:" + x] = {"sig": "성공", "at": now().isoformat(), "used": now().isoformat(), "data": None}
    note = ", ".join(f"{x} {sum(o['k'] == x for o in rows)}곳" if x in good else f"{x} 실패({errors.get(x, '받은 계약 없음')})" for x in need)
    if not good:
        return None, note
    at = now().isoformat(timespec="minutes")   # 일부 종류만 새로 받았을 때 나머지까지 방금 조회한 것처럼 보이지 않도록 종류마다 적습니다.
    return {"at": at, "ats": {**(ats or {}), **{x: at for x in good}}, "rows": [o for o in old or [] if o["k"] not in good] + [o for o in rows if o["k"] in good]}, note
