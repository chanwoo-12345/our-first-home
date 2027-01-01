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


def region(city, dong):
    return "osan" if city == "오산" else "dongtan" if re.fullmatch(DT_DONG, dong) else "hwaseong"


def call(url):
    try:
        return get(url, timeout=30, tries=2)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        m = re.search(r"<(?:returnAuthMsg|errMsg|resultMsg)>([^<]+)", body)
        raise RuntimeError(f"HTTP {e.code} {m[1] if m else re.sub(r'<[^>]+>', ' ', body)[:60]}".strip()) from None


def fetch(k, errors=None):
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
    for kind in KINDS:
        try:
            one((kind, "41370", months[1]))   # 한 번 물어보고 승인된 종류만 이어서 조회
            got += [x for part in each(one, [(kind, c, m) for c in CODES for m in months], 3) for x in part]
        except Exception as e:
            if errors is None:
                raise
            errors[kind] = re.sub(r"https?://\S+", "", str(e).replace(k, "***"))[:90] or type(e).__name__
    return got


def group(rows):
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
        x = g.setdefault((kind, name, dong, round(area)), {"k": kind, "n": name, "d": dong, "r": region(CODES[code], dong), "a": round(area), "y": int(num(r.get("buildYear"))) or None, "j": [], "w": []})
        (x["w"] if rent else x["j"]).append((day, int(dep), int(rent)))
    out = []
    for x in g.values():
        o = {k: x[k] for k in "kndray"}
        for t in "jw":
            v = sorted(x[t], reverse=True)
            if v:
                o[t] = {"c": len(v), "last": v[0][0], "dep": [min(a[1] for a in v), int(statistics.median(a[1] for a in v)), max(a[1] for a in v)], "deals": v[:3]}
                if t == "w":
                    o[t]["rent"] = [min(a[2] for a in v), int(statistics.median(a[2] for a in v)), max(a[2] for a in v)]
        out.append(o)
    return sorted(out, key=lambda o: (o["r"], o["n"], o["a"]))


def update(k, old):
    """(새 자료 또는 None, 안내). 성공은 20시간, 실패는 55분 동안 다시 묻지 않습니다."""
    m = MEMO.get("시세2")
    if m and m["at"] > (now() - (timedelta(hours=20) if m["sig"] == "성공" else timedelta(minutes=55))).isoformat() and (old or m["sig"] == "실패"):
        m["used"] = now().isoformat()
        return None, "건너뜀"
    try:
        errors = {}
        rows = group(fetch(k, errors))
        if not rows:
            raise RuntimeError(str(errors or "받은 계약이 없음"))
        res, sig = {"at": now().isoformat(timespec="minutes"), "errors": errors, "rows": rows}, "일부" if errors else "성공"
    except Exception as e:
        res, sig = None, "실패"
        note = type(e).__name__ + " " + re.sub(r"https?://\S+", "", str(e).replace(k, "***"))[:300]
    MEMO["시세2"] = {"sig": sig, "at": now().isoformat(), "used": now().isoformat(), "data": None}
    return res, f"{len(rows)}곳 {errors or ''}" if res else note
